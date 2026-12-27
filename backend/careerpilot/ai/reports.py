"""Job and company reports: what is sent, what must come back, and how it is checked.

The AI must quote its evidence. A quote that is not really in the advert or the profile is not
shown, and what depended on it is removed or marked as unclear. That catches invented evidence;
it cannot prove that a conclusion drawn from a real quote is right.
"""

import re
from collections.abc import Callable
from typing import Any, Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from careerpilot.ai.output import Output
from careerpilot.ai.provider import AIError
from careerpilot.errors import AppError
from careerpilot.matching.service import load_preferences
from careerpilot.models import Company, Job, JobSource, Profile, Source
from careerpilot.profile.markup import plain
from careerpilot.profile.schema import ProfileData

MAX_ADVERT = 15_000
MAX_COMPANY_ADVERT = 8_000  # There can be several of these.
MAX_PROFILE_TEXT = 3_000  # For each job or course.
MAX_ADVERTS = 5
MAX_ITEMS = 25
# Its owner's signals do not permit AI input, so its adverts are only used when the user asks
# for a report on that very job (docs/JOB_SOURCES.md).
NOT_UNASKED = "remoteok"

EMAIL = re.compile(r"[^\s@<>()]+@[^\s@<>()]+\.\w+")
LINK = re.compile(r"(?:https?://|www\.)\S+", re.I)
PHONE = re.compile(r"(?<![\w.])\+?\(?\d(?:[\s().-]{0,2}\d){8,14}(?!\w)")


def without_contacts(text: str, *names: str) -> str:
    """Contact details, of the user or of a recruiter, are not needed for a report."""
    text = PHONE.sub("[phone]", EMAIL.sub("[email]", text))
    for name in names:
        # The full name and its longer parts: "Nimal" alone also identifies the user.
        for part in [name, *(word for word in name.split() if len(word) > 2)]:
            text = re.sub(rf"(?<!\w){re.escape(part)}(?!\w)", "[name]", text, flags=re.I)
    return text


# What is sent


def _job(session: Session, job_id: int | None) -> Job:
    job = session.get(Job, job_id) if job_id else None
    if job is None:
        raise AppError(404, "not_found", "This job does not exist.")
    return job


def _advert(job: Job, limit: int) -> dict[str, Any]:
    text = without_contacts(job.description or "")
    return {
        "title": job.title,
        "posted": f"{job.published_at:%Y-%m-%d}" if job.published_at else None,
        "location": ", ".join(p for p in (job.city, job.country) if p) or job.location_text,
        "accepts_applicants_from": job.allowed_countries,
        "way_of_working": job.work_mode,
        "employment_type": job.employment_type,
        "text": text[:limit],
        "text_was_cut": len(text) > limit,
    }


def saved_profile(session: Session) -> tuple[int, ProfileData]:
    row = session.scalar(select(Profile).order_by(Profile.id).limit(1))
    if row is None or row.version == 0:
        raise AppError(409, "no_profile", "Save your profile first.")
    return row.id, ProfileData.model_validate(row.verified_json)


def advert_data(session: Session, job_id: int | None) -> dict[str, Any]:
    job = _job(session, job_id)
    if not job.description:
        raise AppError(409, "no_text", "This job has no description to examine.")
    company = session.get(Company, job.company_id) if job.company_id else None
    return _advert(job, MAX_ADVERT) | {"company": company and company.name}


def cleaner(profile: ProfileData) -> Callable[[str], str]:
    """Removes what identifies the user from a piece of the profile."""

    def clean(text: str) -> str:
        text = LINK.sub("[link]", plain(text))
        if re.search(r"[\d,]", profile.location):  # An address, not just the name of a city.
            text = re.sub(re.escape(profile.location), "[address]", text, flags=re.I)
        return without_contacts(text, profile.full_name)[:MAX_PROFILE_TEXT]

    return clean


def more_facts(profile: ProfileData, clean: Callable[[str], str]) -> dict[str, Any]:
    """References are other people, so they are left out."""
    return {
        "headline": clean(profile.headline),
        "projects": [
            {
                "name": clean(project.name),
                "technologies": clean(project.technologies),
                "description": clean(project.description),
            }
            for project in profile.projects
        ],
        "achievements": [clean(item.text) for item in profile.achievements],
    }


def job_data(session: Session, job_id: int | None) -> dict[str, Any]:
    advert = advert_data(session, job_id)
    profile_id, profile = saved_profile(session)
    wishes = load_preferences(session, profile_id)
    clean = cleaner(profile)

    # Name, email, phone, address and links are left out on purpose.
    candidate = {
        "summary": clean(profile.summary),
        "skills": [clean(skill) for skill in profile.skills],
        "experience": [
            {
                "title": clean(entry.title),
                "company": clean(entry.company),
                "start": entry.start,
                "end": "now" if entry.current else entry.end,
                "description": clean(entry.description),
            }
            for entry in profile.experience
        ],
        "education": [
            {
                "qualification": clean(entry.qualification),
                "institution": clean(entry.institution),
                "start": entry.start,
                "end": entry.end,
                "grade": clean(entry.grade),
                "score": clean(entry.score),
                "details": clean(entry.details),
            }
            for entry in profile.education
        ],
        **more_facts(profile, clean),
        "certifications": [clean(name) for name in profile.certifications],
        "languages": [clean(name) for name in profile.languages],
        "may_work_in": wishes.eligibility.countries,
        "willing_to_relocate": wishes.eligibility.willing_to_relocate,
        "wanted_job_titles": wishes.roles,
    }
    return {"advert": advert, "candidate": candidate}


def company_data(session: Session, job_id: int | None) -> dict[str, Any]:
    """Only what this employer's own adverts say. No website is contacted."""
    job = _job(session, job_id)
    company = session.get(Company, job.company_id) if job.company_id else None
    if company is None:
        raise AppError(409, "no_company", "This job does not state the company.")
    others = select(JobSource.job_id).join(Source).where(Source.key != NOT_UNASKED)
    same = session.scalars(
        select(Job)
        .where(Job.company_id == company.id, Job.id != job.id, Job.id.in_(others))
        .where(Job.description.is_not(None), Job.state == "active")
        .order_by(Job.id.desc())
        .limit(MAX_ADVERTS - 1)
    ).all()
    adverts = [advert for advert in (job, *same) if advert.description]
    if not adverts:
        raise AppError(409, "no_text", "This job has no description to examine.")
    return {
        "company": company.name,
        "adverts": [
            {"number": number, "job_id": advert.id} | _advert(advert, MAX_COMPANY_ADVERT)
            for number, advert in enumerate(adverts, 1)
        ],
    }


# What must come back


class Requirement(Output):
    requirement: str
    importance: Literal["required", "advantage"]
    status: Literal["met", "partly", "not_shown", "unclear"]
    advert_quote: str
    profile_quote: str | None
    explanation: str


class Condition(Output):
    condition: str
    advert_quote: str


class JobReport(Output):
    summary: str
    requirements: list[Requirement]
    conditions: list[Condition]
    keywords: list[str]
    unknowns: list[str]
    recommendation: Literal["apply", "consider", "skip", "unclear"]
    reasons: list[str]


JOB_INSTRUCTIONS = """\
Compare the advert with the candidate, for the candidate to read. Address them as "you" and use \
plain, short sentences.
- summary: two or three sentences on what the job is and how well it fits.
- requirements: each skill, experience or qualification the advert asks for. advert_quote is a \
short passage copied exactly from advert.text. profile_quote is a short passage copied exactly \
from one candidate field, or null. Use "met" or "partly" only with a profile_quote. Use \
"not_shown" when the profile does not mention it: that does not mean the candidate lacks it. Use \
"unclear" when you cannot tell.
- conditions: limits on who may apply, such as country, visa, age, licence or working hours, \
with an exact advert_quote. Empty if there are none.
- keywords: up to 15 terms from the advert, written as there, that an applicant tracking system \
may look for.
- unknowns: important things the advert does not say, such as salary or closing date.
- recommendation and reasons: honest advice with up to four reasons. Use "unclear" when the \
advert says too little.
Do not judge the candidate on age, gender, ethnicity, religion, health or family."""


class Fact(Output):
    topic: Literal[
        "business", "size", "locations", "customers", "technology", "culture", "benefits", "hiring"
    ]
    statement: str
    advert_number: int
    quote: str


class Concern(Output):
    concern: str
    advert_number: int
    quote: str


class CompanyReport(Output):
    summary: str
    facts: list[Fact]
    concerns: list[Concern]
    not_found: list[str]
    questions: list[str]


COMPANY_INSTRUCTIONS = """\
Describe the company to someone who thinks about applying, using only its own adverts below. Do \
not use anything you know about the company from elsewhere, even if you are sure.
- summary: two or three plain sentences.
- facts: what the adverts say about the company, each with the advert's number and a short quote \
copied exactly from that advert's text.
- concerns: things in the adverts that deserve a question or caution, such as unpaid work, fees, \
vague duties or unusual hours, each with an exact quote. Empty if there are none.
- not_found: important things the adverts do not say, such as size, ownership or salary.
- questions: up to five good questions to ask the employer."""


# How it is checked


def _tokens(text: str) -> str:
    """Letters and digits only, because quotes often change bullets, dashes and line breaks."""
    return f" {' '.join(re.findall(r'[^\W_]+[+#]*', text.casefold()))} "


def _quoted(quote: str | None, text: str) -> bool:
    parts = [_tokens(part) for part in re.split(r"\.\.\.|…", quote or "")]
    parts = [part for part in parts if part.strip()]
    return bool(parts) and all(part in text for part in parts)


def _strings(node: Any) -> list[str]:
    if isinstance(node, dict):
        return [text for value in node.values() for text in _strings(value)]
    if isinstance(node, list):
        return [text for value in node for text in _strings(value)]
    return [node] if isinstance(node, str) else []


def check_job(data: dict[str, Any], report: JobReport) -> dict[str, Any]:
    advert = _tokens(f"{data['advert']['title']}\n{data['advert']['text']}")
    # One field per line, joined by a mark that no quote can contain.
    profile = " | ".join(_tokens(text) for text in _strings(data["candidate"]))
    requirements = []
    removed = 0
    for item in report.requirements[:MAX_ITEMS]:
        if not _quoted(item.advert_quote, advert):
            removed += 1
            continue
        if not _quoted(item.profile_quote, profile):
            if item.profile_quote:
                removed += 1
            item.profile_quote = None
            if item.status in ("met", "partly"):
                item.status = "unclear"
                item.explanation = "The evidence given for this was not found in your profile."
        requirements.append(item)
    conditions = [item for item in report.conditions if _quoted(item.advert_quote, advert)]
    removed += len(report.conditions) - len(conditions)
    if report.requirements and not requirements:
        raise AIError("malformed")  # Nothing in it can be trusted.
    keywords = dict.fromkeys(word for word in report.keywords if _quoted(word, advert))
    result = report.model_dump(mode="json")
    return result | {
        "requirements": [item.model_dump(mode="json") for item in requirements],
        "conditions": [item.model_dump(mode="json") for item in conditions[:MAX_ITEMS]],
        "keywords": [
            {"term": word, "in_profile": _quoted(word, profile)} for word in list(keywords)[:15]
        ],
        "unknowns": report.unknowns[:MAX_ITEMS],
        "reasons": report.reasons[:4],
        "removed": removed,
    }


def check_company(data: dict[str, Any], report: CompanyReport) -> dict[str, Any]:
    adverts = {
        advert["number"]: (_tokens(f"{advert['title']}\n{advert['text']}"), advert)
        for advert in data["adverts"]
    }

    def supported(item: Fact | Concern) -> bool:
        text, _ = adverts.get(item.advert_number, ("", None))
        return _quoted(item.quote, text)

    facts = [item for item in report.facts if supported(item)]
    concerns = [item for item in report.concerns if supported(item)]
    if report.facts and not facts:
        raise AIError("malformed")
    return report.model_dump(mode="json") | {
        "facts": [item.model_dump(mode="json") for item in facts[:MAX_ITEMS]],
        "concerns": [item.model_dump(mode="json") for item in concerns[:MAX_ITEMS]],
        "not_found": report.not_found[:MAX_ITEMS],
        "questions": report.questions[:5],
        "removed": len(report.facts) - len(facts) + len(report.concerns) - len(concerns),
        # Kept with the report, so that it can still name its sources if a job changes.
        "sources": [
            {key: advert[key] for key in ("number", "job_id", "title", "posted")}
            for _, advert in adverts.values()
        ],
    }
