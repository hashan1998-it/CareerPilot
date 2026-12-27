"""The steps for applying to one job. Fixed rules, no AI. The user does every step themselves.

Text from the advert is only quoted, and always marked as the advert's words.
"""

import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Literal
from urllib.parse import urlsplit

from pydantic import BaseModel

from careerpilot.discovery.catalogue import MANUAL, info
from careerpilot.profile.parse import EMAIL

StepId = Literal["advert", "conditions", "cv", "cover_letter", "send", "record"]
# Sites on which jobs are only added by hand, because CareerPilot may not read them.
SITES = {
    "topjobs.lk": "TopJobs", "xpressjobs.lk": "XpressJobs", "ikman.lk": "ikman",
    "linkedin.com": "LinkedIn", "indeed.com": "Indeed", "wellfound.com": "Wellfound",
}  # fmt: skip
_INSTRUCTION = re.compile(
    r"\b(subject line|subject of|as the subject|in the subject|quot(?:e|ing) the|"
    r"reference (?:no|number|code)|cover(?:ing)? letter|portfolio|deadline|closing date|"
    r"apply (?:by|before|via|through|to|at|on)|(?:send|e-?mail|forward|submit) (?:us )?(?:your|a)|"
    r"non-related referees|how to apply)\b",
    re.I,
)
_PAYMENT = re.compile(
    r"\b(?:training|registration|processing|application|security|refundable|visa|joining)\s+"
    r"(?:\w+\s+)?(?:fees?|deposits?|charges?|payments?)\b",
    re.I,
)
INTERNATIONAL = {"remoteok", "weworkremotely"}
MAX_QUOTES = 4
MAX_QUOTE = 240


class Link(BaseModel):
    label: str
    url: str


class Step(BaseModel):
    id: StepId
    title: str
    points: list[str]
    warnings: list[str] = []
    quotes: list[str] = []  # The advert's own words.
    links: list[Link] = []


@dataclass
class Written:
    """A document for this job."""

    version: int
    notes: list[str]  # What the fact check found.


@dataclass
class Facts:
    description: str
    ended: bool
    expires_at: datetime | None
    listings: list[tuple[str, str | None]]  # The key of the source, and the address.
    checks: list[dict[str, Any]] | None  # Eligibility, or None without a score.
    documents: dict[str, Written] = field(default_factory=dict)


def _sentences(text: str) -> list[str]:
    parts = (part.strip(" •-\t") for part in re.split(r"\n+|(?<=[.!?])\s+", text))
    return [part for part in parts if part]


def _quotes(pattern: re.Pattern[str], sentences: list[str]) -> list[str]:
    found = dict.fromkeys(sentence for sentence in sentences if pattern.search(sentence))
    return [s if len(s) <= MAX_QUOTE else f"{s[:MAX_QUOTE]}…" for s in found][:MAX_QUOTES]


def site_name(key: str, url: str | None) -> str | None:
    """The name of the place where the advert is, if it is known."""
    if key != MANUAL:
        return info(key).name
    host = (urlsplit(url or "").hostname or "").removeprefix("www.")
    return next((n for site, n in SITES.items() if host == site or host.endswith(f".{site}")), None)


def _links(facts: Facts) -> list[Link]:
    links = []
    for key, url in facts.listings:
        if url:
            name = site_name(key, url)
            links.append(
                Link(label=f"Open on {name}" if name else "Open original listing", url=url)
            )
    return links


def _how_to_send(facts: Facts) -> list[str]:
    points = []
    for key, url in facts.listings:
        source, name = info(key), site_name(key, url)
        if source.kind == "employer":
            text = f"This is {name}'s own job board. Apply with the form on the advert's page."
        elif key == MANUAL and name:
            text = f"Open the advert on {name} and apply there. Sign in yourself if it asks you to."
        elif key == MANUAL and url:
            text = "Open the original listing and follow its instructions."
        elif key == MANUAL:
            text = "No web address is saved for this job. Apply where you found the advert."
        elif key in INTERNATIONAL:
            text = (
                f"Open the advert on {name}, which leads to the employer. Look the employer up "
                "before you give personal details."
            )
        else:
            text = f"Open the advert on {name} and follow its instructions."
        points.append(text)
    return list(dict.fromkeys(points))


def _document(facts: Facts, kind: Literal["cv", "cover_letter"]) -> Step:
    name = "CV" if kind == "cv" else "cover letter"
    written = facts.documents.get(kind)
    if written is None:
        points = [f"There is no {name} for this job yet. Start one in the Documents tab."]
        if kind == "cover_letter":
            points.append("Not every employer asks for one. Tick this if you do not need it.")
        return Step(id=kind, title=f"Prepare your {name}", points=points)
    return Step(
        id=kind,
        title=f"Prepare your {name}",
        points=[
            f"Version {written.version} is ready in the Documents tab. "
            "Read it once more, then download it."
        ],
        warnings=written.notes,
    )


def checklist(facts: Facts) -> list[Step]:
    sentences = _sentences(facts.description)

    advert = Step(
        id="advert",
        title="Read the original advert",
        points=["Check that the vacancy is still open and that nothing has changed."],
        links=_links(facts),
    )
    if facts.ended:
        advert.warnings.append("This vacancy has closed or is no longer listed by its source.")
    elif facts.expires_at is None:
        advert.points.append("The source does not give a closing date.")

    conditions = Step(id="conditions", title="Check that you can apply", points=[], links=[])
    if facts.checks is None:
        conditions.points.append("Save your profile to have the conditions checked.")
    for check in facts.checks or []:
        if check["status"] == "fail":
            conditions.warnings.append(check["reason"])
        elif check["status"] == "unknown":
            conditions.points.append(check["reason"])
            if check.get("quote"):
                conditions.quotes.append(check["quote"])
    if not conditions.points and not conditions.warnings:
        conditions.points.append("CareerPilot found nothing that rules you out. Check it yourself.")
    if payments := _quotes(_PAYMENT, sentences):
        conditions.warnings.append(
            "The advert may ask for money. Do not pay to apply for a job or to start one."
        )
        conditions.quotes += payments

    send = Step(
        id="send",
        title="Send your application",
        points=_how_to_send(facts),
        quotes=_quotes(_INSTRUCTION, sentences),
        links=_links(facts),
    )
    if emails := list(dict.fromkeys(EMAIL.findall(facts.description))):
        send.points.append(
            f"The advert gives this email address: {', '.join(emails[:3])}. "
            "Check that it belongs to the employer."
        )
    send.points.append("CareerPilot never sends anything for you.")

    record = Step(
        id="record",
        title="Record it",
        points=["When you have applied, choose “I have applied” and set a reminder to follow up."],
    )
    return [
        advert, conditions, _document(facts, "cv"), _document(facts, "cover_letter"), send, record,
    ]  # fmt: skip
