"""Scores one job against the confirmed profile with fixed rules. No AI and no guessing.

Each part of the score is worth a fixed number of points. When the advert or the profile does not
say enough to judge a part, it counts as half and is reported as unknown. Whether the user may
apply at all (eligibility) is separate and never changes the score.
"""

import re
from dataclasses import dataclass, field
from datetime import date
from functools import lru_cache
from typing import Any, Literal

from pydantic import BaseModel

from careerpilot.matching import places
from careerpilot.matching.skills import counts_in, finder, implied, own_skills
from careerpilot.matching.titles import closeness, kind_of_work, usual_years
from careerpilot.profile.schema import PreferencesData, ProfileData

RULES_VERSION = 1  # Raise this when a rule changes, so that saved scores are worked out again.
WEIGHTS = {
    "skills": 35,
    "experience": 25,
    "preferences": 15,
    "education": 10,
    "direction": 10,
    "industry": 5,
}  # From docs/JOB_SOURCES.md; provisional.
Status = Literal["pass", "fail", "unknown"]


class Part(BaseModel):
    key: str
    weight: int
    points: float
    known: bool
    reasons: list[str]


class MatchedSkill(BaseModel):
    name: str
    via: str | None = None  # Where it comes from when it is not in the skill list itself.


class MissingSkill(BaseModel):
    name: str
    optional: bool


class Check(BaseModel):
    status: Status
    reason: str
    quote: str | None = None


class Explanation(BaseModel):
    parts: list[Part]
    matched_skills: list[MatchedSkill]
    missing_skills: list[MissingSkill]
    checks: list[Check]


@dataclass(frozen=True)
class JobFacts:
    title: str
    description: str = ""
    country: str | None = None
    city: str | None = None
    location_text: str | None = None
    allowed_countries: tuple[str, ...] = ()
    work_mode: str = "unknown"
    salary: dict[str, Any] | None = None


@dataclass
class Result:
    score: int
    eligibility: Status
    explanation: Explanation


@dataclass
class _Value:
    """A part's value from 0 to 1, or None when it cannot be judged."""

    value: float | None
    reasons: list[str] = field(default_factory=list)


class Matcher:
    """Prepares the profile once, then scores any number of jobs."""

    def __init__(self, profile: ProfileData, preferences: PreferencesData, today: date) -> None:
        self.profile = profile
        self.preferences = preferences
        self.today = today
        listed, custom = own_skills(profile.skills)
        self.finder = finder(custom)
        self.skills: dict[str, str | None] = dict.fromkeys(listed)
        history = "\n".join(
            [profile.summary, *profile.certifications]
            + [f"{job.title}\n{job.description}" for job in profile.experience]
            + [f"{study.qualification}\n{study.details}" for study in profile.education]
        )
        for name in self.finder.find(history):
            self.skills.setdefault(name, "your experience")
        for name, source in implied(list(self.skills)).items():
            self.skills.setdefault(name, source)
        self.countries = {places.country(name) for name in preferences.eligibility.countries}
        self.industries = _industries(
            "\n".join(f"{job.company}\n{job.description}" for job in profile.experience)
            + profile.summary
        )

    def score(self, job: JobFacts) -> Result:
        matched, missing, skills = self._skills(job)
        values = {
            "skills": skills,
            "experience": self._experience(job),
            "preferences": self._preferences(job),
            "education": self._education(job),
            "direction": self._direction(job),
            "industry": self._industry(job),
        }
        parts = [
            Part(
                key=key,
                weight=weight,
                points=round(weight * (0.5 if (v := values[key].value) is None else v), 1),
                known=values[key].value is not None,
                reasons=values[key].reasons,
            )
            for key, weight in WEIGHTS.items()
        ]
        checks = self._checks(job)
        states = {check.status for check in checks}
        eligibility: Status = (
            "fail" if "fail" in states else "unknown" if "unknown" in states else "pass"
        )
        return Result(
            score=round(sum(part.points for part in parts)),
            eligibility=eligibility,
            explanation=Explanation(
                parts=parts, matched_skills=matched, missing_skills=missing, checks=checks
            ),
        )

    # Skills

    def _skills(self, job: JobFacts) -> tuple[list[MatchedSkill], list[MissingSkill], _Value]:
        wanted: dict[str, float] = {}  # Skill -> 1 when required, 0.5 when only an advantage.
        work = kind_of_work(job.title)
        lines = [(job.title, False), *_lines(job.description)]
        names = self.finder.find_lines(text for text, _ in lines)
        for (_, optional), found in zip(lines, names, strict=True):
            for name in found:
                if not counts_in(name, work and work[1]):
                    continue
                wanted[name] = max(wanted.get(name, 0), 0.5 if optional else 1)
        matched = [
            MatchedSkill(name=name, via=self.skills[name]) for name in wanted if name in self.skills
        ]
        missing = [
            MissingSkill(name=name, optional=weight < 1)
            for name, weight in wanted.items()
            if name not in self.skills
        ]
        missing.sort(key=lambda skill: skill.optional)
        if not self.skills:
            return matched, missing, _Value(None, ["Your profile lists no skills yet."])
        if not wanted:
            return matched, missing, _Value(None, ["The advert names no skills that we recognise."])
        total = sum(wanted.values())
        have = sum(weight for name, weight in wanted.items() if name in self.skills)
        # One imaginary half-matched skill keeps an advert with a single skill from deciding all.
        # Adverts list more than they need, so most of the skills is as good as all of them.
        value = min(1.0, (have + (0.5 if have else 0.2)) / (total + 1) / 0.75)
        reason = f"You have {len(matched)} of the {len(wanted)} skills found in the advert."
        return matched, missing, _Value(value, [reason])

    # Experience

    def _experience(self, job: JobFacts) -> _Value:
        work = kind_of_work(job.title)
        asked, usual = required_years(job.description), usual_years(job.title)
        if asked is not None:
            need = float(asked)
            first = f"The advert asks for {_count(asked)} of experience."
        elif usual is not None:
            need = float(usual[0])
            first = f"The advert gives no number of years, but this is {usual[1]} role."
        else:
            return _Value(None, ["The advert does not say how much experience is needed."])
        if work is None:
            return _Value(None, [first, "We could not tell which of your experience is relevant."])
        have, elsewhere, reasons = self._years(work)
        reasons.insert(0, first)
        if usual and usual[0] == 0 and (asked or 0) <= 1 and have >= 4:
            return _Value(0.5, [*reasons, "You may be more experienced than this role expects."])
        if not need:
            # Open to beginners, but experience in another field is not an advantage.
            return _Value(0.5 if elsewhere and not have else 1.0, reasons)
        return _Value(min(1.0, have / need), reasons)

    def _years(self, work: tuple[str, str]) -> tuple[float, int, list[str]]:
        """Years of relevant work, and the number of jobs in other fields.

        Overlapping jobs count once. Another kind of work in the same field counts half.
        """
        full: list[tuple[int, int]] = []
        half: list[tuple[int, int]] = []
        undated = elsewhere = 0
        for job in self.profile.experience:
            mine = kind_of_work(job.title)
            if mine and mine[1] != work[1]:
                elsewhere += 1
                continue
            start = _month(job.start)
            end = self.today.year * 12 + self.today.month if job.current else _month(job.end)
            if start is None or end is None:
                undated += 1
                continue
            if end == start and len(job.start or "") == 4:
                end += 6  # "2022 to 2022": some months in that year.
            (full if mine is None or mine[0] == work[0] else half).append((start, end))
        exact = _months(full)
        related = _months(full + half) - exact
        years = round((exact + related / 2) / 12, 1)
        reasons = [f"Your profile shows about {years:g} years of relevant experience."]
        if related:
            reasons.append("Related work counts half.")
        if elsewhere:
            reasons.append("Jobs in other fields were not counted.")
        if undated:
            reasons.append("Jobs without a start and end date could not be counted.")
        return years, elsewhere, reasons

    # Preferences

    def _preferences(self, job: JobFacts) -> _Value:
        role = self._role(job)
        # The kind of job matters more than where it is, so it counts twice.
        results = [role, role, self._place(job), self._mode(job), self._salary(job)]
        reasons = [reason for result in results[1:] for reason in result.reasons]
        values = [result.value for result in results if result.value is not None]
        if not values:
            return _Value(None, reasons or ["Your job preferences are empty."])
        return _Value(sum(values) / len(values), reasons)

    def _role(self, job: JobFacts) -> _Value:
        roles = self.preferences.roles
        if not roles:
            return _Value(None, ["Add the job titles you want to your preferences."])
        return _nearest(job.title, roles, "you want")

    def _place(self, job: JobFacts) -> _Value:
        wanted = self.preferences.locations
        if not wanted:
            return _Value(None)
        if job.work_mode == "remote" and "remote" in self.preferences.work_modes:
            return _Value(1.0, ["Remote work suits any location you prefer."])
        names = {places.country(name) for name in wanted}
        if job.country and places.country(job.country) in names:
            return _Value(1.0, [f"{job.country} is one of your preferred locations."])
        if not job.city:
            return _Value(None, ["The advert does not name a city."])
        if any(places.same_area(name, job.city) for name in wanted):
            return _Value(1.0, [f"{job.city} is in one of your preferred locations."])
        if self.preferences.eligibility.willing_to_relocate:
            return _Value(0.6, [f"{job.city} is not a preferred location, but you would relocate."])
        return _Value(0.0, [f"{job.city} is not one of your preferred locations."])

    def _mode(self, job: JobFacts) -> _Value:
        wanted = self.preferences.work_modes
        if not wanted:
            return _Value(None)
        if job.work_mode == "unknown":
            return _Value(None, ["The advert does not state the way of working."])
        name = {"onsite": "On-site", "hybrid": "Hybrid", "remote": "Remote"}[job.work_mode]
        if job.work_mode in wanted:
            return _Value(1.0, [f"{name} work is one of your preferences."])
        return _Value(0.0, [f"{name} work is not one of your preferences."])

    def _salary(self, job: JobFacts) -> _Value:
        wanted = self.preferences.salary
        if not wanted:
            return _Value(None)
        offer = job.salary or {}
        top = offer.get("max") or offer.get("min")
        if not top:
            return _Value(None, ["The advert does not state a salary."])
        if (offer.get("currency"), offer.get("period")) != (wanted.currency, wanted.period):
            return _Value(None, ["The salary is stated in a way that cannot be compared."])
        if top >= wanted.minimum:
            return _Value(1.0, ["The salary reaches your minimum."])
        return _Value(0.0, ["The salary is below your minimum."])

    # Education

    def _education(self, job: JobFacts) -> _Value:
        need = required_level(job.description)
        if need is None:
            return _Value(None, ["The advert states no qualification that we recognise."])
        level, flexible = need
        asked = f"The advert asks for {LEVEL_NAMES[level]}{' or similar' if flexible else ''}."
        if not self.profile.education:
            return _Value(None, [asked, "Your profile lists no education yet."])
        finished = studying = 0
        for study in self.profile.education:
            found = _levels(study.qualification)
            end = _month(study.end)
            now = self.today.year * 12 + self.today.month
            # Without an end date we cannot tell, so do not call it finished.
            if end is not None and end <= now:
                finished = max(finished, max(found, default=0))
            else:
                studying = max(studying, max(found, default=0))
        if not finished and not studying:
            return _Value(None, [asked, "We could not tell the level of your qualifications."])
        if finished >= level:
            return _Value(1.0, [asked, f"You have {LEVEL_NAMES[finished]}."])
        if studying >= level:
            text = f"Your profile shows {LEVEL_NAMES[studying]} without a past end date."
            return _Value(0.8, [asked, text])
        best = f"Your highest is {LEVEL_NAMES[max(finished, studying)]}."
        close = max(finished, studying) == level - 1
        return _Value(0.7 if flexible else 0.5 if close else 0.2, [asked, best])

    # Direction and industry

    def _direction(self, job: JobFacts) -> _Value:
        past = [entry.title for entry in self.profile.experience]
        if not past:
            return _Value(None, ["Your profile lists no earlier jobs."])
        return _nearest(job.title, past, "you have had")

    def _industry(self, job: JobFacts) -> _Value:
        theirs = _industries(job.description)
        shared = [name for name in theirs if name in self.industries]
        if shared:
            return _Value(1.0, [f"Your experience mentions {shared[0]}, like the advert."])
        if not theirs or not self.industries:
            return _Value(None, ["The industry could not be compared."])
        return _Value(0.2, [f"The advert is about {theirs[0]}, which your profile does not show."])

    # Eligibility

    def _checks(self, job: JobFacts) -> list[Check]:
        return [self._country(job), *_conditions(f"{job.title}\n{job.description}")]

    def _country(self, job: JobFacts) -> Check:
        if not self.countries:
            return Check(
                status="unknown",
                reason="Add the countries where you can work to your job preferences.",
            )
        if job.allowed_countries:
            allowed = {places.country(name) for name in job.allowed_countries}
            if allowed & self.countries:
                return Check(
                    status="pass", reason="The source accepts applicants from your country."
                )
            names = ", ".join(job.allowed_countries[:3])
            more = len(job.allowed_countries) - 3
            return Check(
                status="fail",
                reason="The source accepts applicants only from "
                f"{names}{f' and {more} more countries' if more > 0 else ''}.",
            )
        if job.country:
            if places.country(job.country) in self.countries:
                return Check(status="pass", reason=f"You can work in {job.country}.")
            return Check(
                status="fail",
                reason=f"The job is in {job.country}, which is not a country where you can work.",
            )
        if not job.location_text:
            return Check(status="unknown", reason="The advert does not say who can apply.")
        allows = places.region_allows(job.location_text, self.countries)
        if allows is None:
            return Check(
                status="unknown",
                reason=f"The source gives the location as “{job.location_text}”.",
            )
        if allows:
            return Check(
                status="pass", reason=f"The source says “{job.location_text}”, which includes you."
            )
        return Check(
            status="fail",
            reason=f"The source says “{job.location_text}”, which does not include your country.",
        )


def _nearest(title: str, options: list[str], relation: str) -> _Value:
    compared = [(near, name) for name in options if (near := closeness(name, title)) is not None]
    if not compared:
        return _Value(None, [f"The job title could not be compared with those {relation}."])
    value, name = max(compared, key=lambda pair: pair[0])
    if not value:
        return _Value(0.0, [f"The job title is unlike those {relation}."])
    words = "close to" if value > 0.5 else "partly related to"
    return _Value(value, [f"The job title is {words} “{name}”, a title {relation}."])


def _months(periods: list[tuple[int, int]]) -> int:
    months = reached = 0
    for start, end in sorted(periods):
        months += max(0, end - max(start, reached))
        reached = max(reached, end)
    return months


# Reading the advert

OPTIONAL = re.compile(
    r"\b(nice to have|good to have|preferred|preferably|desirable|desired|advantage\w*|bonus|"
    r"a plus|optional|ideally|added qualification)\b",
    re.I,
)


@lru_cache(maxsize=4)  # One advert is read several times in a row.
def _lines(text: str) -> tuple[tuple[str, bool], ...]:
    """Each line, and whether it only describes an advantage."""
    result = []
    section = False
    for line in text.splitlines():
        if not line.strip():
            continue
        is_heading = not line.startswith("•") and len(line) < 60 and not line.endswith(".")
        optional = bool(OPTIONAL.search(line))
        if is_heading:
            section = optional
        result.append((line, section or optional))
    return tuple(result)


_NUMBERS = {
    word: number
    for number, word in enumerate(
        ["one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten"], 1
    )
}
_YEARS = re.compile(
    rf"\b(?P<low>\d{{1,2}}|{'|'.join(_NUMBERS)})\s*(?:\(\d+\)\s*)?\+?\s*"
    r"(?:(?:-|–|to)\s*\d{1,2}\s*)?\+?\s*(?:years?|yrs?)\b",  # noqa: RUF001
    re.I,
)
_NOT_ASKED = re.compile(
    r"\bage[ds]?\b|\bold\b|years? of age|\bago\b|contract|\blast \w+ years|\bfounded\b|established|"
    r"\bour (?:\w+ ){0,3}\d|\bwe (?:have|bring)\b|"
    r"(?:over|with|than) \d+\+? years.*\b(?:organi[sz]ation|company|firm|agency|group|we)\b",
    re.I,
)


def required_years(text: str) -> int | None:
    """The most years of experience that the advert requires."""
    found = []
    for line, optional in _lines(text):
        if optional or not re.search(r"experience|background|exposure|track record", line, re.I):
            continue
        for sentence in re.split(r"(?<=[.!?])\s+", line):
            if _NOT_ASKED.search(sentence):
                continue
            for match in _YEARS.finditer(sentence):
                low = match["low"].casefold()
                years = _NUMBERS.get(low) or int(low)
                if 0 < years <= 20:
                    found.append(years)
    return max(found, default=None)


LEVEL_NAMES = {
    1: "O/Ls",
    2: "A/Ls",
    3: "a diploma or certificate",
    4: "a higher diploma",
    5: "a bachelor's degree",
    6: "a master's degree",
    7: "a doctorate",
}
_LEVEL_RULES = [
    (7, r"\bph\.?\s?d\b|doctorate"),
    (6, r"\bm\.?\s?sc\b|\bmba\b|\bmaster['’]?s\b|\bmaster of\b|postgraduate"),  # noqa: RUF001
    (5, r"\bb\.?\s?sc\b|\bb\.?\s?eng\b|\bb\.?\s?tech\b|\bbba\b|\bbachelor|\bdegree\b(?! of)"),
    (4, r"\bhnd\b|higher (?:national )?diploma"),
    (3, r"(?<!higher )(?<!national )\bdiploma\b|\bnvq\b|\bcertificate (?:in|i?v)\b"),
    (2, r"\ba/ls?\b|g\.?c\.?e\.?.{0,15}advanced level|advanced level (?:exam|qualif|pass)"),
    (1, r"\bo/ls?\b|ordinary level"),
]  # fmt: skip


_COMPILED_LEVELS = [(level, re.compile(rule, re.I)) for level, rule in _LEVEL_RULES]
_MAYBE_LEVEL = re.compile(
    r"ph\.?\s?d|doctor|m\.?\s?sc|mba|master|graduate|b\.?\s?(?:sc|eng|tech)|bba|bachelor|degree|"
    r"hnd|diploma|nvq|certificate|/l|level",
    re.I,
)


@lru_cache(maxsize=1024)
def _levels(text: str) -> tuple[int, ...]:
    if not _MAYBE_LEVEL.search(text):
        return ()  # Most lines name no qualification, and this is quicker than every rule.
    return tuple(level for level, rule in _COMPILED_LEVELS if rule.search(text))


def required_level(text: str) -> tuple[int, bool] | None:
    """(lowest accepted level, whether something similar is accepted)."""
    found: list[int] = []
    flexible = False
    for line, optional in _lines(text):
        levels = () if optional else _levels(line)
        if levels:
            found.append(min(levels))
            flexible |= bool(re.search(r"equivalent|similar|or relevant|pursuing", line, re.I))
    # Different lines usually describe different needs, so the highest one decides.
    return (max(found), flexible) if found else None


_FAIRNESS = re.compile(r"regardless|equal|discriminat|all genders|male\s*(?:/|or|and)\s*female|"
                       r"female\s*(?:/|or|and)\s*male", re.I)  # fmt: skip
_CONDITIONS = [
    ("an age limit", r"\bage[ds]?\b.{0,25}(?:below|under|between|limit|less than|not exceed|\d\d)|"
     r"(?:below|under)\s+(?:the age of\s+)?\d\d\s+years|\d\d years of age"),
    ("the applicant's gender", r"\b(?:female|male|ladies|gents|gentlemen)s?\b"),
    ("a driving licence or vehicle", r"driv(?:ing|er['’]?s?) licen[cs]e|own (?:vehicle|motor ?(?:bike|cycle)|transport)"),  # noqa: RUF001
    ("permission to work or a visa", r"\bcitizens? (?:only|of)\b|\bcitizenship\b|work permit|authori[sz]ed to work|"
     r"right to work|\bvisa\b"),
    ("a police or security check", r"security clearance|police (?:check|report|clearance)|criminal (?:history|record)"),
    ("where you live", r"must (?:be (?:based|located)|reside|live) |residing (?:in|within|around|near)"),
]  # fmt: skip
_COMPILED_CONDITIONS = [(name, re.compile(rule, re.I)) for name, rule in _CONDITIONS]


def _conditions(text: str) -> list[Check]:
    """Conditions the profile says nothing about. They are quoted, never judged."""
    checks = []
    for name, rule in _COMPILED_CONDITIONS:
        if not rule.search(text):
            continue
        for line in text.splitlines():
            match = rule.search(line)
            if match and not _FAIRNESS.search(line):
                start = max(0, match.start() - 80)
                quote = line[start : match.end() + 80].strip(" •")
                reason = f"The advert mentions {name}. Check this yourself."
                checks.append(Check(status="unknown", reason=reason, quote=quote))
                break
    return checks


_INDUSTRIES = {
    "banking and finance": r"\bbank(?:s|ing)?\b|fintech|financial services|insurance",
    "healthcare": r"health ?care|hospital|medical|pharma\w*",
    "travel and hospitality": r"\bhotels?\b|hospitality|tourism|travel|airline|restaurant",
    "retail and e-commerce": r"\bretail|e-?commerce|supermarket",
    "education": r"\bschools?\b|universit(?:y|ies)|e-?learning|\bcampus",
    "telecoms": r"telecom\w*",
    "manufacturing": r"manufacturing|\bfactory|apparel|garment",
    "logistics": r"logistics|shipping|freight",
    "construction": r"construction|real estate",
    "energy": r"\butilities\b|renewable|oil and gas",
    "games and media": r"\bgaming\b|\bgames\b|broadcast|publishing",
    "managed IT services": r"managed service|\bMSP\b",
}
_COMPILED_INDUSTRIES = {name: re.compile(rule, re.I) for name, rule in _INDUSTRIES.items()}


def _industries(text: str) -> list[str]:
    """Industries that are named, the most mentioned first."""
    # A required degree is not a sign of the education industry.
    text = "\n".join(line for line in text.splitlines() if not _levels(line))
    counts = {name: len(rule.findall(text)) for name, rule in _COMPILED_INDUSTRIES.items()}
    return sorted((name for name, n in counts.items() if n), key=lambda name: -counts[name])


def _month(value: str | None) -> int | None:
    """Months since year 0. A year alone counts as its middle."""
    if not value:
        return None
    return int(value[:4]) * 12 + (int(value[5:7]) if len(value) > 4 else 7)


def _count(years: int) -> str:
    return "1 year" if years == 1 else f"{years} years"
