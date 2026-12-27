"""Drafts of a CV and a cover letter.

A CV draft follows what works for recruiters: find what decides in the advert, put the proof for it
where it is read first, write lines as achievements, and ask the user for results that are missing.
It can only reword. Codex gets the lines of each job and project with their numbers, and answers
with new wording for a line. Titles, employers, dates, education and contact details are copied from
the profile here. A new wording that adds or loses a number, a skill or a strong claim is not used:
the user's own line stays. The same happens to lines that Codex leaves out.

A letter is free text, so it is not changed here. The document page checks its facts.
"""

import re
from collections.abc import Callable, Sequence
from typing import Any, Literal

from sqlalchemy.orm import Session

from careerpilot.ai.output import Output
from careerpilot.ai.provider import AIError
from careerpilot.ai.reports import (
    advert_data,
    cleaner,
    more_facts,
    quoted,
    saved_profile,
    strings,
    tokens,
)
from careerpilot.documents.content import letter
from careerpilot.documents.facts import Evidence, facts_text
from careerpilot.documents.store import Draft
from careerpilot.errors import AppError
from careerpilot.models import Company, Job
from careerpilot.profile.markup import BOLD, lines, plain, with_bold
from careerpilot.profile.schema import Experience, ProfileData, Project

MAX_LINE = 1_000
MAX_LINES_TOTAL = 20_000
MAX_PROJECT_LINES_TOTAL = 10_000
MAX_LETTER = 6_000
MAX_TERM = 60
MAX_TERMS = 12
MAX_QUESTIONS = 5
MAX_HEADLINE = 120


def draft_data(session: Session, job_id: int | None) -> dict[str, Any]:
    advert = advert_data(session, job_id)
    _, profile = saved_profile(session)
    clean = cleaner(profile)
    room = MAX_LINES_TOTAL
    experience = []
    for number, job in enumerate(profile.experience, 1):
        sent = []
        for line_number, line in enumerate(lines(job.description), 1):
            room -= len(line)
            if len(line) <= MAX_LINE and room >= 0:  # Others simply stay as they are.
                sent.append({"line": line_number, "text": clean(line)})
        experience.append(
            {
                "job": number,
                "title": clean(job.title),
                "company": clean(job.company),
                "start": job.start,
                "end": "now" if job.current else job.end,
                "lines": sent,
            }
        )
    # Name, email, phone, address and links are left out on purpose.
    candidate = {
        "summary": clean(profile.summary),
        "skills": [clean(skill) for skill in profile.skills],
        "experience": experience,
        "education": [
            {
                "qualification": clean(study.qualification),
                "institution": clean(study.institution),
                "end": study.end,
                "grade": clean(study.grade),
                "score": clean(study.score),
                "details": clean(study.details),
            }
            for study in profile.education
        ],
        **more_facts(profile, clean),
        "certifications": [clean(name) for name in profile.certifications],
        "languages": [clean(name) for name in profile.languages],
    }
    return {"advert": advert, "candidate": candidate}


# CV


def cv_data(session: Session, job_id: int | None) -> dict[str, Any]:
    data = draft_data(session, job_id)
    _, profile = saved_profile(session)
    clean = cleaner(profile)
    room = MAX_PROJECT_LINES_TOTAL
    projects = []
    for number, project in enumerate(profile.projects, 1):
        sent = []
        for line_number, line in enumerate(lines(project.description), 1):
            room -= len(line)
            if len(line) <= MAX_LINE and room >= 0:
                sent.append({"line": line_number, "text": clean(line)})
        projects.append(
            {
                "project": number,
                "name": clean(project.name),
                "technologies": clean(project.technologies),
                "lines": sent,
            }
        )
    data["candidate"]["projects"] = projects
    return data


class Point(Output):
    line: int
    text: str


class Reworded(Output):
    job: int
    points: list[Point]


class RewordedProject(Output):
    project: int
    points: list[Point]


class Ask(Output):
    section: Literal["experience", "projects"]
    number: int
    line: int
    question: str


class Term(Output):
    term: str
    profile_quote: str | None


class CvDraft(Output):
    terms: list[Term]
    title: str
    focus: list[str]
    summary: str
    skills: list[str]
    experience: list[Reworded]
    projects: list[RewordedProject]
    questions: list[Ask]


CV_INSTRUCTIONS = """\
You are an expert CV writer. Tailor the candidate's CV to the advert, so that a recruiter who \
looks at it for ten seconds sees why this person fits. Every fact must stay the same.
Work in this order:
1. terms: read the advert first. List the eight to twelve things that decide who gets an \
interview, the most important first: skills, tools, duties, qualifications. Copy each one exactly \
from the advert, in one to four words. Leave out general phrases such as "team player". \
profile_quote: a short passage copied exactly from one candidate field that proves it, also when \
it says so in other words, such as a BSc for a bachelor's degree. Null if nothing proves it; \
related is not enough.
2. Find the strongest proof for each term in candidate. Put it where it is read first.
3. Write:
- title: one of the candidate's own job titles, or the title in their headline, whichever is \
closest to the advert. Copy it exactly. focus: the two or three of the candidate's own skills \
that matter most for the advert, copied exactly.
- summary: two or three sentences without "I", at most 60 words. It answers one question: why \
this person for this job? First who the candidate is, with the experience that is closest to the \
job. Then the strongest proof for the two or three most important terms, with a number or result \
if candidate has one. Each sentence must prove something the advert asks for. Leave out details \
that the advert does not ask for, even if they are impressive; they stay in the lines below. \
Prefer proof from paid work. Use a personal project only for an important term that nothing else \
proves, and never end with a weak or narrow detail. Do not only list tools: say what was done \
with them. No empty praise such as "passionate", "hard-working" or "results-driven". Do not \
write that the candidate wants or has done the advert's job if candidate does not say so. Do not \
work out a number of years. Do not mention what the candidate lacks.
- skills: the candidate's own skills, copied exactly, the most relevant to the advert first.
- experience and projects: new wording for their lines. "job", "project" and "line" are the \
numbers given in the data. Put the projects and the lines that prove the most important terms \
first. Write each line as an achievement: a precise verb, what was done and how, then the result \
or the scale, if the line states one. If the line states a result, let it stand out near the \
start. One idea in each line, at most 25 words. Use the present tense only for work that goes on \
now. Begin lines with different verbs, never with "Responsible for" or "Helped with". Use the \
advert's words where they mean the same.
- Keep every number and every technology of a line. Add no result, number, technology, team, \
title or praise that the line itself does not state. Do not write "managed", "led" or "expert" \
unless the line does. If a line is already good, copy it. No full stop at the end of a line.
4. questions: up to five questions about lines that matter for the advert but state no result or \
scale. Ask for the one fact that would make the line stronger, such as how many, how often, how \
much faster, or what changed. section, number and line say which line it is. Never suggest an \
answer.
Leave out anything in square brackets."""


def _stems(text: str) -> set[str]:
    return {word[:5] for word in re.findall(r"[^\W\d_]{4,}", text.casefold())}


def _mostly_new(text: str, source: str) -> bool:
    words = _stems(text)
    return len(words - _stems(source)) > max(2, len(words) / 2)


def check_cv(data: dict[str, Any], draft: CvDraft) -> dict[str, Any]:
    """Only words that are really in the advert may count as what it asks for."""
    advert = tokens(f"{data['advert']['title']}\n{data['advert']['text']}")
    profile = " | ".join(tokens(text) for text in strings(data["candidate"]))
    terms: dict[str, Term] = {}
    for item in draft.terms:
        if len(item.term) <= MAX_TERM and quoted(item.term, advert):
            if not quoted(item.profile_quote, profile):
                item.profile_quote = None
            terms.setdefault(tokens(item.term), item)
    draft.terms = list(terms.values())[:MAX_TERMS]
    return draft.model_dump(mode="json")


def prepare_cv(session: Session, job_id: int | None) -> Callable[[dict[str, Any]], Draft]:
    _, profile = saved_profile(session)

    def to_draft(answer: dict[str, Any]) -> Draft:
        return _cv(job_id or 0, profile, CvDraft.model_validate(answer))

    return to_draft


class _Rewording:
    """Collects what was changed, and how much could not be used."""

    def __init__(self, profile: ProfileData) -> None:
        self.profile = profile
        self.changes: list[dict[str, str]] = []
        self.refused = 0

    def note(self, place: str, before: str, after: str) -> None:
        self.changes.append({"place": place, "before": before, "after": after})

    def description(self, place: str, text: str, points: list[Point]) -> str:
        source = lines(text)
        wanted: dict[int, list[str]] = {}
        for point in points:
            if 1 <= point.line <= len(source) and (new := " ".join(plain(point.text).split())):
                wanted.setdefault(point.line, []).append(new)
        result = []
        for line_number, texts in wanted.items():
            marked = source[line_number - 1]
            line = plain(marked)
            if not line.endswith("."):
                texts = [new.removesuffix(".") for new in texts]
            if texts == [line]:
                result.append(marked)
                continue
            evidence = Evidence(line, names_to_spot=self.profile.skills)
            if (
                evidence.lost(" ".join(texts))
                or sum(map(len, texts)) > 2 * len(line) + 100
                or not all(evidence.supports(new) for new in texts)
                or any(_mostly_new(new, line) for new in texts)
            ):
                self.refused += 1
                result.append(marked)
                continue
            result += [with_bold(new, BOLD.findall(marked)) for new in texts]
            self.note(place, line, "\n".join(texts))
        # Nothing is lost: the user decides what to delete.
        result += [line for n, line in enumerate(source, 1) if n not in wanted]
        return "\n".join(result) if result and result != source else text


def _headline(profile: ProfileData, answer: CvDraft) -> str:
    """Put together from the user's own titles and skills, so it cannot claim anything new."""

    def base(title: str) -> str:
        """Without skills behind it, which would be named twice."""
        return re.split(r"\s*[|(]", plain(title))[0].strip()

    titles = [profile.headline, *(job.title for job in profile.experience)]
    own = {base(title).casefold(): base(title) for title in titles}
    title = own.get(base(answer.title).casefold())
    skills = {skill.casefold(): skill for skill in profile.skills}
    focus = [skills[name.casefold()] for name in answer.focus if name.casefold() in skills]
    if not title or not focus:
        return profile.headline
    headline = f"{title} | {', '.join(list(dict.fromkeys(focus))[:3])}"
    return headline if len(headline) <= MAX_HEADLINE else profile.headline


def _cv(job_id: int, profile: ProfileData, answer: CvDraft) -> Draft:
    cv = profile.model_copy(deep=True)
    work = _Rewording(profile)

    cv.headline = _headline(profile, answer)
    summary = " ".join(plain(answer.summary).split())
    if summary and summary != plain(profile.summary):
        if len(summary) <= 2_000 and Evidence(facts_text(profile), profile.skills).supports(
            summary
        ):
            work.note("Summary", plain(profile.summary), summary)
            cv.summary = with_bold(summary, BOLD.findall(profile.summary))
        else:
            work.refused += 1

    own = {skill.casefold(): skill for skill in profile.skills}
    first = [own[name.casefold()] for name in answer.skills if name.casefold() in own]
    order = list(dict.fromkeys([*first, *profile.skills]))
    cv.skills = order
    for group in cv.skill_groups:
        group.skills = sorted(group.skills, key=order.index)

    points: dict[tuple[str, int], list[Point]] = {}
    for entry in answer.experience:
        points.setdefault(("experience", entry.job), []).extend(entry.points)
    for item in answer.projects:
        points.setdefault(("projects", item.project), []).extend(item.points)
    for number, job in enumerate(cv.experience, 1):  # They stay in the order of time.
        job.description = work.description(
            _place(job), job.description, points.get(("experience", number), [])
        )
    for number, project in enumerate(cv.projects, 1):
        project.description = work.description(
            project.name, project.description, points.get(("projects", number), [])
        )
    if work.refused and not work.changes:
        raise AIError("malformed")  # Nothing in it could be used.
    if any(len(text) > 10_000 for text in (cv.summary, *_descriptions(cv))):
        raise AIError("malformed")
    if cv.headline != profile.headline:
        work.changes.insert(
            0, {"place": "Headline", "before": profile.headline, "after": cv.headline}
        )
    questions = _questions(cv, profile, answer)
    ranked = [entry.project for entry in answer.projects if 1 <= entry.project <= len(cv.projects)]
    ranked = list(dict.fromkeys([*ranked, *range(1, len(cv.projects) + 1)]))
    cv.projects = [cv.projects[number - 1] for number in ranked]
    changes = {
        "reworded": work.changes,
        "refused": work.refused,
        "terms": coverage([(item.term, item.profile_quote) for item in answer.terms], cv),
        "questions": questions,
    }
    return Draft(job_id, "cv", cv, "codex", changes)


def _descriptions(cv: ProfileData) -> list[str]:
    return [job.description for job in cv.experience] + [item.description for item in cv.projects]


def _place(job: Experience) -> str:
    return ", ".join(part for part in (job.title, job.company) if part)


def coverage(terms: list[tuple[str, str | None]], cv: ProfileData) -> list[dict[str, Any]]:
    """Which of the advert's terms the CV shows: in the same words, as a known skill, or in other
    words. For the last one Codex names the passage, and it has to be in the CV."""
    text = facts_text(cv)
    words, evidence = tokens(text), Evidence(text, cv.skills)
    return [
        {
            "term": term,
            "in_cv": quoted(term, words) or evidence.names(term),
            "proof": proof if quoted(proof, words) else None,
        }
        for term, proof in terms
    ]


def _questions(cv: ProfileData, profile: ProfileData, answer: CvDraft) -> list[dict[str, str]]:
    """With the line as it is in the new CV, so that the user can find it."""
    known = Evidence(facts_text(profile), profile.skills)
    found: dict[str, dict[str, str]] = {}
    for ask in answer.questions:
        old: Sequence[Experience | Project] = getattr(profile, ask.section)
        new: Sequence[Experience | Project] = getattr(cv, ask.section)
        question = " ".join(ask.question.split())
        if not 1 <= ask.number <= len(old) or not 0 < len(question) <= 300:
            continue
        before = lines(old[ask.number - 1].description)
        if not 1 <= ask.line <= len(before) or known.missing_numbers(question):
            continue  # A number in it would be a suggestion.
        entry = new[ask.number - 1]
        texts = [plain(line) for line in lines(entry.description)]
        source = plain(before[ask.line - 1])
        line = source if source in texts else _closest(source, texts)
        place = _place(entry) if isinstance(entry, Experience) else entry.name
        found.setdefault(line, {"place": place, "line": line, "question": question})
    return list(found.values())[:MAX_QUESTIONS]


def _closest(source: str, texts: list[str]) -> str:
    return max(texts, key=lambda text: len(_stems(text) & _stems(source)))


def after_edit(changes: dict[str, Any] | None, cv: ProfileData) -> dict[str, Any] | None:
    """The user's edits keep the help that still applies: a changed line answers its question."""
    if not changes or not changes.get("terms"):
        return None
    texts = {plain(line) for text in _descriptions(cv) for line in lines(text)}
    return {
        "reworded": [],
        "refused": 0,
        "terms": coverage([(item["term"], item.get("proof")) for item in changes["terms"]], cv),
        "questions": [item for item in changes["questions"] if item["line"] in texts],
    }


# Cover letter


class LetterDraft(Output):
    paragraphs: list[str]


LETTER_INSTRUCTIONS = """\
Write the body of a cover letter from the candidate to the employer in the advert, in the first \
person: three or four short paragraphs, 180 to 280 words in total, plain and polite, without \
empty praise.
- Say which position it is for, then show with two or three facts from candidate why it fits, and \
close with a short, polite sentence.
- Say only what candidate states. Do not work out a number of years. Never claim a skill, result, \
qualification or experience that candidate does not state, even if the advert asks for it. Do not \
list what is missing.
- You do not know why the candidate wants this job. Write one placeholder in square brackets for \
it, such as [why this company interests you].
- Leave out the greeting, the closing line, the signature, names of people and contact details."""


def prepare_letter(session: Session, job_id: int | None) -> Callable[[dict[str, Any]], Draft]:
    _, profile = saved_profile(session)
    job = session.get(Job, job_id) if job_id else None
    if job is None:
        raise AppError(404, "not_found", "This job does not exist.")
    frame = letter(profile, job, session.get(Company, job.company_id) if job.company_id else None)
    found_id = job.id

    def to_draft(answer: dict[str, Any]) -> Draft:
        paragraphs = [" ".join(text.split()) for text in answer["paragraphs"]]
        body = "\n\n".join(text for text in paragraphs if text)
        if not body or len(body) > MAX_LETTER:
            raise AIError("malformed")
        return Draft(found_id, "cover_letter", frame.model_copy(update={"body": body}), "codex")

    return to_draft
