"""The verified profile and job preferences. Unknown facts stay empty and are never guessed."""

import re
from typing import Annotated, Any, Literal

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
Links = Annotated[list[Annotated[str, _text(500), AfterValidator(_web_link)]], Field(max_length=20)]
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
    grade: Line = ""  # Such as "Second Class Upper Division".
    score: Line = ""  # Such as "GPA: 3.5/4.0".
    details: Block = ""


class Project(Strict):
    name: RequiredLine
    technologies: Line = ""
    links: Links = []
    description: Block = ""


class SkillGroup(Strict):
    name: Item
    skills: Items = []


class Achievement(Strict):
    text: Annotated[str, _text(500, 1)]
    date: PartialDate | None = None


class Reference(Strict):
    """Somebody else's details. They stay in the profile: never on a CV, never sent to the AI."""

    name: RequiredLine
    role: Line = ""
    organisation: Line = ""
    email: Email | None = None
    phone: Line = ""


FirstSection = Literal["auto", "experience", "projects", "education", "skills"]
Section = Literal[
    "summary",
    "experience",
    "projects",
    "skills",
    "education",
    "certifications",
    "languages",
    "achievements",
]


class ProfileData(Strict):
    """In the summary, descriptions and achievements, **two stars** mark bold words."""

    full_name: RequiredLine
    headline: Line = ""
    show_photo: bool = True  # If there is one. It is stored next to the profile.
    # What a CV starts with. "auto": work experience, unless a Codex draft finds something stronger.
    first_section: FirstSection = "auto"
    cv_theme: Literal["classic", "navy", "minimal"] = "classic"
    section_order: Annotated[list[Section], Field(max_length=8)] = []
    hidden_sections: Annotated[list[Section], Field(max_length=8)] = []
    academic_awards: bool = False
    email: Email | None = None
    phone: Line = ""
    location: Line = ""
    links: Links = []
    summary: Block = ""
    skills: Items = []  # All of them, including those in a group.
    skill_groups: Annotated[list[SkillGroup], Field(max_length=30)] = []
    experience: Annotated[list[Experience], Field(max_length=50)] = []
    education: Annotated[list[Education], Field(max_length=50)] = []
    projects: Annotated[list[Project], Field(max_length=50)] = []
    certifications: Items = []
    languages: Items = []
    achievements: Annotated[list[Achievement], Field(max_length=50)] = []
    references: Annotated[list[Reference], Field(max_length=10)] = []

    @model_validator(mode="before")
    @classmethod
    def _without_old_choices(cls, data: Any) -> Any:
        """Profiles and CVs saved earlier still have the choice to show references."""
        if isinstance(data, dict):
            return {key: value for key, value in data.items() if key != "show_references"}
        return data

    @model_validator(mode="after")
    def _skills_include_groups(self) -> "ProfileData":
        grouped = [skill for group in self.skill_groups for skill in group.skills]
        self.skills = _unique([*grouped, *self.skills])
        return self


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
