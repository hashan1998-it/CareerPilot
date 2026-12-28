"""Finds statements that the saved profile does not support. Fixed rules, no AI.

They catch numbers, skills, employers, dates, qualifications and strong claims that are not in the
profile. They cannot judge the meaning of a sentence, so the user still has to read it.
"""

import re
from collections.abc import Iterable
from typing import Any

from careerpilot.documents.content import Content, Letter
from careerpilot.matching.skills import finder, implied, own_skills
from careerpilot.profile.markup import plain
from careerpilot.profile.schema import Education, ProfileData

PLACEHOLDER = re.compile(r"\[[^\[\]\n]{1,200}\]")
_MONTH = re.compile(r"\b(\d{4})-\d\d\b")  # The 10 of 2016-10 does not support "10 years".
_NUMBER_WORDS = dict(
    zip(
        "two three four five six seven eight nine ten eleven twelve twenty thirty forty fifty "
        "hundred thousand million billion".split(),
        "2 3 4 5 6 7 8 9 10 11 12 20 30 40 50 hundred thousand million billion".split(),
        strict=True,
    )
)
_CLAIMS = {
    "leading a team": r"led|leads?|leading|leadership|head(?:ed|ing)",
    "managing people or work": r"manag(?:e|ed|es|ing|er)|supervis\w+",
    "an improvement": r"improv\w+|increas\w+|reduc(?:ed|es|ing|tion)\w*|enhanc\w+|streamlin\w+"
    r"|optimi[sz]\w+|boost\w*|accelerat\w+",
    "designing an architecture": r"architect(?:ed|ing|s)?",
    "a deployment": r"deploy\w*",
    "a release": r"releas(?:e|es|ed|ing)|launch\w*|shipped|went live|(?:in|to|into) production",
    "owning the work": r"own(?:ed|s|ing|ership)",
    "being an expert": r"experts?|expertise|speciali[sz]\w+|mastery|proficien\w+",
    "a senior role": r"senior|principal|director",
    "a certificate": r"certifi\w+|accredited|chartered|licen[cs]ed",
    "an award": r"award\w*|prizes?",
    "a degree": r"degrees?|graduated?|bachelor\S*|masters?|master's|ph\.?d|doctorate",
}
_CLAIM_PATTERNS = {name: re.compile(rf"\b(?:{p})\b", re.I) for name, p in _CLAIMS.items()}


def numbers(text: str) -> set[str]:
    found = set()
    for word in re.findall(r"\d+(?:[.,]\d+)*|[^\W\d_]+", text.casefold()):
        if word[0].isdigit():
            found.add(re.sub(r",(?=\d{3})", "", word))
        elif word in _NUMBER_WORDS:
            found.add(_NUMBER_WORDS[word])
    return found


def strings(node: Any) -> list[str]:
    if isinstance(node, dict):
        return [text for value in node.values() for text in strings(value)]
    if isinstance(node, list):
        return [text for value in node for text in strings(value)]
    return [node] if isinstance(node, str) else []


class Evidence:
    """What a piece of text may say, given its source."""

    def __init__(
        self, source: str, skills: Iterable[str] = (), names_to_spot: Iterable[str] = ()
    ) -> None:
        """`skills` are supported. `names_to_spot` are only recognised, in addition to the usual."""
        skills = list(skills)
        self._source = source
        self._numbers = numbers("\n".join([source, *skills]))
        names, custom = own_skills(skills)
        self._finder = finder(tuple({*custom, *own_skills(names_to_spot)[1]}))
        known = {*names, *self._finder.find(source)}
        self._skills = known | set(implied(known))

    def lost(self, text: str) -> bool:
        """Whether a number or a skill of the source is missing from the text."""
        return bool(
            self._numbers - numbers(text)
            or set(self._finder.find(self._source)) - set(self._finder.find(text))
        )

    def missing_skills(self, text: str) -> list[str]:
        return [name for name in self._finder.find(text) if name not in self._skills]

    def names(self, text: str) -> bool:
        """Whether the text names skills, and all of them are supported."""
        return bool(self._finder.find(text)) and not self.missing_skills(text)

    def missing_numbers(self, text: str) -> list[str]:
        return sorted(numbers(text) - self._numbers)

    def missing_claims(self, text: str) -> list[str]:
        return [
            name
            for name, pattern in _CLAIM_PATTERNS.items()
            if pattern.search(text) and not pattern.search(self._source)
        ]

    def supports(self, text: str) -> bool:
        return not (
            PLACEHOLDER.search(text)
            or self.missing_numbers(text)
            or self.missing_skills(text)
            or self.missing_claims(text)
        )


def facts_text(profile: ProfileData) -> str:
    """Everything the profile says about the user's work, for comparing."""
    private = {"links", "email", "phone", "full_name", "references"}
    text = plain("\n".join(strings(profile.model_dump(mode="json", exclude=private))))
    return _MONTH.sub(r"\1", text)


def _same(value: str) -> str:
    return " ".join(value.casefold().split())


def review(content: Content, profile: ProfileData | None, context: Iterable[str] = ()) -> list[str]:
    """What the user should check before sending. `context` is the job title and the employer."""
    notes = []
    written = content.model_dump(mode="json")
    whole = "\n".join(strings(written))
    if gaps := list(dict.fromkeys(PLACEHOLDER.findall(whole))):
        notes.append(f"Fill in or remove the text in brackets: {', '.join(gaps)}.")
    if profile is None:
        return [*notes, "Your profile is not saved, so the facts could not be checked."]

    known = profile.model_dump(mode="json")
    for key, label in (("full_name", "name"), ("email", "email address"), ("phone", "phone")):
        if written[key] and _same(written[key]) != _same(known[key] or ""):
            notes.append(f"The {label} is different from the one in your profile.")

    source = "\n".join([facts_text(profile), *context])
    evidence = Evidence(source, profile.skills)
    if isinstance(content, Letter):
        # The date and "Dear Hiring Manager" are not claims about the user.
        text = f"{content.subject}\n{content.body}"
    else:
        _review_entries(content, profile, notes)
        text = "\n".join(
            [
                content.headline,
                content.summary,
                *content.skills,
                *(f"{job.title}\n{job.description}" for job in content.experience),
                *(study.details for study in content.education),
                *(strings([p.model_dump(exclude={"links"}) for p in content.projects])),
                *(item.text for item in content.achievements),
            ]
        )
        extra = [
            skill
            for skill in content.skills
            if _same(skill) not in {_same(own) for own in profile.skills}
            and not evidence.missing_skills(skill)
            and _same(skill) not in _same(source)
        ]
        if extra:
            notes.append(f"Skills that are not in your profile: {', '.join(extra)}.")
    text = PLACEHOLDER.sub(" ", plain(text))
    if skills := evidence.missing_skills(text):
        notes.append(f"Mentioned, but not in your profile: {', '.join(skills)}.")
    if found := evidence.missing_numbers(text):
        notes.append(f"Numbers that are not in your profile: {', '.join(found)}.")
    if claims := evidence.missing_claims(text):
        notes.append(f"Your profile does not mention {', or '.join(claims)}.")
    return notes


def _study(study: Education) -> tuple[str, str, str, str]:
    return study.qualification, study.institution, study.grade, study.score


def _review_entries(content: ProfileData, profile: ProfileData, notes: list[str]) -> None:
    jobs = {
        (_same(j.title), _same(j.company), j.start, j.end, j.current) for j in profile.experience
    }
    for job in content.experience:
        if (_same(job.title), _same(job.company), job.start, job.end, job.current) not in jobs:
            notes.append(
                f"The title, company or dates of “{job.title}” are different from your profile."
            )
    studies = {(*map(_same, _study(s)), s.start, s.end) for s in profile.education}
    for study in content.education:
        key = (*map(_same, _study(study)), study.start, study.end)
        if key not in studies:
            notes.append(f"“{study.qualification}” is different from your profile, or not in it.")
    for label, written, known in (
        ("Certifications", content.certifications, profile.certifications),
        ("Languages", content.languages, profile.languages),
        (
            "Achievements",
            [plain(item.text) for item in content.achievements],
            [plain(item.text) for item in profile.achievements],
        ),
        (
            "References",
            [person.name for person in content.references],
            [person.name for person in profile.references],
        ),
    ):
        own = {_same(name) for name in known}
        if new := [name for name in written if _same(name) not in own]:
            notes.append(f"{label} that are not in your profile: {', '.join(new)}.")
