"""PDF and Word files. Both are made from the same list of pieces, so they say the same."""

import io
import re
import unicodedata
from dataclasses import dataclass
from html import escape
from typing import Any, Literal

import docx
import pymupdf
from docx.oxml.ns import qn
from docx.shared import Cm, Pt

from careerpilot.documents.content import Content, Letter
from careerpilot.profile.extract import pdf_lock
from careerpilot.profile.schema import ProfileData

Style = Literal[
    "name", "contact", "heading", "entry", "dates", "text", "bullet", "spaced", "subject"
]  # fmt: skip
FileFormat = Literal["pdf", "docx"]
PREVIEW_DPI = 110
MAX_PREVIEW_PAGES = 10
_NOT_IN_XML = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]")
_BULLET = re.compile(r"^\s*(?:[•●▪◦‣·*–—-])\s+")  # noqa: RUF001
_MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


@dataclass(frozen=True)
class Piece:
    style: Style
    text: str


def lines(text: str) -> list[str]:
    """The lines of a description, without bullet marks and empty lines."""
    found = (_BULLET.sub("", line).strip() for line in text.splitlines())
    return [line for line in found if line]


def _month(value: str) -> str:
    year, _, month = value.partition("-")
    return f"{_MONTHS[int(month) - 1]} {year}" if month else year


def _period(start: str | None, end: str | None, current: bool = False) -> str:
    dates = [_month(start) if start else "", "Present" if current else _month(end) if end else ""]
    if current and not start:
        return "Current"
    return " to ".join(part for part in dates if part)


def pieces(content: Content) -> list[Piece]:
    found = _letter(content) if isinstance(content, Letter) else _cv(content)
    cleaned = (Piece(piece.style, _NOT_IN_XML.sub("", piece.text).strip()) for piece in found)
    return [piece for piece in cleaned if piece.text]


def _contact(content: Content, separator: str) -> str:
    return separator.join(p for p in (content.email, content.phone, content.location) if p)


def _details(text: str) -> list[Piece]:
    """One line is a paragraph. Several are a list."""
    found = lines(text)
    is_list = len(found) > 1 or bool(_BULLET.match(text))
    return [Piece("bullet" if is_list else "text", line) for line in found]


def _cv(cv: ProfileData) -> list[Piece]:
    result = [Piece("name", cv.full_name), Piece("contact", _contact(cv, " | "))]
    result += [Piece("contact", link) for link in cv.links]
    if cv.summary:
        result.append(Piece("heading", "Summary"))
        result += [Piece("text", line) for line in lines(cv.summary)]
    if cv.skills:
        result += [Piece("heading", "Skills"), Piece("text", ", ".join(cv.skills))]
    if cv.experience:
        result.append(Piece("heading", "Experience"))
        for job in cv.experience:
            result.append(Piece("entry", ", ".join(p for p in (job.title, job.company) if p)))
            dates = _period(job.start, job.end, job.current)
            result.append(Piece("dates", " | ".join(p for p in (dates, job.location) if p)))
            result += _details(job.description)
    if cv.education:
        result.append(Piece("heading", "Education"))
        for study in cv.education:
            name = ", ".join(p for p in (study.qualification, study.institution) if p)
            result += [Piece("entry", name), Piece("dates", _period(study.start, study.end))]
            result += _details(study.details)
    if cv.certifications:
        result.append(Piece("heading", "Certifications"))
        result += [Piece("bullet", name) for name in cv.certifications]
    if cv.languages:
        result += [Piece("heading", "Languages"), Piece("text", ", ".join(cv.languages))]
    return result


def _letter(letter: Letter) -> list[Piece]:
    paragraphs = re.split(r"\n\s*\n", letter.body)
    return [
        Piece("name", letter.full_name),
        Piece("contact", _contact(letter, " | ")),
        Piece("spaced", letter.date),
        Piece("spaced", letter.recipient),
        Piece("text", letter.greeting),
        Piece("subject", letter.subject),
        *(Piece("text", " ".join(paragraph.split())) for paragraph in paragraphs),
        Piece("spaced", letter.closing),
        Piece("spaced", letter.full_name),
    ]


# PDF

_TAGS: dict[Style, str] = {
    "name": "h1", "contact": "p", "heading": "h2", "entry": "h3", "dates": "p", "text": "p",
    "bullet": "li", "spaced": "p", "subject": "h3",
}  # fmt: skip
# The font draws "fi" as one character, which software that reads CVs can get wrong: "Certi?cate".
_JOINED = re.compile(r"f(?=[fil])")
_CSS = """
body { font-family: sans-serif; font-size: 10.5pt; line-height: 1.35; }
h1 { font-size: 20pt; margin: 0 0 4pt 0; }
h2 { font-size: 12.5pt; margin: 13pt 0 5pt 0; border-bottom: 1px solid #888888; }
h3 { font-size: 10.5pt; margin: 7pt 0 1pt 0; }
p { margin: 0 0 7pt 0; }
h3.subject { margin: 4pt 0 8pt 0; }
p.spaced { margin: 14pt 0 10pt 0; }
p.contact { margin: 0 0 2pt 0; color: #333333; }
p.dates { margin: 0 0 3pt 0; color: #444444; }
ul { margin: 0 0 6pt 0; padding: 0 0 0 14pt; }
li { margin: 0 0 2pt 0; }
"""


def _html(content: Content) -> str:
    parts = []
    in_list = False
    for piece in pieces(content):
        if (piece.style == "bullet") != in_list:
            in_list = not in_list
            parts.append("<ul>" if in_list else "</ul>")
        tag = _TAGS[piece.style]
        # Everything is escaped: it is text, never markup.
        text = _JOINED.sub("f<span></span>", escape(piece.text))
        parts.append(f'<{tag} class="{piece.style}">{text}</{tag}>')
    return f"<body>{''.join(parts)}{'</ul>' if in_list else ''}</body>"


def _pdf_document(content: Content, title: str) -> Any:
    """Only while holding the lock."""
    page = pymupdf.paper_rect("a4")
    inside = pymupdf.Rect(page.x0 + 54, page.y0 + 50, page.x1 - 54, page.y1 - 50)
    buffer = io.BytesIO()
    writer = pymupdf.DocumentWriter(buffer)
    story = pymupdf.Story(_html(content), user_css=_CSS)
    more = 1
    while more:
        device = writer.begin_page(page)
        more, _ = story.place(inside)
        story.draw(device)
        writer.end_page()
    writer.close()
    document = pymupdf.open(stream=buffer.getvalue(), filetype="pdf")
    document.subset_fonts()  # Otherwise a Sinhala name adds megabytes.
    document.set_metadata({"title": title, "author": content.full_name})
    return document


def to_pdf(content: Content, title: str) -> bytes:
    with pdf_lock, _pdf_document(content, title) as document:
        return bytes(document.tobytes(garbage=3, deflate=True))


def preview(content: Content) -> tuple[int, list[bytes]]:
    """The number of pages, and pictures of the first ones, taken from the PDF itself."""
    with pdf_lock, _pdf_document(content, "Preview") as document:
        shown = range(min(document.page_count, MAX_PREVIEW_PAGES))
        pictures = [document[n].get_pixmap(dpi=PREVIEW_DPI).tobytes("png") for n in shown]
        return document.page_count, pictures


# Word


def to_docx(content: Content, title: str) -> bytes:
    document = docx.Document()
    section = document.sections[0]
    section.page_width, section.page_height = Cm(21), Cm(29.7)
    section.left_margin = section.right_margin = Cm(1.9)
    section.top_margin = section.bottom_margin = Cm(1.8)
    sizes = {"Normal": 10.5, "Title": 20, "Heading 1": 12.5, "Heading 2": 10.5}
    for name, size in sizes.items():
        style: Any = document.styles[name]
        style.font.name = "Calibri"
        style.font.size = Pt(size)
        # The theme's own font would otherwise win for headings.
        fonts = style.element.get_or_add_rPr().get_or_add_rFonts()
        for theme in ("asciiTheme", "hAnsiTheme", "eastAsiaTheme", "cstheme"):
            fonts.attrib.pop(qn(f"w:{theme}"), None)
        style.paragraph_format.space_after = Pt(6 if name == "Normal" else 2)
    names: dict[Style, str] = {
        "name": "Title", "heading": "Heading 1", "entry": "Heading 2", "bullet": "List Bullet",
        "subject": "Heading 2",
    }  # fmt: skip
    for piece in pieces(content):
        paragraph = document.add_paragraph(piece.text, names.get(piece.style, "Normal"))
        if piece.style in ("contact", "dates", "bullet"):
            paragraph.paragraph_format.space_after = Pt(2)
        if piece.style == "spaced":
            paragraph.paragraph_format.space_before = Pt(12)
        if piece.style in ("entry", "dates"):
            paragraph.paragraph_format.keep_with_next = True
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
