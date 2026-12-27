"""One vacancy as a source describes it, and the text clean-up shared by all sources."""

import hashlib
import html
import json
import re
from dataclasses import dataclass, replace
from datetime import datetime
from html.parser import HTMLParser
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

SRI_LANKA = "Sri Lanka"
MAX_DESCRIPTION = 50_000


@dataclass(frozen=True)
class JobRecord:
    """Unknown values stay None (or "unknown"); they are never guessed."""

    title: str
    external_id: str | None = None
    url: str | None = None
    company: str | None = None
    description: str | None = None
    country: str | None = None
    city: str | None = None
    location_text: str | None = None
    work_mode: str = "unknown"
    employment_type: str | None = None
    salary: dict[str, Any] | None = None
    published_at: datetime | None = None
    expires_at: datetime | None = None
    seen_only: bool = False  # Already stored; the source did not send the details again.

    def with_company(self, name: str) -> "JobRecord":
        return replace(self, company=name)

    @property
    def content_hash(self) -> str:
        parts = (
            self.title, self.company, self.description, self.country, self.city,
            self.location_text, self.work_mode, self.employment_type, self.salary,
            self.published_at, self.expires_at,
        )  # fmt: skip
        return hashlib.sha256(json.dumps(parts, default=str).encode()).hexdigest()


class _Text(HTMLParser):
    BLOCKS = frozenset(
        [
            "p",
            "div",
            "ul",
            "ol",
            "li",
            "br",
            "h1",
            "h2",
            "h3",
            "h4",
            "h5",
            "h6",
            "tr",
            "table",
            "section",
            "article",
            "header",
            "footer",
            "hr",
        ]
    )
    HIDDEN = frozenset({"script", "style", "template", "noscript"})

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.hidden = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in self.HIDDEN:
            self.hidden += 1
        elif tag in self.BLOCKS:
            self.parts.append("\n• " if tag == "li" else "\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in self.HIDDEN:
            self.hidden = max(0, self.hidden - 1)
        elif tag in self.BLOCKS and tag not in {"li", "br"}:
            self.parts.append("\n\n" if tag in {"p", "ul", "ol"} or tag[0] == "h" else "\n")

    def handle_data(self, data: str) -> None:
        if not self.hidden:
            self.parts.append(re.sub(r"\s+", " ", data))


def html_to_text(markup: str) -> str | None:
    """Plain text only: no markup from a job site is ever stored or shown as HTML."""
    parser = _Text()
    parser.feed(markup)
    parser.close()
    return tidy("".join(parser.parts))


def tidy(text: str) -> str | None:
    text = "".join(c for c in text.replace("\xa0", " ") if c == "\n" or c >= " ")
    text = re.sub(r"[ \t]*\n[ \t]*", "\n", text)
    text = re.sub(r"•\s*\n+(?=\S)", "• ", text)  # <li><p>text</p></li>
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    text = re.sub(r"(?m)^(• .*)\n\n(?=• )", r"\1\n", text)
    return text[:MAX_DESCRIPTION] or None


def line(text: Any, limit: int = 300) -> str | None:
    """A single-line value such as a title."""
    if not isinstance(text, str):
        return None
    return re.sub(r"\s+", " ", html.unescape(text)).strip()[:limit] or None


def web_url(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    try:
        parts = urlsplit(value.strip())
        valid = parts.scheme.lower() in {"http", "https"} and bool(parts.hostname)
    except ValueError:
        return None
    return value.strip() if valid and len(value) <= 2000 and not re.search(r"\s", value) else None


TRACKING = re.compile(
    r"^(utm_.*|ref|refid|referrer|src|source|gh_src|lever-source|trk|trackingid|fbclid|gclid)$",
    re.I,
)


def normalize_url(url: str) -> str:
    """The same address written differently, or with tracking codes, compares as equal."""
    parts = urlsplit(url)
    host = (parts.hostname or "").removeprefix("www.")
    query = sorted((k, v) for k, v in parse_qsl(parts.query) if not TRACKING.match(k))
    return urlunsplit(("https", host, parts.path.rstrip("/"), urlencode(query), ""))


EMPLOYMENT = {
    "full-time": "Full-time",
    "fulltime": "Full-time",
    "part-time": "Part-time",
    "parttime": "Part-time",
    "contract": "Contract",
    "contractor": "Contract",
    "internship": "Internship",
    "intern": "Internship",
    "freelance": "Freelance",
    "temporary": "Temporary",
}


def employment_type(value: Any) -> str | None:
    text = line(value, 60)
    return EMPLOYMENT.get(text.casefold().replace(" ", "-"), text) if text else None


def split_location(text: str | None) -> tuple[str | None, str | None]:
    """(country, city) when the text clearly names Sri Lanka; otherwise unknown."""
    if not text or SRI_LANKA.casefold() not in text.casefold():
        return None, None
    first = text.split(",")[0].strip()
    is_place = "," in text and SRI_LANKA.casefold() not in first.casefold()
    return SRI_LANKA, first if is_place and first.casefold() not in {"remote", "any"} else None
