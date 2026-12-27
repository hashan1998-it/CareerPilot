"""The verified profile and job preferences. Unknown facts stay empty and are never guessed."""

import re
from typing import Annotated, Literal

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    model_validator,
)

MONTHS_HINT = "Use a year such as 2024, or a year and month such as 2024-06"


def _partial_date(value: str) -> str:
    match = re.fullmatch(r"(\d{4})(?:-(\d{2}))?", value)
    if not match or not 1940 <= int(match[1]) <= 2100 or not 1 <= int(match[2] or 1) <= 12:
        raise ValueError(MONTHS_HINT)
    return value


def _email(value: str) -> str:
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", value):
        raise ValueError("Enter an email address such as name@example.com")
    return value


def _web_link(value: str) -> str:
    if not re.fullmatch(r"https?://[^\s/]+\.[^\s]+", value, re.IGNORECASE):
        raise ValueError("Enter a full web address that starts with https://")
    return value


def _unique(values: list[str]) -> list[str]:
    return list({value.casefold(): value for value in reversed(values)}.values())[::-1]


def _text(limit: int, minimum: int = 0) -> StringConstraints:
    return StringConstraints(strip_whitespace=True, min_length=minimum, max_length=limit)


Line = Annotated[str, _text(200)]
RequiredLine = Annotated[str, _text(200, 1)]
Item = Annotated[str, _text(100, 1)]
Block = Annotated[str, _text(10_000)]
Email = Annotated[str, _text(200), AfterValidator(_email)]
PartialDate = Annotated[str, _text(200), AfterValidator(_partial_date)]
Items = Annotated[list[Item], Field(max_length=200), AfterValidator(_unique)]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Period(Strict):
    start: PartialDate | None = None
    end: PartialDate | None = None

    @model_validator(mode="after")
    def _in_order(self) -> "Period":
        # Compare only the part both have: 2024 and 2024-06 do not contradict each other.
        if self.start and self.end:
            size = min(len(self.start), len(self.end))
            if self.end[:size] < self.start[:size]:
                raise ValueError("The end is before the start")
        return self


class Experience(Period):
    title: RequiredLine
    company: Line = ""
    location: Line = ""
    current: bool = False
    description: Block = ""

    @model_validator(mode="after")
    def _current_has_no_end(self) -> "Experience":
        if self.current and self.end:
            raise ValueError("A current role cannot have an end date")
        return self


class Education(Period):
    qualification: RequiredLine
    institution: Line = ""
    details: Block = ""


class ProfileData(Strict):
    full_name: RequiredLine
    email: Email | None = None
    phone: Line = ""
    location: Line = ""
    links: Annotated[
        list[Annotated[str, _text(500), AfterValidator(_web_link)]], Field(max_length=20)
    ] = []
    summary: Block = ""
    skills: Items = []
    experience: Annotated[list[Experience], Field(max_length=50)] = []
    education: Annotated[list[Education], Field(max_length=50)] = []
    certifications: Items = []
    languages: Items = []


class Salary(Strict):
    minimum: Annotated[int, Field(gt=0, le=10_000_000_000)]
    currency: Annotated[str, StringConstraints(pattern=r"^[A-Z]{3}$")] = "LKR"
    period: Literal["month", "year"] = "month"


class WorkEligibility(Strict):
    """Where the user may work without sponsorship. An empty list means not stated."""

    countries: Items = []
    willing_to_relocate: bool | None = None


class PreferencesData(Strict):
    roles: Items = []
    locations: Items = []
    work_modes: list[Literal["onsite", "hybrid", "remote"]] = []
    salary: Salary | None = None
    eligibility: WorkEligibility = WorkEligibility()
