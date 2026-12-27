"""Drafts of a CV and a cover letter.

A CV draft can only reword. Codex gets the lines of each job with their numbers, and answers with
new wording for a line. Titles, employers, dates, education and contact details are copied from
the profile here. A new wording that adds or loses a number, a skill or a strong claim is not used:
the user's own line stays. The same happens to lines that Codex leaves out.

A letter is free text, so it is not changed here. The document page checks its facts.
"""

import re
from collections.abc import Callable
from typing import Any

from sqlalchemy.orm import Session

from careerpilot.ai.output import Output
from careerpilot.ai.provider import AIError
from careerpilot.ai.reports import advert_data, cleaner, more_facts, saved_profile
from careerpilot.documents.content import letter
from careerpilot.documents.facts import Evidence, facts_text
from careerpilot.documents.store import Draft
from careerpilot.errors import AppError
from careerpilot.models import Company, Job
from careerpilot.profile.markup import BOLD, lines, plain, with_bold
from careerpilot.profile.schema import ProfileData

MAX_LINE = 1_000
MAX_LINES_TOTAL = 20_000
MAX_LETTER = 6_000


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


class Point(Output):
    line: int
    text: str


class Reworded(Output):
    job: int
    points: list[Point]


class CvDraft(Output):
    summary: str
    skills: list[str]
    experience: list[Reworded]


CV_INSTRUCTIONS = """\
Reword the candidate's CV so that it fits the advert better. Every fact must stay the same.
- summary: two to four sentences without "I", based only on candidate. Do not work out a number \
of years. Do not mention what the candidate lacks.
- skills: the candidate's own skills, copied exactly, with the most relevant to the advert first.
- experience: for each job, new wording for its lines. "job" and "line" are the numbers given in \
the data. Put the most relevant lines first. Start with a verb, be short and concrete, and use \
the advert's words where they mean the same. Keep every number and every technology of the line. \
Add no result, number, technology, team, title or praise that the line itself does not state. If \
a line is already good, copy it.
Leave out anything in square brackets."""


def _stems(text: str) -> set[str]:
    return {word[:5] for word in re.findall(r"[^\W\d_]{4,}", text.casefold())}


def _mostly_new(text: str, source: str) -> bool:
    words = _stems(text)
    return len(words - _stems(source)) > max(2, len(words) / 2)


def prepare_cv(session: Session, job_id: int | None) -> Callable[[dict[str, Any]], Draft]:
    _, profile = saved_profile(session)

    def to_draft(answer: dict[str, Any]) -> Draft:
        return _cv(job_id or 0, profile, CvDraft.model_validate(answer))

    return to_draft


def _cv(job_id: int, profile: ProfileData, answer: CvDraft) -> Draft:
    cv = profile.model_copy(deep=True)
    reworded: list[dict[str, str]] = []
    refused = 0

    summary = " ".join(plain(answer.summary).split())
    if summary and summary != plain(profile.summary):
        if len(summary) <= 2_000 and Evidence(facts_text(profile), profile.skills).supports(
            summary
        ):
            reworded.append(
                {"place": "Summary", "before": plain(profile.summary), "after": summary}
            )
            cv.summary = with_bold(summary, BOLD.findall(profile.summary))
        else:
            refused += 1

    own = {skill.casefold(): skill for skill in profile.skills}
    first = [own[name.casefold()] for name in answer.skills if name.casefold() in own]
    order = list(dict.fromkeys([*first, *profile.skills]))
    cv.skills = order
    for group in cv.skill_groups:
        group.skills = sorted(group.skills, key=order.index)

    points: dict[int, list[Point]] = {}
    for entry in answer.experience:
        points.setdefault(entry.job, []).extend(entry.points)
    for number, job in enumerate(cv.experience, 1):
        source = lines(job.description)
        wanted: dict[int, list[str]] = {}
        for point in points.get(number, []):
            if 1 <= point.line <= len(source) and (text := " ".join(plain(point.text).split())):
                wanted.setdefault(point.line, []).append(text)
        result = []
        for line_number, texts in wanted.items():
            marked = source[line_number - 1]
            line = plain(marked)
            if texts == [line]:
                result.append(marked)
                continue
            evidence = Evidence(line, names_to_spot=profile.skills)
            if (
                evidence.lost(" ".join(texts))
                or sum(map(len, texts)) > 2 * len(line) + 100
                or not all(evidence.supports(text) for text in texts)
                or any(_mostly_new(text, line) for text in texts)
            ):
                refused += 1
                result.append(marked)
                continue
            result += [with_bold(text, BOLD.findall(marked)) for text in texts]
            reworded.append(
                {
                    "place": ", ".join(p for p in (job.title, job.company) if p),
                    "before": line,
                    "after": "\n".join(texts),
                }
            )
        # Nothing is lost: the user decides what to delete.
        result += [line for n, line in enumerate(source, 1) if n not in wanted]
        if result and result != source:
            job.description = "\n".join(result)
    if refused and not reworded:
        raise AIError("malformed")  # Nothing in it could be used.
    if len(cv.summary) > 10_000 or any(len(job.description) > 10_000 for job in cv.experience):
        raise AIError("malformed")
    return Draft(job_id, "cv", cv, "codex", {"reworded": reworded, "refused": refused})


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
