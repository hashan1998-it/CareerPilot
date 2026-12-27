"""PDF and Word files. Both are made from the same rows, so they say the same.

The design follows the owner's own CV: a centred head with a round photo, capital headings with a
line, dates on the right, and skills and references in columns.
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
from docx.shared import Pt

from careerpilot.documents.content import Content, Letter
from careerpilot.profile.extract import pdf_lock
from careerpilot.profile.markup import BOLD, is_bullet, lines
from careerpilot.profile.schema import ProfileData

FileFormat = Literal["pdf", "docx"]
PREVIEW_DPI = 110
MAX_PREVIEW_PAGES = 10
_NOT_IN_XML = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]")
_MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
_SITES = {"linkedin.com": "LinkedIn", "github.com": "GitHub", "gitlab.com": "GitLab"}

# What a row is, with its text size and the space above it, in points.
Style = Literal[
    "name", "headline", "contact", "rule", "heading", "entry", "second", "text", "bullet",
    "skills", "people", "subject", "spaced",
]  # fmt: skip
_LOOK: dict[Style, tuple[float, float]] = {
    "name": (21, 0), "headline": (13.5, 0), "contact": (10, 2.5), "rule": (10, 12),
    "heading": (11.5, 13), "entry": (11, 7), "second": (10, 1.5), "text": (10, 5),
    "bullet": (10, 3.7), "skills": (10, 0.6), "people": (10, 4), "subject": (11, 9),
    "spaced": (10, 14),
}  # fmt: skip
LINE_HEIGHT = 1.28
SIDE = 36.0
TOP, BOTTOM = 26.0, 16.0
SKILLS_COLUMN = 122.5
BULLET_COLUMN, BULLET_TEXT = 5.0, 15.0
PHOTO = 78.0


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
    name = next((name for site, name in _SITES.items() if host.endswith(site)), other or host)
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
    name, contact = _head(cv)
    result = [name, Row("headline", [Span(cv.headline, bold=True)]), contact]
    result += [Row("contact", _joined(_link(link) for link in cv.links)), Row("rule")]
    result += [Row("text", _rich(line)) for line in lines(cv.summary)]
    if cv.experience:
        result.append(_heading("Work experience"))
        for job in cv.experience:
            place = ", ".join(part for part in (job.company, job.location) if part)
            left = _joined([Span(job.title, bold=True), Span(place, italic=True)])
            dates = _period(job.start, job.end, job.current)
            result += [Row("entry", left, [Span(dates, italic=True)]), *_details(job.description)]
    if cv.projects:
        result.append(_heading("Projects"))
        for project in cv.projects:
            left = _joined([Span(project.name, bold=True), Span(project.technologies, italic=True)])
            links = _joined(_link(link, "Live demo") for link in project.links)
            result += [Row("entry", left, links), *_details(project.description)]
    if cv.skills:
        result.append(_heading("Technical skills" if cv.skill_groups else "Skills"))
        grouped = {skill.casefold() for group in cv.skill_groups for skill in group.skills}
        for group in cv.skill_groups:
            values = Span(", ".join(group.skills))
            result.append(Row("skills", [Span(group.name, bold=True)], [values]))
        others = ", ".join(skill for skill in cv.skills if skill.casefold() not in grouped)
        if others and cv.skill_groups:
            result.append(Row("skills", [Span("Other", bold=True)], [Span(others)]))
        elif others:
            result.append(Row("text", [Span(others)]))
    if cv.education:
        result.append(_heading("Education"))
        for study in cv.education:
            left = _joined([Span(study.qualification, bold=True), Span(study.grade, italic=True)])
            years = Span(_period(study.start, study.end), italic=True)
            result.append(Row("entry", left, [Span(study.score, bold=True)]))
            result.append(Row("second", [Span(study.institution)], [years]))
            result += _details(study.details)
    for title, names in (("Certifications", cv.certifications), ("Languages", cv.languages)):
        if names:
            result.append(_heading(title))
            if title == "Languages":
                result.append(Row("text", [Span(", ".join(names))]))
            else:
                result += [Row("bullet", [Span(item)]) for item in names]
    if cv.achievements:
        result.append(_heading("Achievements"))
        for won in cv.achievements:
            when = Span(_period(won.date, None), italic=True)
            result.append(Row("bullet", _rich(" ".join(won.text.split())), [when]))
    if cv.references:
        result.append(_heading("References"))
        people = []
        for person in cv.references:
            parts = [Span(person.name, bold=True), Span(person.role), Span(person.organisation)]
            if person.email:
                parts.append(Span(person.email, url=f"mailto:{person.email}"))
            parts.append(Span(person.phone))
            # One line each.
            shown = [part for part in parts if part.text]
            people.append([s for part in shown for s in (Span("\n"), part)][1:])
        for first in range(0, len(people), 2):
            pair = people[first : first + 2]
            result.append(Row("people", pair[0], pair[1] if len(pair) > 1 else []))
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
    """Places rows from top to bottom. `scale` makes everything a little smaller."""

    def __init__(self, scale: float) -> None:
        self.scale = scale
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

    def _story(self, spans: list[Span], size: float, align: str) -> Any:
        family = "cv" if _HAS_CALIBRI else "sans-serif"
        css = (
            f"{_FACE_CSS if _HAS_CALIBRI else ''}"
            f"body {{ font-family: {family}; font-size: {size}pt; line-height: {LINE_HEIGHT}; "
            f"text-align: {align}; margin: 0; }}\n"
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

    def add(self, row: Row, has_photo: bool) -> None:
        size, space = (value * self.scale for value in _LOOK[row.style])
        if self.y > TOP:
            self.y += space
        # Keep a heading together with what follows, and short rows in one piece.
        needed = {"heading": 62, "entry": 40, "people": 66}.get(row.style, 26) * self.scale
        if self.y + needed > self.page.y1 - BOTTOM:
            self._new_page()
        left, end = self.left, self.end
        if row.style == "rule":
            photo_end = TOP + PHOTO + 6 if has_photo else 0
            self.y = max(self.y, photo_end)
            self.rules.append((self.pages - 1, self.y, 1.2))
            self.y += 3
            return
        start = self.y
        if row.style in ("name", "headline", "contact"):
            # Centred on the page, and away from the photo.
            room = PHOTO + 8 if has_photo else 0
            self.y = self._draw(self._story(row.left, size, "center"), left + room, end - room)
        elif row.style == "skills":
            middle = left + SKILLS_COLUMN * self.scale
            label = self._draw(self._story(row.left, size, "left"), left, middle - 6)
            page = self.pages
            self.y = start
            values = self._draw(self._story(row.right, size, "justify"), middle, end)
            self.y = max(label, values) if self.pages == page else values
        elif row.style == "people":
            middle = (left + end) / 2 + 5
            first = self._draw(self._story(row.left, size, "left"), left, middle - 6)
            self.y = start
            if row.right:
                first = max(first, self._draw(self._story(row.right, size, "left"), middle, end))
            self.y = first
        else:
            if row.style == "bullet":
                self._draw(self._story([Span("•")], size, "left"), left + BULLET_COLUMN, end)
                self.y = start
                left += BULLET_TEXT
            width = self._width(row.right, size) if row.right else 0
            limit = end - min(width + 8, (end - left) / 2) if width else end
            justify = row.style in ("text", "bullet", "subject")
            bottom = start
            if row.left:
                story = self._story(row.left, size, "justify" if justify else "left")
                bottom = self._draw(story, left, limit)
            if row.right:
                self.y = start if bottom >= start else TOP
                side = max(end - width, limit)
                bottom = max(bottom, self._draw(self._story(row.right, size, "right"), side, end))
            self.y = bottom
        if row.style == "heading":
            self.rules.append((self.pages - 1, self.y - 1.2 * self.scale, 0.6))

    def finish(self, title: str, author: str, photo: bytes | None) -> Any:
        self.writer.end_page()
        self.writer.close()
        document = pymupdf.open(stream=self.buffer.getvalue(), filetype="pdf")
        for number, y, width in self.rules:
            line = (self.left, y), (self.end, y)
            document[number].draw_line(*line, width=width, color=(0, 0, 0))
        for number, place, url in self.links:
            link = {"kind": pymupdf.LINK_URI, "from": pymupdf.Rect(place), "uri": url}
            document[number].insert_link(link)
        if photo:
            area = pymupdf.Rect(self.end - PHOTO, TOP, self.end, TOP + PHOTO)
            document[0].insert_image(area, stream=photo)
        document.subset_fonts()  # Otherwise a Sinhala name adds megabytes.
        _usual_characters(document)
        document.set_metadata({"title": title, "author": author})
        return document


def _pdf_document(content: Content, title: str, photo: bytes | None) -> Any:
    """Only while holding the lock."""
    photo = photo if isinstance(content, ProfileData) and content.show_photo else None
    found = rows(content)

    def lay_out(scale: float) -> _Layout:
        layout = _Layout(scale)
        for row in found:
            layout.add(row, photo is not None)
        return layout

    best = lay_out(1)
    if 1 < best.pages < 4:
        # A CV that runs over by a few lines is made slightly smaller to save a page.
        for scale in (0.97, 0.94, 0.91):
            smaller = lay_out(scale)
            if smaller.pages < best.pages:
                best = smaller
                break
    return best.finish(title, content.full_name, photo)


def to_pdf(content: Content, title: str, photo: bytes | None = None) -> bytes:
    with pdf_lock, _pdf_document(content, title, photo) as document:
        return bytes(document.tobytes(garbage=3, deflate=True))


def preview(content: Content, photo: bytes | None = None) -> tuple[int, list[bytes]]:
    """The number of pages, and pictures of the first ones, taken from the PDF itself."""
    with pdf_lock, _pdf_document(content, "Preview", photo) as document:
        shown = range(min(document.page_count, MAX_PREVIEW_PAGES))
        pictures = [document[n].get_pixmap(dpi=PREVIEW_DPI).tobytes("png") for n in shown]
        return document.page_count, pictures


# Word

_WORD_STYLES: dict[Style, str] = {
    "name": "Title", "heading": "Heading 1", "entry": "Heading 2", "bullet": "List Bullet",
}  # fmt: skip


def _write(paragraph: Any, spans: list[Span], size: float) -> None:
    for span in spans:
        run = paragraph.add_run(span.text)
        run.bold, run.italic, run.font.size = span.bold, span.italic, Pt(size)
        if span.url:
            run.font.underline = True
            target = paragraph.part.relate_to(
                span.url, RELATIONSHIP_TYPE.HYPERLINK, is_external=True
            )
            link = OxmlElement("w:hyperlink")
            link.set(qn("r:id"), target)
            run._r.addprevious(link)
            link.append(run._r)


def _underline(paragraph: Any, eighths: int) -> None:
    """A line below the paragraph, across the page."""
    border = parse_xml(
        f'<w:pBdr {nsdecls("w")}><w:bottom w:val="single" w:sz="{eighths}" w:space="1" '
        'w:color="000000"/></w:pBdr>'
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
    for row in rows(content):
        size, space = _LOOK[row.style]
        if row.style == "rule":
            _underline(paragraph, 10)
            continue
        if row.style == "people":
            table = document.add_table(1, 2)
            for cell, spans in zip(table.rows[0].cells, (row.left, row.right), strict=True):
                people: Any = cell.paragraphs[0]
                people.paragraph_format.space_before = Pt(space)
                people.paragraph_format.space_after = Pt(0)
                _write(people, spans, size)
            continue
        paragraph = document.add_paragraph(style=_WORD_STYLES.get(row.style, "Normal"))
        look = paragraph.paragraph_format
        look.space_before, look.space_after, look.line_spacing = Pt(space), Pt(0), 1.05
        if row.style in ("name", "headline", "contact"):
            paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
            if row.style == "name" and has_photo and photo:
                _place_photo(paragraph, photo)
        elif row.style in ("text", "subject", "bullet") and not row.right:
            paragraph.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        if row.style == "bullet":
            look.left_indent, look.first_line_indent = Pt(BULLET_TEXT), Pt(-10)
        if row.style in ("heading", "entry"):
            look.keep_with_next = True
        _write(paragraph, row.left, size)
        if row.style == "skills":
            look.left_indent = Pt(SKILLS_COLUMN)
            look.first_line_indent = Pt(-SKILLS_COLUMN)
            look.tab_stops.add_tab_stop(Pt(SKILLS_COLUMN))
        elif row.right:
            look.tab_stops.add_tab_stop(Pt(width), WD_TAB_ALIGNMENT.RIGHT)
        if row.right:
            _write(paragraph, [Span("\t"), *row.right], size)
        if row.style == "heading":
            _underline(paragraph, 5)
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
