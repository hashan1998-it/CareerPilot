"""Drafts of a CV and a cover letter.

A CV draft follows what works for recruiters: find what decides in the advert, put the proof for it
where it is read first, leave out what does not help for this job, write lines as achievements, and
ask the user for results that are missing.

It can only reword. Codex gets the lines of each job and project with their numbers, and answers
with new wording for a line. Titles, employers, dates, education and contact details are copied from
the profile here. A new wording that adds or loses a number, a skill or a strong claim is not used:
the user's own line stays. The same happens to lines that Codex forgets. What it leaves out on
purpose is shown to the user, and the profile keeps it.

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
MAX_HEADLINE = 75  # One line on the page.
MIN_LINES = 2  # Of each job and project that has them.
MIN_SKILLS = 6
_EMPTY = re.compile(
    r"\b(?:passionate|(?:highly |self.)motivated|results?.(?:driven|oriented)|proven ability"
    r"|track record|team player|detail.oriented|hard.?working|fast.paced|cutting.edge|innovative"
    r"|leverag\w+|seamless\w*|spearhead\w*|robust|scalab\w+|pivotal|instrumental|adept|dynamic"
    r"|committed to excellence|ideal candidate|perfect fit)\b",
    re.I,
)
# Taking part in something. Without such a word the line would claim the whole of it.
_PART = re.compile(
    r"\b(?:contribut\w+|assist\w*|help(?:ed|ing|s)?|support(?:ed|ing|s)|participat\w+"
    r"|collaborat\w+|took part|taking part|involved in|part of)\b",
    re.I,
)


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
    leave_out: list[int]


class RewordedProject(Output):
    project: int
    points: list[Point]
    leave_out: list[int]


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
    leave_out_projects: list[int]
    leave_out_skills: list[str]
    questions: list[Ask]


CV_INSTRUCTIONS = """\
You are a senior CV writer who has also been a recruiter and a hiring manager. Write the \
strongest truthful CV of this candidate for this one job. A recruiter must see within seconds why \
the candidate fits. You present the evidence better; you never make evidence.

1. Read the advert. What problem is this person hired to solve? Separate real requirements from \
marketing, benefits and boilerplate.
- terms: the eight to twelve things that decide who gets an interview: first what is mandatory, \
then the main duties, then what is an advantage. Copy each one exactly from the advert, in one to \
four words. Leave out general phrases such as "team player". profile_quote: a short passage \
copied exactly from one candidate field that proves it, also when it says so in other words, such \
as a BSc for a bachelor's degree. Null if nothing proves it; related is not enough. JavaScript \
does not prove TypeScript, Docker does not prove Kubernetes, using an API does not prove building \
one.

2. Weigh the evidence. Paid work counts more than an internship, that more than a personal or \
study project, and that more than a skill that is only listed. Recent and measured counts more.

3. Choose. The candidate keeps the full version, so this CV needs only what helps for this job.
- leave_out in each job: the numbers of lines that say little for this job or repeat another \
line. Keep three to five lines for the current or most relevant job, two to four for others, one \
or two for old ones. Keep results and anything distinctive, even without a matching term. In a \
project keep the line that says what it is for and the one or two contributions that set it \
apart.
- leave_out_projects: projects that do not help. Keep the two or three best ones, more when the \
candidate has little paid work.
- leave_out_skills: skills that have nothing to do with this job or only repeat another skill, \
copied exactly. Never a relevant skill that was used in paid work.
If in doubt, keep it.

4. Write.
- title: one of the candidate's own job titles, or the title in their headline, whichever is \
closest to the advert. Copy it exactly. focus: the two or three of the candidate's own skills \
that matter most for the advert, copied exactly: core technologies, not office or planning tools.
- summary: two to four sentences, 40 to 60 words, without "I". First who the candidate is, with \
the experience closest to the job. Then the strongest proof for the most important terms: \
something specific that was done, with its number or result if candidate has one. Show both \
technical skill and commercial experience, as far as candidate has them. Each sentence must prove \
something the advert asks for. Leave out details that the advert does not ask for; they stay in \
the lines below. Use a personal project only for an important term that nothing else proves, call \
it one, and do not describe its features. Do not use the same main verb in two sentences. Do not \
end with a weak or narrow detail and do not list the skills again. Do not name the employer, say \
what the candidate seeks, describe their character or promise anything. If it could stand on a \
hundred other CVs, write it again. Do not work out a number of years. Do not mention what the \
candidate lacks.
- skills: the candidate's own skills, copied exactly, the most relevant to the advert first: core \
engineering skills, then tools for planning, office work and communication.
- experience and projects: new wording for the lines you keep. "job", "project" and "line" are \
the numbers given in the data. The most relevant projects first, and in each job and project the \
strongest line for this job first. In a project the first line is the one that says what it does \
and for whom, clear to a reader who has never heard of it. Each line: a precise verb, what was \
done and how, and what it delivered or the result, as far as the line states it. Without a \
number, show the scope, the function delivered or the problem solved, if the line states it. One \
idea in each line, usually 12 to 28 words; short is fine when there is no more to say. Present \
tense for duties that go on now, past tense for everything finished, also in the current job. Use \
the exact engineering term for what the line describes, and natural word pairs: features are \
implemented, requests are handled or resolved, never "delivered customer requests". Different \
verbs, never "Responsible for" or "Helped with". Use the advert's words where they mean the same, \
never as a list of keywords.
- Do not say the same thing twice. The summary gives the value of the candidate in short, jobs \
show commercial work, projects show further technical depth.

5. Stay true.
- Keep every number and every technology of a line you keep. Add no result, number, technology, \
team, title or praise that the line itself does not state.
- Taking part is not leading, assisting is not owning, building is not architecture, a personal \
project is not a job, planned is not finished, implemented is not deployed, deployed is not \
released, and knowing a tool is not being an expert. Do not turn a contribution into a success of \
the candidate alone: if the line says "contributed", "assisted", "supported" or "helped", say so \
too, as in "Contributed to" or "Supported". Do not write "managed", "led", "optimised" or \
"improved" unless the line says so. Never add endings such as "improving performance", \
"increasing efficiency" or "ensuring scalability".
- Write like an experienced editor: clear, specific, human. No "passionate", "results-driven", \
"proven track record", "leveraged", "spearheaded", "robust and scalable", "cutting-edge" or \
"seamless", and no other phrase that says nothing.
- If a line is already good, copy it. No full stop at the end of a line. Leave out anything in \
square brackets.

6. questions: up to five questions about lines that matter for the advert but state no result or \
scale. Ask for the one fact that would make the line stronger, such as how many, how often, how \
much faster, or what changed. If no line of a project you keep says what it is for, ask that \
first. section, number and line say which line it is. Never suggest an answer.

Before you answer, read everything once more as an editor. Is each sentence natural, correct \
English without a needless word? Would a stranger understand what each project is for? Is the \
strongest true achievement in the summary or in the first lines of the latest job? And could the \
candidate defend each sentence in the interview with what the data says? If not, correct it."""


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


def _empty(text: str, source: str) -> bool:
    """Stock phrases that the user did not write."""
    own = {word.casefold() for word in _EMPTY.findall(source)}
    return any(word.casefold() not in own for word in _EMPTY.findall(text))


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
        self.left_out: list[dict[str, Any]] = []

    def leave_out(self, place: str, text: str, **whole: Any) -> None:
        """`whole` is what the user needs to add it back, if that is more than the text."""
        if plain(text) != text:
            whole["marked"] = text
        self.left_out.append({"place": place, "text": plain(text), **whole})

    def note(self, place: str, before: str, after: str) -> None:
        self.changes.append({"place": place, "before": before, "after": after})

    def description(self, place: str, text: str, points: list[Point], leave_out: set[int]) -> str:
        source = lines(text)
        gone = {number for number in leave_out if 1 <= number <= len(source)}
        if len(source) - len(gone) < min(MIN_LINES, len(source)):
            gone = set()  # Too little would be left of this job.
        points = [point for point in points if point.line not in gone]
        for number in sorted(gone):
            self.leave_out(place, source[number - 1])
        wanted: dict[int, list[str]] = {}
        for point in points:
            if 1 <= point.line <= len(source) and (new := " ".join(plain(point.text).split())):
                wanted.setdefault(point.line, []).append(new)
        result = []
        for line_number, texts in wanted.items():
            marked = source[line_number - 1]
            line = plain(marked)
            stop = "." if line.endswith(".") else ""  # As the user does it.
            texts = [new.removesuffix(".") + stop for new in texts]
            if texts == [line]:
                result.append(marked)
                continue
            evidence = Evidence(line, names_to_spot=self.profile.skills)
            if (
                evidence.lost(" ".join(texts))
                or (_PART.search(line) and not all(_PART.search(new) for new in texts))
                or sum(map(len, texts)) > 2 * len(line) + 100
                or not all(evidence.supports(new) for new in texts)
                or any(_mostly_new(new, line) for new in texts)
                or any(_empty(new, line) for new in texts)
            ):
                self.refused += 1
                result.append(marked)
                continue
            result += [with_bold(new, BOLD.findall(marked)) for new in texts]
            self.note(place, line, "\n".join(texts))
        # Nothing is lost: the user decides what to delete.
        result += [line for n, line in enumerate(source, 1) if n not in wanted and n not in gone]
        return "\n".join(result) if result and result != source else text


def _headline(profile: ProfileData, answer: CvDraft) -> str:
    """Put together from the user's own titles and skills, so it cannot claim anything new."""

    def base(title: str) -> str:
        """Without skills behind it, which would be named twice."""
        return re.split(r"\s*[|(]", plain(title))[0].strip()

    titles = [profile.headline, *(job.title for job in profile.experience)]
    own = {base(title).casefold(): base(title) for title in titles}
    title = own.get(base(answer.title).casefold())
    skills = {skill.casefold(): base(skill) for skill in profile.skills}
    focus = [skills[name.casefold()] for name in answer.focus if name.casefold() in skills]
    if not title:
        return profile.headline
    focus = list(dict.fromkeys(focus))[:3]
    while focus:
        headline = f"{title} | {', '.join(focus)}"
        if len(headline) <= MAX_HEADLINE:
            return headline
        focus.pop()
    return profile.headline


def _cv(job_id: int, profile: ProfileData, answer: CvDraft) -> Draft:
    cv = profile.model_copy(deep=True)
    work = _Rewording(profile)

    cv.headline = _headline(profile, answer)
    summary = " ".join(plain(answer.summary).split())
    if summary and summary != plain(profile.summary):
        facts = facts_text(profile)
        fine = Evidence(facts, profile.skills).supports(summary) and not _empty(summary, facts)
        if len(summary) <= 2_000 and fine:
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
    cv.skill_groups.sort(key=lambda group: min(map(order.index, group.skills), default=len(order)))

    points: dict[tuple[str, int], list[Point]] = {}
    gone: dict[tuple[str, int], set[int]] = {}
    for entry in answer.experience:
        points.setdefault(("experience", entry.job), []).extend(entry.points)
        gone.setdefault(("experience", entry.job), set()).update(entry.leave_out)
    for item in answer.projects:
        points.setdefault(("projects", item.project), []).extend(item.points)
        gone.setdefault(("projects", item.project), set()).update(item.leave_out)
    for number, job in enumerate(cv.experience, 1):  # They stay in the order of time.
        job.description = work.description(
            _place(job),
            job.description,
            points.get(("experience", number), []),
            gone.get(("experience", number), set()),
        )
    _leave_out_skills(cv, answer, work)
    unwanted = {number for number in answer.leave_out_projects if 1 <= number <= len(cv.projects)}
    if len(unwanted) == len(cv.projects):
        unwanted = set()
    for number, project in enumerate(cv.projects, 1):
        if number in unwanted:
            work.leave_out("Projects", project.name, project=project.model_dump(mode="json"))
            continue
        project.description = work.description(
            project.name,
            project.description,
            points.get(("projects", number), []),
            gone.get(("projects", number), set()),
        )
    if work.refused and not work.changes:
        raise AIError("malformed")  # Nothing in it could be used.
    if any(len(text) > 10_000 for text in (cv.summary, *_descriptions(cv))):
        raise AIError("malformed")
    if cv.headline != profile.headline:
        work.changes.insert(
            0, {"place": "Headline", "before": profile.headline, "after": cv.headline}
        )
    questions = _questions(cv, profile, answer, unwanted, work.left_out)
    ranked = [entry.project for entry in answer.projects if 1 <= entry.project <= len(cv.projects)]
    ranked = list(dict.fromkeys([*ranked, *range(1, len(cv.projects) + 1)]))
    cv.projects = [cv.projects[number - 1] for number in ranked if number not in unwanted]
    changes = {
        "reworded": work.changes,
        "refused": work.refused,
        "terms": coverage([(item.term, item.profile_quote) for item in answer.terms], cv),
        "questions": questions,
        "left_out": work.left_out,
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


def _leave_out_skills(cv: ProfileData, answer: CvDraft, work: _Rewording) -> None:
    """Never a skill that the advert's own terms or the job lines in this CV name."""
    asked = " | ".join(
        tokens(plain(text))
        for text in (*(i.term for i in answer.terms), *(job.description for job in cv.experience))
    )
    named = {name.casefold() for name in answer.leave_out_skills}
    gone = [name for name in cv.skills if name.casefold() in named and not quoted(name, asked)]
    if not gone or len(cv.skills) - len(gone) < min(MIN_SKILLS, len(cv.skills)):
        return
    groups = [
        {"name": group.name, "skills": [name for name in group.skills if name in gone]}
        for group in cv.skill_groups
    ]
    groups = [group for group in groups if group["skills"]]
    work.leave_out("Skills", ", ".join(gone), skills=gone, skill_groups=groups)
    for group in cv.skill_groups:
        group.skills = [name for name in group.skills if name not in gone]
    cv.skill_groups = [group for group in cv.skill_groups if group.skills]
    cv.skills = [name for name in cv.skills if name not in gone]


def _questions(
    cv: ProfileData,
    profile: ProfileData,
    answer: CvDraft,
    unwanted: set[int],
    left_out: list[dict[str, Any]],
) -> list[dict[str, str]]:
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
        if ask.section == "projects" and ask.number in unwanted:
            continue
        entry = new[ask.number - 1]
        texts = [plain(line) for line in lines(entry.description)]
        source = plain(before[ask.line - 1])
        place = _place(entry) if isinstance(entry, Experience) else entry.name
        if any((item["place"], item["text"]) == (place, source) for item in left_out):
            continue
        line = source if source in texts else _closest(source, texts)
        found.setdefault(line, {"place": place, "line": line, "question": question})
    return list(found.values())[:MAX_QUESTIONS]


def _closest(source: str, texts: list[str]) -> str:
    return max(texts, key=lambda text: len(_stems(text) & _stems(source)))


def _is_back(item: dict[str, Any], cv: ProfileData) -> bool:
    if item["place"] == "Projects":
        return item["text"] in [project.name for project in cv.projects]
    if item["place"] == "Skills":
        return set(item.get("skills", [item["text"]])) <= set(cv.skills)
    entries = [(_place(job), job.description) for job in cv.experience]
    entries += [(project.name, project.description) for project in cv.projects]
    return any(
        place == item["place"] and item["text"] in map(plain, lines(text))
        for place, text in entries
    )


def after_edit(changes: dict[str, Any] | None, cv: ProfileData) -> dict[str, Any] | None:
    """The user's edits keep the help that still applies: a changed line answers its question."""
    if not changes or not (changes.get("terms") or changes.get("left_out")):
        return None
    texts = {plain(line) for text in _descriptions(cv) for line in lines(text)}
    return {
        "reworded": [],
        "refused": 0,
        "terms": coverage([(t["term"], t.get("proof")) for t in changes.get("terms", [])], cv),
        "questions": [item for item in changes.get("questions", []) if item["line"] in texts],
        "left_out": [item for item in changes.get("left_out", []) if not _is_back(item, cv)],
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
