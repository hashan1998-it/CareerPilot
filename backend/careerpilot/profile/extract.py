"""Turns an uploaded PDF or DOCX into plain text. The file is never stored or executed."""

import io
import re
import threading
import zipfile
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any, NamedTuple

import docx
import pymupdf
from docx.oxml.ns import qn

from careerpilot.errors import AppError

MAX_FILE_BYTES = 10 * 1024 * 1024
MAX_UNPACKED_BYTES = 60 * 1024 * 1024
MAX_PAGES = 30
MAX_CHARACTERS = 200_000
MIN_LETTERS = 40  # Fewer than this on all pages means there is no real text layer.
BULLET = "• "
# Letters that a font joins, such as "fi", are read as separate letters.
_FLAGS = pymupdf.TEXTFLAGS_BLOCKS & ~pymupdf.TEXT_PRESERVE_LIGATURES

# MuPDF is not thread-safe, and requests run in a thread pool.
pdf_lock = threading.Lock()
pymupdf.TOOLS.mupdf_display_errors(False)
pymupdf.TOOLS.mupdf_display_warnings(False)


class BoldLine(NamedTuple):
    """A printed line with bold words."""

    text: str
    words: list[str]
    before: str  # The printed line above it, to tell equal lines apart.


@dataclass
class Extracted:
    text: str
    warnings: list[str] = field(default_factory=list)
    bold: list[BoldLine] = field(default_factory=list)
    photo: bytes | None = None


def unsupported(message: str) -> AppError:
    return AppError(422, "unsupported_document", message)


def extract_text(data: bytes) -> Extracted:
    """Detect the type from the content; file names and declared types are not trusted."""
    if data[:1024].lstrip().startswith(b"%PDF-"):
        result = _from_pdf(data)
    elif data.startswith(b"PK\x03\x04"):
        result = _from_docx(data)
    elif data.startswith(b"\xd0\xcf\x11\xe0"):
        raise unsupported(
            "This is an older .doc file or a password-protected Word file. "
            "Open it in Word, remove any password and save it as .docx."
        )
    else:
        raise unsupported("Choose a PDF or Word (.docx) file.")
    if len(result.text) > MAX_CHARACTERS:
        raise unsupported("This document is too long to be a CV.")
    return result


def _letters(text: str) -> int:
    return sum(character.isalpha() for character in text)


def _from_pdf(data: bytes) -> Extracted:
    with pdf_lock:
        try:
            document = pymupdf.open(stream=data, filetype="pdf")
        except Exception as exc:
            raise unsupported("This PDF is damaged and cannot be read.") from exc
        with document:
            if document.needs_pass:
                raise unsupported("This PDF has a password. Save a copy without one and try again.")
            if document.page_count > MAX_PAGES:
                raise unsupported(f"This PDF has more than {MAX_PAGES} pages.")
            try:
                numbers = range(document.page_count)
                pages = [_page_text(document[number]) for number in numbers]
                bold = [line for number in numbers for line in _bold(document[number])]
                photo = _photo(document) if document.page_count else None
            except Exception as exc:
                raise unsupported("This PDF is damaged and cannot be read.") from exc
    if _letters("".join(pages)) < MIN_LETTERS:
        raise unsupported(
            "This PDF has no readable text. It is probably a scan or a picture. "
            "Use a Word file or a PDF exported from Word, or enter your details by hand."
        )
    warnings = []
    empty = [str(number) for number, text in enumerate(pages, 1) if _letters(text) == 0]
    if empty:
        warnings.append(f"No readable text on page {', '.join(empty)}. It may be a picture.")
    return Extracted("\n\n".join(pages), warnings, bold, photo)


def _page_text(page: Any) -> str:
    """Text blocks separated by blank lines, which mark likely paragraph breaks."""
    links = [
        link for link in page.get_links() if re.match(r"https?://\S{4,400}$", link.get("uri", ""))
    ]
    links.sort(key=lambda link: (link["from"].y0, link["from"].x0))
    texts = []
    for block in page.get_text("blocks", flags=_FLAGS):
        text = block[4].strip()
        if block[6] != 0 or not text:
            continue
        done = 0
        for link in links:
            area = link["from"]
            middle = pymupdf.Point((area.x0 + area.x1) / 2, (area.y0 + area.y1) / 2)
            if not pymupdf.Rect(block[:4]).contains(middle):
                continue
            # "GitHub" in blue says nothing without the address behind it.
            words = page.get_text("words", clip=(area.x0, area.y0 + 1, area.x1, area.y1 - 1))
            label = " ".join(word[4] for word in words).strip(" |,")
            found = text.find(label, done) if label and "." not in label else -1
            if found >= 0:
                text = f"{text[:found]}{link['uri']}{text[found + len(label) :]}"
                done = found + len(link["uri"])
        texts.append(text)
    return "\n\n".join(texts)


def _bold(page: Any) -> list[BoldLine]:
    result = []
    before = ""
    for block in page.get_text("dict", flags=_FLAGS)["blocks"]:
        for line in block.get("lines", []):
            text, words = "", [""]
            for span in line["spans"]:
                text += span["text"]
                if span["flags"] & pymupdf.TEXT_FONT_BOLD:
                    words[-1] += span["text"]
                elif words[-1]:
                    words.append("")
            found = [" ".join(word.split()) for word in words if word.strip()]
            text = " ".join(text.split())
            if found:
                result.append(BoldLine(text, found, before))
            before = text or before
    return result


def _photo(document: Any) -> bytes | None:
    """A roughly square picture of the size of a portrait on the first page."""
    for image in document[0].get_images(full=True):
        width, height = image[2], image[3]
        if min(width, height) < 100 or not 0.7 <= width / height <= 1.4:
            continue
        for area in document[0].get_image_rects(image[0]):
            if 40 <= area.width <= 220:
                return bytes(document.extract_image(image[0])["image"])
    return None


def _from_docx(data: bytes) -> Extracted:
    broken = "This Word file is damaged or is not a .docx document."
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            unpacked = sum(entry.file_size for entry in archive.infolist())
            is_word = "word/document.xml" in archive.namelist()
    except zipfile.BadZipFile as exc:
        raise unsupported(broken) from exc
    if not is_word:
        raise unsupported("Choose a PDF or Word (.docx) file.")
    if unpacked > MAX_UNPACKED_BYTES:
        raise unsupported("This Word file is too large when unpacked.")
    try:
        document = docx.Document(io.BytesIO(data))
        # Contact details are often in the page header. Linked headers repeat the previous one.
        headers = [s.header for s in document.sections if not s.header.is_linked_to_previous]
        parts = [header._element for header in headers] + [document.element.body]
        text = "\n".join(line for part in parts for line in _paragraphs(part))
    except Exception as exc:
        raise unsupported(broken) from exc
    if _letters(text) < MIN_LETTERS:
        raise unsupported("This Word file has almost no text. It may contain only pictures.")
    return Extracted(text)


def _paragraphs(root: Any) -> Iterator[str]:
    """Every paragraph in document order, including those in tables and text boxes."""
    paragraph, fallback = (
        qn("w:p"),
        "{http://schemas.openxmlformats.org/markup-compatibility/2006}Fallback",
    )
    for element in root.iter(paragraph):
        if any(parent.tag == fallback for parent in element.iterancestors()):
            continue  # Word stores text boxes twice for old versions.
        pieces = []
        for node in element.iter(qn("w:t"), qn("w:tab"), qn("w:br"), qn("w:cr")):
            if next(node.iterancestors(paragraph)) is not element:
                continue  # Belongs to a text box inside this paragraph; it gets its own turn.
            if node.tag == qn("w:t"):
                pieces.append(node.text or "")
            elif node.tag == qn("w:tab"):
                pieces.append("\t")
            else:
                pieces.append("\n")
        text = "".join(pieces)
        is_list = element.find(f"{qn('w:pPr')}/{qn('w:numPr')}") is not None
        style = element.find(f"{qn('w:pPr')}/{qn('w:pStyle')}")
        if style is not None and style.get(qn("w:val"), "").startswith("List"):
            is_list = True
        yield BULLET + text if is_list and text.strip() else text
