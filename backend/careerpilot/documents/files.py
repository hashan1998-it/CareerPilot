"""PDF and Word files. Both are made from the same rows, so they say the same.

The design follows the owner's own CV: a centred head with a round photo, capital headings with a
line, dates on the right, and skills in columns.
"""

import io
import os
import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass, field, replace
from functools import cache
from html import escape
from pathlib import Path
from typing import Any, Literal
from urllib.parse import urlsplit

import docx
import pymupdf
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT
from docx.opc.constants import RELATIONSHIP_TYPE
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Pt, RGBColor

from careerpilot.documents.content import Content, Letter
from careerpilot.profile.extract import pdf_lock
from careerpilot.profile.markup import BOLD, is_bullet, lines
from careerpilot.profile.schema import ProfileData

FileFormat = Literal["pdf", "docx"]


def _accent(content: Content) -> str:
    if isinstance(content, ProfileData):
        return {"navy": "17365D", "minimal": "165B55"}.get(content.cv_theme, "000000")
    return "000000"


PREVIEW_DPI = 110
MAX_PREVIEW_PAGES = 10
_NOT_IN_XML = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]")
_MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
_SITES = {"linkedin.com": "LinkedIn", "github.com": "GitHub", "gitlab.com": "GitLab"}

Style = Literal[
    "name", "headline", "contact", "rule", "heading", "entry", "project", "study", "second",
    "text", "bullet", "skills", "subject", "spaced",
]  # fmt: skip
_SIZES: dict[Style, float] = {
    "name": 21, "headline": 13.5, "heading": 11.5, "entry": 11, "project": 11, "study": 11,
    "subject": 11,
}  # fmt: skip
TEXT_SIZE = 10.0

# The space above a row in points, and how much of the spare height of a page it takes. These are
# the measures of the owner's own LaTeX template, less what is already part of a line's height.
Gap = tuple[float, float]
_GAPS: dict[Style, Gap] = {
    "headline": (-3.7, 0), "contact": (1, 0), "rule": (5.9, 2), "heading": (5.6, 8),
    "entry": (3.1, 4), "project": (2.1, 3), "study": (3.1, 4), "second": (0.7, 0),
    "text": (1.6, 2), "bullet": (1.6, 2), "subject": (9, 0), "spaced": (14, 0),
}  # fmt: skip
_GAPS_AFTER: dict[tuple[Style, Style], Gap] = {
    ("headline", "contact"): (3, 0),
    ("rule", "text"): (4.2, 3),
    ("heading", "entry"): (2.7, 5.5),
    ("heading", "project"): (1.6, 4.5),
    ("heading", "study"): (-1.1, 1.5),
    ("heading", "bullet"): (0.8, 3.5),
    ("heading", "skills"): (1, 1.5),
    ("heading", "text"): (-1, 1.5),
}
_LIST_END: Gap = (2, 2)
MOST_STRETCH = 0.55  # A short CV keeps some empty space at the end instead of wide gaps.
LINE_HEIGHT = 1.28
SIDE = 36.0
TOP, BOTTOM = 25.8, 17.0
PHOTO_TOP = 24.9
SKILLS_COLUMN = 122.5
BULLET_COLUMN, BULLET_TEXT = 5.0, 15.0
PHOTO = 78.0
SOFT_SKILLS = "soft skills"


@dataclass(frozen=True)
class Span:
    text: str
    bold: bool = False
    italic: bool = False
    url: str = ""


@dataclass(frozen=True)
class Row:
    style: Style
    left: list[Span] = field(default_factory=list)
    right: list[Span] = field(default_factory=list)


def _rich(text: str) -> list[Span]:
    spans = []
    for number, part in enumerate(BOLD.split(text)):
        if part:
            spans.append(Span(part, bold=number % 2 == 1))
    return spans


def _month(value: str) -> str:
    year, _, month = value.partition("-")
    return f"{_MONTHS[int(month) - 1]} {year}" if month else year


def _period(start: str | None, end: str | None, current: bool = False) -> str:
    last = "Present" if current else _month(end) if end else ""
    return " - ".join(part for part in (_month(start) if start else "", last) if part)


def _link(url: str, other: str = "") -> Span:
    host = (urlsplit(url).hostname or url).removeprefix("www.")
    name = next(
        (name for site, name in _SITES.items() if host == site or host.endswith("." + site)),
        other or host,
    )
    return Span(name, url=url)


def _joined(spans: Iterable[Span]) -> list[Span]:
    result: list[Span] = []
    for span in spans:
        if span.text:
            result += [Span(" | "), span] if result else [span]
    return result


def rows(content: Content) -> list[Row]:
    found = _letter(content) if isinstance(content, Letter) else _cv(content)

    def clean(spans: list[Span]) -> list[Span]:
        kept = (replace(span, text=_NOT_IN_XML.sub("", span.text)) for span in spans)
        return [span for span in kept if span.text]

    result = [Row(row.style, clean(row.left), clean(row.right)) for row in found]
    return [row for row in result if row.left or row.right or row.style == "rule"]


def _size(style: Style) -> float:
    return _SIZES.get(style, TEXT_SIZE)


def _gap(before: Style | None, row: Style) -> Gap:
    if before is None:
        return 0, 0
    space, share = _GAPS_AFTER.get((before, row)) or _GAPS.get(row, (0, 0))
    if before == "bullet" != row:
        return space + _LIST_END[0], share + _LIST_END[1]
    return space, share


def _needed(found: list[Row], index: int) -> float:
    """The height that must be free: a heading stays with what follows it."""
    row = found[index]
    texts = ("".join(span.text for span in side) for side in (row.left, row.right))
    height = (1 + max(text.count("\n") for text in texts)) * _size(row.style) * LINE_HEIGHT
    if row.style in ("heading", "entry", "project", "study") and index + 1 < len(found):
        height += max(0, _gap(row.style, found[index + 1].style)[0]) + _needed(found, index + 1)
    return height


def _head(content: Content) -> list[Row]:
    email = Span(content.email or "", url=f"mailto:{content.email}")
    contact = _joined([Span(content.location), email, Span(content.phone)])
    return [Row("name", [Span(content.full_name.upper(), bold=True)]), Row("contact", contact)]


def _details(text: str) -> list[Row]:
    """One line is a paragraph. Several are a list."""
    found = lines(text)
    is_list = len(found) > 1 or is_bullet(text)
    return [Row("bullet" if is_list else "text", _rich(line)) for line in found]


def _heading(text: str) -> Row:
    return Row("heading", [Span(text.upper(), bold=True)])


def _cv(cv: ProfileData) -> list[Row]:
    """A section without content has no heading. References are never printed."""
    name, contact = _head(cv)
    result = [name, Row("headline", [Span(cv.headline, bold=True)]), contact]
    links = _joined(_link(link, "Portfolio") for link in cv.links)
    result += [Row("contact", links), Row("rule")]
    awards = [
        Row(
            "bullet",
            _rich(" ".join(won.text.split())),
            [Span(_period(won.date, None), italic=True)],
        )
        for won in cv.achievements
    ]
    sections = {
        "summary": [Row("text", _rich(line)) for line in lines(cv.summary)],
        "experience": _experience(cv),
        "projects": _projects(cv),
        "skills": _skills(cv),
        "education": _education(cv),
        "certifications": [
            _heading("Certifications"),
            *(Row("bullet", [Span(item)]) for item in cv.certifications),
        ]
        if cv.certifications
        else [],
        "languages": [_heading("Languages"), Row("text", [Span(", ".join(cv.languages))])]
        if cv.languages
        else [],
        "achievements": [_heading("Achievements"), *awards] if awards else [],
    }
    for hidden in cv.hidden_sections:
        sections.pop(hidden, None)
    if cv.academic_awards and sections.get("education") and sections.get("achievements"):
        sections["education"].extend(awards)
        del sections["achievements"]
    order: list[str] = list(cv.section_order) or ["summary", cv.first_section]
    if not cv.section_order and cv.first_section == "education":
        order.append("certifications")
    for key in dict.fromkeys([*order, *sections]):
        result.extend(sections.get(key, []))
    return result


def _experience(cv: ProfileData) -> list[Row]:
    result = [_heading("Work experience")] if cv.experience else []
    for job in cv.experience:
        place = ", ".join(part for part in (job.company, job.location) if part)
        left = _joined([Span(job.title, bold=True), Span(place, italic=True)])
        dates = _period(job.start, job.end, job.current)
        result += [Row("entry", left, [Span(dates, italic=True)]), *_details(job.description)]
    return result


def _projects(cv: ProfileData) -> list[Row]:
    result = [_heading("Projects")] if cv.projects else []
    for project in cv.projects:
        left = _joined([Span(project.name, bold=True), Span(project.technologies, italic=True)])
        links = _joined(_link(link, "Live demo") for link in project.links)
        result += [Row("project", left, links), *_details(project.description)]
    return result


def _skills(cv: ProfileData) -> list[Row]:
    result = []
    filled = [group for group in cv.skill_groups if group.skills]
    soft = [group for group in filled if group.name.casefold() == SOFT_SKILLS]
    groups = [group for group in filled if group not in soft]
    grouped = {skill.casefold() for group in filled for skill in group.skills}
    others = ", ".join(skill for skill in cv.skills if skill.casefold() not in grouped)
    if groups or others:
        result.append(_heading("Technical skills" if groups else "Skills"))
        for group in groups:
            values = Span(", ".join(group.skills))
            result.append(Row("skills", [Span(group.name, bold=True)], [values]))
        if others and groups:
            result.append(Row("skills", [Span("Other", bold=True)], [Span(others)]))
        elif others:
            result.append(Row("text", [Span(others)]))
    for group in soft:
        result.append(_heading(group.name))
        # Skills stay in one piece at the end of a line.
        names = [f"•\u00a0{skill}".replace(" ", "\u00a0") for skill in group.skills]
        result.append(Row("text", [Span("\u2003 ".join(names))]))
    return result


def _education(cv: ProfileData) -> list[Row]:
    """Academic qualifications in the order supplied by the candidate."""
    result = [_heading("Education")] if cv.education else []
    for study in cv.education:
        left = _joined([Span(study.qualification, bold=True), Span(study.grade, italic=True)])
        years = Span(_period(study.start, study.end), italic=True)
        result.append(Row("study", left, [Span(study.score, bold=True)]))
        result.append(Row("second", [Span(study.institution)], [years]))
        result += _details(study.details)
    return result


def _letter(letter: Letter) -> list[Row]:
    def one(style: Style, text: str, bold: bool = False) -> Row:
        return Row(style, [Span(text, bold=bold)])

    paragraphs = re.split(r"\n\s*\n", letter.body)
    return [
        *_head(letter),
        Row("rule"),
        one("spaced", letter.date),
        one("spaced", letter.recipient),
        one("spaced", letter.greeting),
        one("subject", letter.subject, bold=True),
        *(Row("subject", _rich(" ".join(text.split()))) for text in paragraphs if text.strip()),
        one("spaced", letter.closing),
        one("spaced", letter.full_name),
    ]


# PDF

_FONTS = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
_FACES = {
    "calibri.ttf": "",
    "calibrib.ttf": "font-weight: bold;",
    "calibrii.ttf": "font-style: italic;",
}
_HAS_CALIBRI = all((_FONTS / name).is_file() for name in _FACES)
_FACE_CSS = "".join(
    f"@font-face {{ font-family: cv; src: url({name}); {style} }}\n"
    for name, style in _FACES.items()
)
# Fonts draw pairs such as "fi" and "ti" as one character, which software that reads CVs can get
# wrong: "Certi?cate". An empty element between the letters prevents it.
_PAIRED = re.compile(r"([ft])(?=[fijtlbhk])")


@cache
def _font_files() -> Any:
    """Kept in memory, because the fonts are read again for every row."""
    archive = pymupdf.Archive()
    for name in _FACES:
        archive.add((_FONTS / name).read_bytes(), name)
    return archive


def _measure() -> dict[bool, Any]:
    if not _HAS_CALIBRI:
        return {False: pymupdf.Font("helv"), True: pymupdf.Font("hebo")}
    return {
        bold: pymupdf.Font(fontfile=str(_FONTS / name))
        for bold, name in ((False, "calibri.ttf"), (True, "calibrib.ttf"))
    }


def _html(spans: list[Span]) -> str:
    """Everything is escaped: it is text, never markup."""
    parts = []
    for span in spans:
        # Wider spaces around the marks between details.
        text = escape(
            span.text.replace(" | ", "\u00a0 | \u00a0") if span.text == " | " else span.text
        )
        if not span.url:  # Links could be cut at the empty element.
            text = _PAIRED.sub(r"\1<span></span>", text)
        text = text.replace("\n", "<br/>")
        if span.url:
            text = f'<a href="{escape(span.url)}"><span class="link">{text}</span></a>'
        if span.bold:
            text = f"<b>{text}</b>"
        if span.italic:
            text = f"<i>{text}</i>"
        parts.append(text)
    return "".join(parts)


def _usual_characters(document: Any) -> None:
    """Calibri draws "-" and U+2010 alike, and the file would name the rare one.

    Copied text and software that reads CVs would then not find "end-to-end".
    """
    for number in range(1, document.xref_length()):
        if not document.xref_is_stream(number):
            continue
        stream = document.xref_stream(number)
        if stream and b"begincmap" in stream:
            fixed = re.sub(rb"<2010>|<2011>|<00ad>", b"<002d>", stream, flags=re.I)
            fixed = re.sub(rb"<00a0>", b"<0020>", fixed, flags=re.I)
            if fixed != stream:
                document.update_stream(number, fixed)


class _Layout:
    """Places rows from top to bottom. `stretch` spreads the spare height over the gaps."""

    def __init__(self, stretch: float, content: Content) -> None:
        self.stretch = stretch
        self.accent = _accent(content)
        self.justify = isinstance(content, Letter)
        self.minimal = isinstance(content, ProfileData) and content.cv_theme == "minimal"
        self.shares = 0.0
        self.before: Style | None = None
        self.page = pymupdf.paper_rect("a4")
        self.left, self.end = SIDE, self.page.x1 - SIDE
        self.buffer = io.BytesIO()
        self.writer = pymupdf.DocumentWriter(self.buffer)
        self.archive = _font_files() if _HAS_CALIBRI else None
        self.fonts = _measure()
        self.pages = 0
        self.links: list[tuple[int, tuple[float, ...], str]] = []
        self.rules: list[tuple[int, float, float]] = []
        self.device: Any = None
        self._new_page()

    def _new_page(self) -> None:
        if self.device is not None:
            self.writer.end_page()
        self.device = self.writer.begin_page(self.page)
        self.pages += 1
        self.y = TOP

    def _width(self, spans: list[Span], size: float) -> float:
        # A little more than measured, for other alphabets and rounding.
        return sum(self.fonts[s.bold].text_length(s.text, size) for s in spans) * 1.03 + 3

    def _story(self, spans: list[Span], size: float, align: str, color: str = "000000") -> Any:
        family = "cv" if _HAS_CALIBRI else "sans-serif"
        css = (
            f"{_FACE_CSS if _HAS_CALIBRI else ''}"
            f"body {{ font-family: {family}; font-size: {size}pt; line-height: {LINE_HEIGHT}; "
            f"text-align: {align}; color: #{color}; margin: 0; }}\n"
            "p { margin: 0; } a, a:link, .link { color: #000000; text-decoration: underline; }"
        )
        return pymupdf.Story(f"<p>{_html(spans)}</p>", user_css=css, archive=self.archive)

    def _draw(self, story: Any, x0: float, x1: float) -> float:
        """Draws from the current height, on further pages if needed. Returns the lowest point."""
        while True:
            area = pymupdf.Rect(x0, self.y, x1, self.page.y1 - BOTTOM)
            more, filled = story.place(area)
            story.element_positions(lambda element: self._note_link(element))
            story.draw(self.device)
            if not more:
                return float(filled[3])
            self._new_page()

    def _note_link(self, element: Any) -> None:
        link = (self.pages - 1, tuple(element.rect), element.href)
        if not element.href or link in self.links:
            return
        last = self.links[-1] if self.links else None
        if last and last[0] == link[0] and last[2] == link[2] and last[1][1] == link[1][1]:
            # The words of one link beside each other are one area.
            area = (last[1][0], last[1][1], max(last[1][2], link[1][2]), last[1][3])
            self.links[-1] = (link[0], area, link[2])
        else:
            self.links.append(link)

    @property
    def spare(self) -> float:
        return float(self.page.y1) - BOTTOM - self.y

    def add(self, row: Row, needed: float, has_photo: bool) -> None:
        size = _size(row.style)
        if self.y > TOP:
            space, share = _gap(self.before, row.style)
            self.shares += share
            self.y += space + share * self.stretch
        self.before = row.style
        if needed > self.spare:
            self._new_page()
        left, end = self.left, self.end
        if row.style == "rule":
            if has_photo:
                space, share = _GAPS["rule"]
                self.y = max(self.y, PHOTO_TOP + PHOTO + space + share * self.stretch)
            if not self.minimal:
                self.rules.append((self.pages - 1, self.y, 1.2))
            return
        start = self.y
        if row.style in ("name", "headline", "contact"):
            # Centred on the page, and away from the photo.
            room = PHOTO + 8 if has_photo else 0
            color = self.accent if row.style == "name" else "000000"
            self.y = self._draw(
                self._story(row.left, size, "left" if self.minimal else "center", color),
                left if self.minimal else left + room,
                end - room,
            )
        elif row.style == "skills":
            middle = left + SKILLS_COLUMN
            label = self._draw(self._story(row.left, size, "left"), left, middle - 6)
            page = self.pages
            self.y = start
            values = self._draw(self._story(row.right, size, "left"), middle, end)
            self.y = max(label, values) if self.pages == page else values
        else:
            if row.style == "bullet":
                self._draw(self._story([Span("•")], size, "left"), left + BULLET_COLUMN, end)
                self.y = start
                left += BULLET_TEXT
            width = self._width(row.right, size) if row.right else 0
            limit = end - min(width + 8, (end - left) / 2) if width else end
            justify = row.style in ("text", "bullet", "subject") and self.justify
            bottom = start
            if row.left:
                color = self.accent if row.style == "heading" else "000000"
                story = self._story(row.left, size, "justify" if justify else "left", color)
                bottom = self._draw(story, left, limit)
            if row.right:
                self.y = start if bottom >= start else TOP
                side = max(end - width, limit)
                bottom = max(bottom, self._draw(self._story(row.right, size, "right"), side, end))
            self.y = bottom
        if row.style == "heading" and not self.minimal:
            self.rules.append((self.pages - 1, self.y - 2, 0.6))

    def finish(self, title: str, author: str, photo: bytes | None) -> Any:
        self.writer.end_page()
        self.writer.close()
        document = pymupdf.open(stream=self.buffer.getvalue(), filetype="pdf")
        color = tuple(bytes.fromhex(self.accent))
        stroke = (color[0] / 255, color[1] / 255, color[2] / 255)
        for number, y, width in self.rules:
            line = (self.left, y), (self.end, y)
            document[number].draw_line(*line, width=width, color=stroke)
        for number, place, url in self.links:
            link = {"kind": pymupdf.LINK_URI, "from": pymupdf.Rect(place), "uri": url}
            document[number].insert_link(link)
        if photo:
            area = pymupdf.Rect(self.end - PHOTO, PHOTO_TOP, self.end, PHOTO_TOP + PHOTO)
            document[0].insert_image(area, stream=photo)
        document.subset_fonts()  # Otherwise a Sinhala name adds megabytes.
        _usual_characters(document)
        document.set_metadata({"title": title, "author": author})
        return document


def _pdf_document(content: Content, title: str, photo: bytes | None) -> Any:
    """Only while holding the lock."""
    photo = photo if isinstance(content, ProfileData) and content.show_photo else None
    found = rows(content)

    def lay_out(stretch: float) -> _Layout:
        layout = _Layout(stretch, content)
        for index, row in enumerate(found):
            layout.add(row, _needed(found, index), photo is not None)
        return layout

    best = lay_out(0)
    if best.shares:
        # Fonts and margins never shrink. A CV that is too long is for the user to shorten.
        full = best.spare / best.shares if best.pages == 1 else 1
        limit = MOST_STRETCH if isinstance(content, ProfileData) else 1.5
        stretched = lay_out(min(full, limit) * 0.99)
        if stretched.pages == best.pages:
            best = stretched
    return best.finish(title, content.full_name, photo)


def to_pdf(content: Content, title: str, photo: bytes | None = None) -> bytes:
    with pdf_lock, _pdf_document(content, title, photo) as document:
        return bytes(document.tobytes(garbage=3, deflate=True))


def room(content: Content, photo: bytes | None = None, *, single_page: bool = False) -> int:
    """How many more lines of a list fit on the last page, before the spare height is spread."""
    photo = photo if isinstance(content, ProfileData) and content.show_photo else None
    found = rows(content)
    with pdf_lock:
        layout = _Layout(0, content)
        for index, row in enumerate(found):
            layout.add(row, _needed(found, index), photo is not None)
        layout.writer.end_page()
        layout.writer.close()
        if single_page and layout.pages > 1:
            return 0
        height = _size("bullet") * LINE_HEIGHT + max(0, _gap("bullet", "bullet")[0])
        return max(0, int(layout.spare // height))


def preview(content: Content, photo: bytes | None = None) -> tuple[int, list[bytes]]:
    """The number of pages, and pictures of the first ones, taken from the PDF itself."""
    total, pictures, _ = preview_with_text(content, photo)
    return total, pictures


def preview_with_text(content: Content, photo: bytes | None) -> tuple[int, list[bytes], str]:
    """Use the actual PDF text stream so the user can inspect extraction order."""
    with pdf_lock, _pdf_document(content, "Preview", photo) as document:
        shown = range(min(document.page_count, MAX_PREVIEW_PAGES))
        pictures = [document[n].get_pixmap(dpi=PREVIEW_DPI).tobytes("png") for n in shown]
        text = "\n".join(document[n].get_text() for n in shown)
        return document.page_count, pictures, text


# Word

_WORD_STYLES: dict[Style, str] = {
    "name": "Title", "heading": "Heading 1", "entry": "Heading 2", "project": "Heading 2",
    "study": "Heading 2", "bullet": "List Bullet",
}  # fmt: skip


def _write(paragraph: Any, spans: list[Span], size: float, color: str = "000000") -> None:
    for span in spans:
        run = paragraph.add_run(span.text)
        run.bold, run.italic, run.font.size = span.bold, span.italic, Pt(size)
        run.font.color.rgb = RGBColor.from_string(color)
        if span.url:
            run.font.underline = True
            target = paragraph.part.relate_to(
                span.url, RELATIONSHIP_TYPE.HYPERLINK, is_external=True
            )
            link = OxmlElement("w:hyperlink")
            link.set(qn("r:id"), target)
            run._r.addprevious(link)
            link.append(run._r)


def _underline(paragraph: Any, eighths: int, color: str) -> None:
    """A line below the paragraph, across the page."""
    border = parse_xml(
        f'<w:pBdr {nsdecls("w")}><w:bottom w:val="single" w:sz="{eighths}" w:space="1" '
        f'w:color="{color}"/></w:pBdr>'
    )
    paragraph._p.get_or_add_pPr().insert_element_before(
        border, "w:shd", "w:tabs", "w:suppressAutoHyphens", "w:spacing", "w:ind", "w:jc", "w:rPr"
    )


def _place_photo(paragraph: Any, photo: bytes) -> None:
    """At the right edge, with the text beside it."""
    inline = paragraph.add_run().add_picture(io.BytesIO(photo), Pt(PHOTO), Pt(PHOTO))._inline
    inline.docPr.set("descr", "Photo")
    anchor = parse_xml(
        f"<wp:anchor {nsdecls('wp')} distT='0' distB='0' distL='0' distR='0' simplePos='0' "
        "relativeHeight='1' behindDoc='1' locked='0' layoutInCell='1' allowOverlap='1'>"
        "<wp:simplePos x='0' y='0'/>"
        "<wp:positionH relativeFrom='margin'><wp:align>right</wp:align></wp:positionH>"
        "<wp:positionV relativeFrom='margin'><wp:align>top</wp:align></wp:positionV>"
        "</wp:anchor>"
    )
    children = list(inline)
    anchor.append(children[0])  # The size.
    anchor.append(parse_xml(f"<wp:wrapNone {nsdecls('wp')}/>"))
    for child in children[1:]:
        anchor.append(child)
    inline.getparent().replace(inline, anchor)


def to_docx(content: Content, title: str, photo: bytes | None = None) -> bytes:
    document = docx.Document()
    section = document.sections[0]
    section.page_width, section.page_height = Pt(595.3), Pt(841.9)
    section.left_margin = section.right_margin = Pt(SIDE)
    section.top_margin, section.bottom_margin = Pt(TOP), Pt(BOTTOM)
    width = 595.3 - 2 * SIDE
    accent = _accent(content)
    minimal = isinstance(content, ProfileData) and content.cv_theme == "minimal"
    for name in ("Normal", "Title", "Heading 1", "Heading 2", "List Bullet"):
        style: Any = document.styles[name]
        style.font.name = "Calibri"
        # The theme's own fonts, colours and lines would otherwise win for headings.
        properties = style.element.get_or_add_rPr()
        fonts = properties.get_or_add_rFonts()
        for theme in ("asciiTheme", "hAnsiTheme", "eastAsiaTheme", "cstheme"):
            fonts.attrib.pop(qn(f"w:{theme}"), None)
        for tag in ("w:color", "w:spacing", "w:kern"):
            for node in properties.findall(qn(tag)):
                properties.remove(node)
        for node in style.element.get_or_add_pPr().findall(qn("w:pBdr")):
            style.element.pPr.remove(node)

    has_photo = bool(photo and isinstance(content, ProfileData) and content.show_photo)
    paragraph: Any = None
    before: Style | None = None
    for row in rows(content):
        size = _size(row.style)
        above, share = _gap(before, row.style)
        space = max(0, above + share / 2)  # Word cannot spread the spare height by itself.
        before = row.style
        if row.style == "rule":
            if not minimal:
                _underline(paragraph, 10, accent)
            continue
        paragraph = document.add_paragraph(style=_WORD_STYLES.get(row.style, "Normal"))
        look = paragraph.paragraph_format
        look.space_before, look.space_after, look.line_spacing = Pt(space), Pt(0), 1.05
        if row.style in ("name", "headline", "contact"):
            paragraph.alignment = WD_ALIGN_PARAGRAPH.LEFT if minimal else WD_ALIGN_PARAGRAPH.CENTER
            if row.style == "name" and has_photo and photo:
                _place_photo(paragraph, photo)
        elif row.style in ("text", "subject", "bullet") and not row.right:
            paragraph.alignment = (
                WD_ALIGN_PARAGRAPH.LEFT
                if isinstance(content, ProfileData)
                else WD_ALIGN_PARAGRAPH.JUSTIFY
            )
        if row.style == "bullet":
            look.left_indent, look.first_line_indent = Pt(BULLET_TEXT), Pt(-10)
        if row.style in ("heading", "entry", "project", "study"):
            look.keep_with_next = True
        color = accent if row.style in ("name", "heading") else "000000"
        _write(paragraph, row.left, size, color)
        if row.style == "skills":
            look.left_indent = Pt(SKILLS_COLUMN)
            look.first_line_indent = Pt(-SKILLS_COLUMN)
            look.tab_stops.add_tab_stop(Pt(SKILLS_COLUMN))
        elif row.right:
            look.tab_stops.add_tab_stop(Pt(width), WD_TAB_ALIGNMENT.RIGHT)
        if row.right:
            _write(paragraph, [Span("\t"), *row.right], size)
        if row.style == "heading" and not minimal:
            _underline(paragraph, 5, accent)
    details = document.core_properties
    details.title, details.author, details.comments = title[:250], content.full_name, ""
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def file_name(*parts: str) -> str:
    """Safe on Windows. Letters of any language are kept."""
    text = "_".join(part for part in parts if part)
    kept = "".join(c if unicodedata.category(c)[0] in "LMN" else "_" for c in text)
    return re.sub(r"_+", "_", kept).strip("_")[:120] or "Document"
