"""What a document contains, and how one is started from the saved profile."""

from datetime import date
from typing import Any, Literal

from careerpilot.models import Company, Job
from careerpilot.profile.schema import Block, Email, Line, ProfileData, RequiredLine, Strict

DocumentKind = Literal["cv", "cover_letter"]


class Letter(Strict):
    full_name: RequiredLine
    email: Email | None = None
    phone: Line = ""
    location: Line = ""
    date: Line = ""
    recipient: Line = ""
    subject: Line = ""
    greeting: Line = ""
    body: Block = ""  # Paragraphs are separated by an empty line.
    closing: Line = ""


Content = ProfileData | Letter  # A CV is an edited copy of the profile.
SCHEMAS: dict[str, type[ProfileData] | type[Letter]] = {"cv": ProfileData, "cover_letter": Letter}


def parse(kind: str, content: dict[str, Any]) -> Content:
    parsed = SCHEMAS[kind].model_validate(content)
    return cv(parsed) if isinstance(parsed, ProfileData) else parsed


def cv(profile: ProfileData) -> ProfileData:
    """A copy without references: they never belong to a CV, also not to one saved earlier."""
    return profile.model_copy(deep=True, update={"references": []})


def letter(profile: ProfileData, job: Job, company: Company | None, body: str = "") -> Letter:
    """The frame is written here, so that the AI never sees or changes the contact details."""
    role = " ".join(job.title.split())[:150]
    employer = " ".join(company.name.split())[:150] if company else ""
    today = date.today()
    start = f"I am applying for the position of {role}{f' at {employer}' if employer else ''}."
    return Letter(
        full_name=profile.full_name,
        email=profile.email,
        phone=profile.phone,
        location=profile.location,
        date=f"{today.day} {today:%B %Y}",
        recipient=employer,
        subject=f"Application for {role}",
        greeting="Dear Hiring Manager,",
        body=body
        or f"{start}\n\n[Say which of your experience fits this job]\n\n"
        "[Say why you want to work there]\n\nThank you for considering my application.",
        closing="Yours faithfully,",
    )
