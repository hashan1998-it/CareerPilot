"""Finds likely profile details in CV text.

This only proposes a draft for the user to check. It copies text from the CV and never adds
facts. Text it cannot place is returned as `unplaced` so that nothing disappears silently.
"""

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel, TypeAdapter, ValidationError

from careerpilot.matching.places import is_country
from careerpilot.profile.extract import BoldLine
from careerpilot.profile.markup import with_bold
from careerpilot.profile.schema import (
    Achievement,
    Education,
    Experience,
    ProfileData,
    Project,
    Reference,
)

HEADINGS = {
    "summary": "summary|profile|professional summary|career summary|personal profile|"
    "professional profile|about|about me|objective|career objective|personal statement",
    "experience": "experience|work experience|professional experience|employment|"
    "employment history|work history|career history|internship|internships|"
    "internship experience|relevant experience|working experience",
    "education": "education|academic background|academic qualifications|educational background|"
    "educational qualifications|education and training|qualifications|education & training",
    "skills": "skills|technical skills|key skills|core skills|core competencies|"
    "professional skills|skills & tools|technologies|skills and tools|tech stack",
    "soft_skills": "soft skills|interpersonal skills|personal skills",
    "certifications": "certifications|certificates|licenses & certifications|"
    "professional qualifications|courses|certifications and courses|licences & certifications",
    "languages": "languages|language skills|languages known",
    "projects": "projects|personal projects|academic projects|key projects|selected projects",
    "achievements": "achievements|awards|honors|honours|awards and achievements|"
    "awards & achievements|achievements and awards|honors and awards|honours and awards",
    "references": "references|referees|non-related referees",
    "other": "publications|interests|hobbies|"
    "volunteering|volunteer experience|extracurricular activities|extra-curricular activities|"
    "activities|personal details|personal information|declaration|memberships|contact|"
    "contact details|contact information|training|leadership",
}
SECTION_OF = {name: section for section, names in HEADINGS.items() for name in names.split("|")}

EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
PHONE = re.compile(r"(?<![\w/.-])\+?\(?\d[\d\s().-]{7,17}\d(?![\w/])")
LINK = re.compile(
    r"(?:https?://|www\.|(?<![\w@./])(?:linkedin|github|gitlab|behance)\.com/)[^\s|,;<>()]+", re.I
)
BULLET = re.compile("^\\s*[•●▪■◦‣⁃∙·o*\\-–—\uf0b7\uf0a7]\\s+")  # noqa: RUF001

MONTHS = {
    name: number
    for number, names in enumerate(
        [
            "jan january",
            "feb february",
            "mar march",
            "apr april",
            "may",
            "jun june",
            "jul july",
            "aug august",
            "sep sept september",
            "oct october",
            "nov november",
            "dec december",
        ],
        1,
    )
    for name in names.split()
}
_MONTH = "|".join(sorted(MONTHS, key=len, reverse=True))
_DATE = (
    rf"(?:(?:{_MONTH})\.?,?\s*(?:19|20)\d\d|"
    r"(?:0?[1-9]|1[0-2])\s?[/.]\s?(?:19|20)\d\d|(?:19|20)\d\d)"
)
_NOW = r"(?:present|current|now|today|to date|till date|ongoing)"
RANGE = re.compile(
    rf"\(?\b(?P<start>{_DATE})\s*(?:-|–|—|to|until)\s*(?:(?P<end>{_DATE})|(?P<now>{_NOW}))\b\)?",  # noqa: RUF001
    re.I,
)
SINGLE = re.compile(rf"\(?\b(?P<start>{_DATE})\b\)?", re.I)

ROLE = re.compile(
    r"\b(engineer|developer|manager|analyst|intern|trainee|designer|architect|consultant|"
    r"executive|assistant|officer|lead|administrator|specialist|coordinator|director|associate|"
    r"accountant|teacher|lecturer|tester|scientist|programmer|technician|supervisor|head|"
    r"representative|freelancer?|instructor|advisor|clerk|nurse|editor|writer)\b",
    re.I,
)
COMPANY = re.compile(
    r"\b(pvt|ltd|limited|plc|inc|llc|llp|gmbh|corp|corporation|company|group|holdings|"
    r"technologies|solutions|labs|university|bank|institute|college|school|academy|ministry)\b",
    re.I,
)
QUALIFICATION = re.compile(
    r"\b(b\.?\s?sc|b\.?\s?eng|b\.?\s?a|b\.?\s?tech|bba|bit|bachelors?|m\.?\s?sc|mba|m\.?\s?eng|"
    r"masters?|ph\.?\s?d|doctorate|diploma|hnd|degree|certificate|a/l|o/l|"
    r"advanced level|ordinary level|foundation)\b",
    re.I,
)
SCHOOL = re.compile(
    r"\b(university|institute|college|school|academy|campus|faculty|vidyalaya|sliit|nibm|iit|"
    r"polytechnic)\b",
    re.I,
)


@dataclass
class Line:
    text: str
    bullet: bool = False
    after_gap: bool = False


class Draft(BaseModel):
    """Same shape as ProfileData, except that the name may still be missing."""

    profile: dict[str, Any]
    unplaced: str
    warnings: list[str]
    photo: str | None = None  # A PNG file as base64. Like the rest, it is not saved.


def parse_cv(text: str, bold: Sequence[BoldLine] = ()) -> Draft:
    sections, other = _split(_clean(text))
    top = sections.pop("top", [])
    warnings: list[str] = []

    everything = text
    email = EMAIL.search(everything)
    contact = "\n".join(line.text for line in top) or everything
    # A phone number further down usually belongs to a referee.
    phone = PHONE.search(_without_links(contact))
    links = []
    # Links of a project stay with the project.
    projects_text = "\n".join(line.text for line in sections.get("projects", []))
    project_links = {match[0] for match in LINK.finditer(projects_text)}
    for match in LINK.finditer(everything):
        if match[0] in project_links and match[0] not in contact:
            continue
        link = match[0].rstrip(".")
        links.append(link if link.lower().startswith("http") else f"https://{link}")

    name, headline, location, leftover = _name_and_rest(top)
    summary = _join(sections.get("summary", []))
    if not summary:
        # Many CVs start with a paragraph that has no heading.
        first = next((i for i, line in enumerate(leftover) if len(line) >= 80), None)
        if first is not None:
            summary, leftover = " ".join(leftover[first:]), leftover[:first]
    bold_lines = {line.text for line in bold if line.words == [line.text]}
    skills, groups = _skills(sections.get("skills", []), bold_lines)
    if soft := _items(sections.get("soft_skills", []), split_groups=True):
        groups.append({"name": "Soft skills", "skills": soft})
        skills = [*skills, *soft]
    scores, study_lines = _scores(sections.get("education", []))
    projects, lost_projects = _projects(sections.get("projects", []))
    achievements, lost_achievements = _achievements(sections.get("achievements", []))
    references, lost_references = _references(sections.get("references", []))
    experience, lost_experience = _entries(sections.get("experience", []), _experience, ROLE)
    education, lost_education = _entries(study_lines, _education, QUALIFICATION)
    if len(scores) == len(education) or (education and len(scores) == 1):
        for entry, score in zip(education, scores, strict=False):
            entry.score = score
    else:
        lost_education += scores
    marks = [
        BoldLine(_plain_line(line.text), line.words, _plain_line(line.before))
        for line in bold
        if line.words != [line.text]
    ]
    for job in experience:
        job.description = _marked(job.description, marks)
    for project in projects:
        project.description = _marked(project.description, marks)
    for achievement in achievements:
        achievement.text = _marked(achievement.text, marks)

    profile = {
        "full_name": name,
        "email": email[0] if email else None,
        "phone": phone[0].strip() if phone else "",
        "headline": headline,
        "location": location,
        "links": list(dict.fromkeys(links)),
        "summary": _marked(summary, marks),
        "skills": skills,
        "skill_groups": groups,
        "experience": [entry.model_dump() for entry in experience],
        "education": [entry.model_dump() for entry in education],
        "projects": [project.model_dump() for project in projects],
        "achievements": [achievement.model_dump() for achievement in achievements],
        "references": [reference.model_dump() for reference in references],
        "certifications": _items(sections.get("certifications", [])),
        "languages": _items(sections.get("languages", []), split_groups=True),
    }
    profile, invalid = _keep_valid(profile)

    missing = [
        label
        for label, key in (
            ("name", "full_name"),
            ("email", "email"),
            ("experience", "experience"),
            ("education", "education"),
            ("skills", "skills"),
        )
        if not profile[key]
    ]
    if missing:
        warnings.append(f"Not found in the CV: {', '.join(missing)}. Add them if they apply.")
    unplaced = [*leftover, *lost_experience, *lost_education, *lost_projects]
    unplaced += [*lost_achievements, *lost_references, *invalid]
    unplaced += [line.text for line in other]
    return Draft(profile=profile, unplaced="\n".join(unplaced).strip(), warnings=warnings)


def _clean(text: str) -> list[Line]:
    text = text.translate({0xA0: " ", 0x200B: None, 0xFEFF: None, 0xAD: None, 0: None})
    lines: list[Line] = []
    gap = False
    lone_bullet = False
    for raw in text.splitlines():
        stripped = re.sub(r"[ \t]*\t[ \t]*", " | ", raw.strip())
        stripped = re.sub(r" {2,}", " ", stripped)
        if not stripped:
            gap = True
            continue
        marker = BULLET.match(stripped)
        content = stripped[marker.end() :] if marker else stripped
        if content in {"•", "●", "▪", "■", "·", "-", "\uf0b7", "\uf0a7"}:
            lone_bullet = True  # Some PDFs put the bullet on a line before its text.
            continue
        lines.append(Line(content, bool(marker) or lone_bullet, gap))
        gap = lone_bullet = False
    return lines


def _heading(line: Line) -> str | None:
    if line.bullet or len(line.text) > 45:
        return None
    key = line.text.strip(" :|_-–—").casefold()  # noqa: RUF001
    if re.fullmatch(r"(?:\w ){3,}\w", key):  # Letter-spaced headings: E D U C A T I O N
        key = key.replace(" ", "")
    return SECTION_OF.get(re.sub(r"\s+", " ", key))


def _split(lines: list[Line]) -> tuple[dict[str, list[Line]], list[Line]]:
    sections: dict[str, list[Line]] = {}
    other: list[Line] = []
    current = "top"
    for line in lines:
        found = _heading(line)
        if found:
            current = found
            if found == "other":
                other.append(line)
        elif current == "other":
            other.append(line)
        else:
            sections.setdefault(current, []).append(line)
    return sections, other


def _without_links(text: str) -> str:
    return LINK.sub(" ", EMAIL.sub(" ", text))


def _name_and_rest(top: list[Line]) -> tuple[str, str, str, list[str]]:
    """Name, headline, location and the rest.

    The name is normally the first line made only of a few words, and the headline a job title
    right below it. A location is only taken from the line with the contact details, and only if
    it names the country.
    """
    name = headline = location = ""
    rest: list[str] = []
    for line in top:
        bare = re.sub(
            r"^(curriculum vitae|resume|résumé|cv)\b( of)?[\s:|-]*", "", line.text, flags=re.I
        )
        bare = re.sub(r"^name\s*[:|]\s*", "", bare, flags=re.I).strip()
        if not bare:
            continue
        words = bare.replace(".", " ").split()
        looks_like_name = (
            1 < len(words) <= 6
            and all(re.fullmatch(r"[^\W\d_](?:[^\W\d_]|['’-])*", word) for word in words)  # noqa: RUF001
            and all(word[0].isupper() for word in words)
            and not ROLE.search(bare)
            and not COMPANY.search(bare)
        )
        if not name and looks_like_name:
            name = bare.title() if bare.isupper() else bare
            continue
        remaining = PHONE.sub(" ", _without_links(line.text))
        remaining = re.sub(
            r"\b(e-?mail|phone|mobile|tel|linkedin|github)\b\s*:?", " ", remaining, flags=re.I
        )
        remaining = re.sub(r"\s+", " ", remaining).strip(" |,;:/-–•")  # noqa: RUF001
        if not remaining:
            continue
        is_title = ROLE.search(remaining) and len(remaining) <= 100 and remaining[-1] != "."
        if name and not headline and not rest and is_title and remaining == line.text.strip():
            headline = remaining
        elif not location and remaining != line.text.strip() and _ends_with_country(remaining):
            location = remaining
        else:
            rest.append(remaining)
    return name, headline, location, rest


def _ends_with_country(text: str) -> bool:
    last = text.rsplit(",", 1)[-1].strip()
    return "," in text and len(text) <= 80 and len(last) <= 30 and is_country(last)


def _plain_line(text: str) -> str:
    return BULLET.sub("", text).strip()


def _marked(text: str, marks: list[BoldLine]) -> str:
    """Puts back the bold words, each in the printed line where it was."""
    done = 0  # The lines come in order, so the search goes on after the last one.
    for line, words, before in marks:
        found = text.find(line, done) if line else -1
        if found < 0:
            continue
        above = text[:found].rstrip(" •")
        starts = not above or above.endswith("\n")
        if starts or above.replace("**", "").endswith(before):
            marked = with_bold(line, words)
            text = text[:found] + marked + text[found + len(line) :]
            done = found + len(marked)
    return text.replace("** **", " ")


def _skills(lines: list[Line], bold_lines: set[str]) -> tuple[list[str], list[dict[str, Any]]]:
    """All skills, and the groups they are in: "Testing: A, B", or a bold line above "A, B"."""
    skills: list[str] = []
    groups: list[dict[str, Any]] = []
    current: list[str] | None = None
    unfinished = ""
    for line in lines:
        text = f"{unfinished} {line.text}".strip()
        unfinished = ""
        label = re.match(r"^([^:,|]{2,40}):\s*", text)
        if label or (line.text in bold_lines and "," not in text and len(text) <= 40):
            current = []
            groups.append({"name": label[1] if label else text, "skills": current})
            text = text[label.end() :] if label else ""
        if text.endswith(",") and line is not lines[-1]:
            unfinished = text  # The list goes on in the next line.
            continue
        items = [item[:100] for item in _items([Line(text)], split_groups=True)] if text else []
        skills += items
        if current is not None:
            current += items
    if unfinished:
        skills += _items([Line(unfinished)], split_groups=True)
    return skills, [group for group in groups if group["skills"]]


SCORE = re.compile(r"\bC?GPA\b\s*[:=-]?\s*\d(?:\.\d+)?(?:\s*/\s*\d(?:\.\d+)?)?", re.I)
GRADE = re.compile(r"\b(class|division|distinction|merit|honou?rs|pass)\b", re.I)


def _scores(lines: list[Line]) -> tuple[list[str], list[Line]]:
    """Takes "GPA: 3.5/4.0" out, so that it is not mistaken for a qualification."""
    scores: list[str] = []
    rest: list[Line] = []
    for line in lines:
        if match := SCORE.search(line.text):
            scores.append(match[0])
            text = (line.text[: match.start()] + line.text[match.end() :]).strip(" |,()")
            if text:
                rest.append(Line(text, line.bullet, line.after_gap))
        else:
            rest.append(line)
    return scores, rest


def _projects(lines: list[Line]) -> tuple[list[Project], list[str]]:
    """Each starts with a line such as "Name | Python, SQL", followed by its description."""
    groups: list[tuple[list[str], list[Line]]] = []
    for line in lines:
        is_header = _is_header(line) or bool(LINK.search(line.text))
        starts = is_header and (not groups or (groups[-1][1] and line.after_gap))
        if starts:
            groups.append(([line.text], []))
        elif groups and is_header and not groups[-1][1] and not line.after_gap:
            groups[-1][0].append(line.text)
        elif groups:
            groups[-1][1].append(line)
    known = {id(line) for _, body in groups for line in body}
    known_text = {text for header, _ in groups for text in header}
    lost = [line.text for line in lines if id(line) not in known and line.text not in known_text]
    projects = []
    for header, body in groups:
        links = list(dict.fromkeys(link for text in header for link in LINK.findall(text)))
        parts = [part for text in header for part in LINK.sub("", text).split("|")]
        parts = [part.strip(" ,") for part in parts if part.strip(" ,")]
        project = _build(
            Project,
            {
                "name": parts[0] if parts else "",
                "technologies": ", ".join(parts[1:]),
                "links": [link if "://" in link else f"https://{link}" for link in links],
                "description": _join(body),
            },
        )
        if project:
            projects.append(project)
        else:
            lost += [*header, *(line.text for line in body)]
    return projects, lost


def _achievements(lines: list[Line]) -> tuple[list[Achievement], list[str]]:
    found: list[Achievement] = []
    lost = []
    for line in lines:
        text, date = line.text, None
        at_end = re.search(rf"[\s|,(-]*({_DATE})\)?$", text, re.I)
        if at_end:
            text, date = text[: at_end.start()].strip(), _date(at_end[1])
        if found and not line.bullet and (not text or not line.after_gap):
            found[-1].text = f"{found[-1].text} {text}".strip()[:500]
            found[-1].date = found[-1].date or date
        elif item := _build(Achievement, {"text": text, "date": date}):
            found.append(item)
        else:
            lost.append(line.text)
    return found, lost


_CONTACT_LABEL = re.compile(r"e-?mail|phone|tel(?:ephone)?|mobile|contact(?: no)?", re.I)


def _references(lines: list[Line]) -> tuple[list[Reference], list[str]]:
    """People with an email address or a phone number, which end each entry."""
    people: list[dict[str, str]] = []
    texts: list[list[str]] = []
    closed = True
    for line in lines:
        email, phone = EMAIL.search(line.text), PHONE.search(_without_links(line.text))
        words = [line.text]
        if email or phone:
            # "Dr. Kamala Sample, 077 000 0000, kamala@example.com" can also be one line.
            rest = line.text
            for contact in (email, phone):
                rest = rest.replace(contact[0], "|") if contact else rest
            parts = (part.strip(" .:-\u2013()") for part in re.split(r"[,;|•·]", rest))
            words = [part for part in parts if part and not _CONTACT_LABEL.fullmatch(part)]
        if closed and (words or not people):
            people.append({})
            texts.append([])
            closed = False
        texts[-1] += words
        if email or phone:
            closed = True
            people[-1] |= {"email": email[0]} if email else {}
            people[-1] |= {"phone": phone[0].strip()} if phone else {}
    found, lost = [], []
    for person, words in zip(people, texts, strict=True):
        values = person | {"name": words[0] if words else ""}
        if len(words) > 1:
            values["role"] = ", ".join(words[1:-1]) if len(words) > 2 else words[1]
        if len(words) > 2:
            values["organisation"] = words[-1]
        if words and person and (reference := _build(Reference, values)):
            found.append(reference)
        else:
            lost += [*words, *person.values()]
    return found, lost


def _join(lines: list[Line]) -> str:
    """Rejoin wrapped lines; keep bullets and paragraphs on their own lines."""
    out: list[str] = []
    for line in lines:
        if line.bullet:
            out.append(f"• {line.text}")
        elif out and not line.after_gap:
            out[-1] += f" {line.text}"
        else:
            out.append(line.text)
    return "\n".join(out)


def _items(lines: list[Line], split_groups: bool = False) -> list[str]:
    items = []
    for line in lines:
        # "Databases: MySQL, Redis" is a group of skills with a label.
        text = re.sub(r"^[^:,|]{2,40}:\s*", "", line.text) if split_groups else line.text
        # Commas inside brackets belong to the item: "AWS (EC2, S3)".
        pattern = r"[,;|•·]\s*(?![^()]*\))" if split_groups else r"\s*[|•]\s*"
        items += [piece.strip().strip(" .") for piece in re.split(pattern, text)]
    return [item for item in items if item]


def _date(text: str) -> str:
    year = re.search(r"(?:19|20)\d\d", text)
    assert year  # noqa: S101  (guaranteed by the pattern that matched)
    word = re.match(r"[a-z]+", text, re.I)
    number = re.match(r"(\d{1,2})\s?[/.]", text)
    month = MONTHS[word[0].lower()] if word else int(number[1]) if number else None
    return f"{year[0]}-{month:02d}" if month else year[0]


def _is_header(line: Line) -> bool:
    return not line.bullet and len(line.text) <= 120 and not line.text.endswith((".", ";"))


def _entries[M: BaseModel](
    lines: list[Line],
    build: Callable[[list[str], dict[str, Any], bool, bool, str], M | None],
    main: re.Pattern[str],
) -> tuple[list[M], list[str]]:
    """Split a section into entries. Each entry is anchored by a line with dates."""
    pattern = RANGE if any(RANGE.search(line.text) for line in lines) else SINGLE
    anchors = [i for i, line in enumerate(lines) if not line.bullet and pattern.search(line.text)]
    if not anchors:
        return [], [line.text for line in lines]
    starts = []
    floor = 0
    for anchor in anchors:
        start = anchor
        own = _pieces([pattern.sub(" | ", lines[anchor].text)])
        has_main = any(main.search(piece) for piece in own)
        # A title and company can sit above the dates; look back at most two lines.
        reach = 2 if not own else 0 if has_main and len(own) > 1 else 1
        while start > floor and anchor - start < reach and _is_header(lines[start - 1]):
            # A gap usually separates entries, unless the title is still missing.
            title_above = not has_main and main.search(lines[start - 1].text)
            if lines[start].after_gap and (own or start < anchor) and not title_above:
                break
            start -= 1
        starts.append(start)
        floor = anchor + 1
    lost = [line.text for line in lines[: starts[0]]]
    entries = []
    for start, anchor, end in zip(starts, anchors, [*starts[1:], len(lines)], strict=True):
        match = pattern.search(lines[anchor].text)
        assert match  # noqa: S101
        header = [line.text for line in lines[start:anchor]]
        header.append(pattern.sub(" | ", lines[anchor].text, count=1))
        body = lines[anchor + 1 : end]
        pieces = _pieces(header)
        # The company is often on the line after the title and dates.
        while len(pieces) < 2 and body and _is_header(body[0]) and len(body[0].text) <= 80:
            pieces += _pieces([body.pop(0).text])
        found = match.groupdict()
        dates = {
            "start": _date(found["start"]),
            "end": _date(found["end"]) if found.get("end") else None,
        }
        entry = build(pieces, dates, bool(found.get("now")), pattern is SINGLE, _join(body))
        if entry:
            entries.append(entry)
        else:
            lost += [line.text for line in lines[start:end]]
    return entries, lost


def _pieces(header: list[str]) -> list[str]:
    parts: list[str] = []
    for text in header:
        parts += re.split(r"\s*\|\s*|\s+[–—-]\s+|\s+@\s+|\s+at\s+(?=[A-Z])", text)  # noqa: RUF001
    return [part.strip(" ,()") for part in parts if part.strip(" ,()-–—")]  # noqa: RUF001


def _split_comma(pieces: list[str], left: re.Pattern[str], right: re.Pattern[str]) -> list[str]:
    """'Software Engineer, Example Ltd' only splits when both halves are recognised."""
    if len(pieces) == 1 and "," in pieces[0]:
        first, second = (half.strip() for half in pieces[0].split(",", 1))
        if left.search(first) and right.search(second):
            return [first, second]
    return pieces


def _assign(
    pieces: list[str], main: re.Pattern[str], owner: re.Pattern[str]
) -> tuple[str, str, list[str]]:
    """Choose which piece is the title and which the organisation; default to their order."""
    pieces = _split_comma(pieces, main, owner)
    title = next((p for p in pieces if main.search(p) and not owner.search(p)), None)
    title = title or next((p for p in pieces if main.search(p)), pieces[0])
    rest = [p for p in pieces if p is not title]
    company = next((p for p in rest if owner.search(p)), rest[0] if rest else "")
    return title, company, [p for p in rest if p is not company]


def _build[M: BaseModel](model: type[M], values: dict[str, Any]) -> M | None:
    try:
        return model.model_validate(values)
    except ValidationError:
        pass
    try:  # Contradictory dates are left for the user instead of being corrected.
        return model.model_validate(values | {"start": None, "end": None})
    except ValidationError:
        return None


def _experience(
    pieces: list[str], dates: dict[str, Any], now: bool, single: bool, body: str
) -> Experience | None:
    if not pieces:
        return None
    title, company, rest = _assign(pieces, ROLE, COMPANY)
    if not rest and _ends_with_country(company):  # "Example Ltd, Sri Lanka"
        company, country = company.rsplit(",", 1)
        rest = [country.strip()]
    values = {"title": title, "company": company, "location": ", ".join(rest)}
    return _build(Experience, values | dates | {"current": now, "description": body})


def _education(
    pieces: list[str], dates: dict[str, Any], now: bool, single: bool, body: str
) -> Education | None:
    if not pieces:
        return None
    title, school, rest = _assign(pieces, QUALIFICATION, SCHOOL)
    if single:  # One year next to a qualification is normally when it was finished.
        dates = {"start": None, "end": dates["start"]}
    grade = next((part for part in rest if GRADE.search(part)), "")
    rest = [part for part in rest if part != grade]
    details = "\n".join(part for part in (", ".join(rest), body) if part)
    values = {"qualification": title, "institution": school, "grade": grade, "details": details}
    return _build(Education, values | dates)


def _keep_valid(profile: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    """Move values that the profile would reject to the unplaced text."""
    invalid: list[str] = []
    for key, value in profile.items():
        adapter = TypeAdapter[Any](ProfileData.model_fields[key].rebuild_annotation())
        if isinstance(value, list) and value and isinstance(value[0], str):
            good = []
            for item in value:
                try:
                    adapter.validate_python([item])
                    good.append(item)
                except ValidationError:
                    invalid.append(item)
            profile[key] = adapter.validate_python(good[:200] if key != "links" else good[:20])
        elif value not in ("", None, []):
            try:
                adapter.validate_python(value)
            except ValidationError:
                invalid.append(value if isinstance(value, str) else "")
                profile[key] = [] if isinstance(value, list) else "" if key != "email" else None
    return profile, [item for item in invalid if item]
