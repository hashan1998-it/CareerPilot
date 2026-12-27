"""One reader per approved source. Each turns a public feed into JobRecords.

A reader raises FetchError when a reply is unusable and skips single damaged entries.
`complete` readers return every open vacancy, so a missing one has probably closed; the others
return only the newest vacancies, so a missing one says nothing.
"""

import html
import json
import logging
import re
import xml.etree.ElementTree as ET
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from typing import Any

from careerpilot.discovery.fetch import Fetcher, FetchError, NotFoundError, parse_error
from careerpilot.discovery.records import (
    SRI_LANKA,
    JobRecord,
    employment_type,
    html_to_text,
    line,
    split_location,
    web_url,
)

log = logging.getLogger(__name__)
CONTENT = "{http://purl.org/rss/1.0/modules/content/}encoded"
CREATOR = "{http://purl.org/dc/elements/1.1/}creator"
PAGE_SIZE = 100
MAX_PAGES = 10
MAX_DETAILS = 60  # Per check. The rest follow at the next one.

Reader = Callable[[Fetcher, str, frozenset[str]], Iterator[JobRecord]]


@dataclass(frozen=True)
class Adapter:
    read: Reader
    complete: bool = False


def _each[T](items: Iterable[T], build: Callable[[T], JobRecord | None]) -> Iterator[JobRecord]:
    """Skip damaged entries, but report a changed format instead of an empty result."""
    good = bad = 0
    for item in items:
        try:
            record = build(item)
        except (KeyError, TypeError, ValueError, AttributeError, OverflowError):
            bad += 1
            continue
        good += 1
        if record:
            yield record
    if bad:
        log.warning("Skipped %d damaged entries", bad)
    if bad and not good:
        raise parse_error()


def _json(data: bytes) -> Any:
    try:
        return json.loads(data)
    except (ValueError, RecursionError):
        raise parse_error() from None


def _rss_items(data: bytes) -> list[ET.Element]:
    if b"<!DOCTYPE" in data[:2000].upper() or b"<!ENTITY" in data.upper():
        raise parse_error()  # Feeds never need these, and they can be used for attacks.
    try:
        items = ET.fromstring(data).findall("./channel/item")  # noqa: S314
    except ET.ParseError:
        raise parse_error() from None
    if not items:
        raise FetchError("The feed was empty.")
    return items


def _required(value: str | None) -> str:
    if not value:
        raise ValueError("missing")
    return value


def _rss_date(value: str | None) -> datetime | None:
    try:
        date = parsedate_to_datetime(value) if value else None
    except ValueError:
        return None
    return date.replace(tzinfo=date.tzinfo or UTC) if date else None


def _iso_date(value: Any) -> datetime | None:
    try:
        date = datetime.fromisoformat(value) if value else None
    except (TypeError, ValueError):
        return None
    return date.replace(tzinfo=date.tzinfo or UTC) if date else None


def itpro(fetch: Fetcher, _board: str, _known: frozenset[str]) -> Iterator[JobRecord]:
    def build(item: ET.Element) -> JobRecord:
        url = _required(web_url(item.findtext("link")))
        company = line(item.findtext(CREATOR), 200)
        title = _required(line(item.findtext("title")))
        if company:
            title = title.removesuffix(f" at {company}")
        place = (line(item.findtext("description")) or "").removeprefix("Location:").strip()
        remote = place.casefold() == "remote"
        content = item.findtext(CONTENT) or ""
        kind = re.search(r"Job Type:</strong>([^<]*)", content)
        # The advert text starts after the source's own heading and ends before its link.
        body = content.partition("Description:</strong>")[2] or content
        body = re.sub(r"<a [^>]*>Apply for this job</a>\s*$", "", body)
        return JobRecord(
            title=title,
            external_id=_required(re.search(r"/job/(\d+)", url)[1]),  # type: ignore[index]
            url=url,
            company=company,
            description=html_to_text(body),
            country=SRI_LANKA,  # The feed describes itself as "Latest IT jobs in Sri Lanka".
            city=None if remote else place or None,
            location_text=place or None,
            work_mode="remote" if remote else "unknown",
            employment_type=employment_type(kind[1]) if kind else None,
            published_at=_rss_date(item.findtext("pubDate")),
        )

    yield from _each(_rss_items(fetch.get("https://itpro.lk/rss/all/")), build)


def _countries(text: str | None) -> tuple[str, ...] | None:
    """'(flag) Canada, (flag) Bolivia (Plurinational State of), and (flag) Peru' as names.

    We Work Remotely labels jobs "Anywhere in the World" even when this list is short.
    """
    parts = re.split(r",\s*(?:and\s+)?(?=[^\w\s])|\s+and\s+(?=[^\w\s])", text or "")
    names = (re.sub(r"^[^\w]+", "", part).strip()[:100] for part in parts)
    return tuple(name for name in names if name) or None


def weworkremotely(fetch: Fetcher, _board: str, _known: frozenset[str]) -> Iterator[JobRecord]:
    def build(item: ET.Element) -> JobRecord:
        heading = _required(line(item.findtext("title")))
        company, separator, title = heading.partition(": ")
        return JobRecord(
            title=title if separator else heading,
            external_id=_required(item.findtext("guid")),
            url=_required(web_url(item.findtext("link"))),
            company=company if separator else None,
            description=html_to_text(item.findtext("description") or ""),
            location_text=line(item.findtext("region")),
            allowed_countries=_countries(item.findtext("country")),
            work_mode="remote",
            employment_type=employment_type(item.findtext("type")),
            published_at=_rss_date(item.findtext("pubDate")),
            expires_at=_rss_date(item.findtext("expires_at")),
        )

    yield from _each(_rss_items(fetch.get("https://weworkremotely.com/remote-jobs.rss")), build)


def _repair(text: Any) -> str:
    """Remote OK sends some UTF-8 text decoded as Latin-1, such as 'hasnâ\\x80\\x99t'."""
    if not isinstance(text, str):
        return ""
    return re.sub(
        r"[\xc2-\xf4][\x80-\xbf]{1,3}",
        lambda m: m[0].encode("latin-1").decode("utf-8", "replace"),
        text,
    )


def remoteok(fetch: Fetcher, _board: str, _known: frozenset[str]) -> Iterator[JobRecord]:
    def build(job: dict[str, Any]) -> JobRecord:
        low, high = (int(job.get(key) or 0) or None for key in ("salary_min", "salary_max"))
        return JobRecord(
            title=_required(line(_repair(job["position"]))),
            external_id=str(job["id"]),
            url=_required(web_url(job["url"])),
            company=line(_repair(job.get("company")), 200),
            description=html_to_text(_repair(job.get("description"))),
            location_text=line(_repair(job.get("location"))),
            work_mode="remote",
            salary={"min": low, "max": high, "currency": None, "period": None}
            if low or high
            else None,
            published_at=_iso_date(job.get("date")),
        )

    reply = _json(fetch.get("https://remoteok.com/api"))
    if not isinstance(reply, list):
        raise parse_error()
    jobs = [entry for entry in reply if isinstance(entry, dict) and "legal" not in entry]
    if not jobs:
        raise FetchError("The feed was empty.")
    yield from _each(jobs, build)


def lever(fetch: Fetcher, board: str, _known: frozenset[str]) -> Iterator[JobRecord]:
    modes = {"onsite": "onsite", "on-site": "onsite", "hybrid": "hybrid", "remote": "remote"}

    def build(job: dict[str, Any]) -> JobRecord | None:
        categories = job.get("categories") or {}
        place = line(categories.get("location"))
        country, city = split_location(place)
        if job.get("country") == "LK":
            country = SRI_LANKA
            # "Colombo" alone is a city; "Sri Lanka" and "Remote" are not.
            if not city and place and "," not in place:
                city = place if place.casefold() not in {"sri lanka", "remote"} else None
        if not country:
            return None
        lists = "".join(
            f"<h3>{part.get('text', '')}</h3><ul>{part.get('content', '')}</ul>"
            for part in job.get("lists") or []
        )
        body = f"{job.get('description') or ''}{lists}{job.get('additional') or ''}"
        created = job.get("createdAt")
        return JobRecord(
            title=_required(line(job["text"])),
            external_id=_required(job["id"]),
            url=_required(web_url(job["hostedUrl"])),
            description=html_to_text(body),
            country=country,
            city=city,
            location_text=place,
            work_mode=modes.get(str(job.get("workplaceType")).casefold(), "unknown"),
            employment_type=employment_type(categories.get("commitment")),
            published_at=datetime.fromtimestamp(created / 1000, UTC) if created else None,
        )

    for page in range(MAX_PAGES):
        params: dict[str, str | int] = {
            "mode": "json",
            "skip": page * PAGE_SIZE,
            "limit": PAGE_SIZE,
        }
        jobs = _json(fetch.get(f"https://api.lever.co/v0/postings/{board}", params))
        if not isinstance(jobs, list):
            raise parse_error()
        yield from _each(jobs, build)
        if len(jobs) < PAGE_SIZE:
            return
    raise FetchError("The employer lists more jobs than can be read.")


def greenhouse(fetch: Fetcher, board: str, _known: frozenset[str]) -> Iterator[JobRecord]:
    def build(job: dict[str, Any]) -> JobRecord | None:
        place = line((job.get("location") or {}).get("name"))
        country, city = split_location(place)
        if not country:
            return None
        title = _required(line(job["title"]))
        return JobRecord(
            title=title,
            external_id=str(job["id"]),
            url=_required(web_url(job["absolute_url"])),
            description=html_to_text(html.unescape(job.get("content") or "")),  # Escaped twice.
            country=country,
            city=city,
            location_text=place,
            # Greenhouse has no such field, but employers write "(Remote)" in the title.
            work_mode="remote" if re.search(r"\(remote\b", title, re.I) else "unknown",
            published_at=_iso_date(job.get("first_published")),
            expires_at=_iso_date(job.get("application_deadline")),
        )

    url = f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs"
    reply = _json(fetch.get(url, {"content": "true"}))
    if not isinstance(reply, dict) or not isinstance(reply.get("jobs"), list):
        raise parse_error()
    yield from _each(reply["jobs"], build)


def smartrecruiters(fetch: Fetcher, board: str, known: frozenset[str]) -> Iterator[JobRecord]:
    url = f"https://api.smartrecruiters.com/v1/companies/{board}/postings"

    def listed(job: dict[str, Any]) -> JobRecord:
        place = job.get("location") or {}
        # Both flags are also false when the employer did not fill them in, so that is unknown.
        mode = "remote" if place.get("remote") else "hybrid" if place.get("hybrid") else "unknown"
        return JobRecord(
            title=_required(line(job["name"])),
            external_id=_required(str(job["id"])),
            country=SRI_LANKA,  # The request asks for Sri Lanka only.
            city=line(place.get("city"), 100),
            location_text=line(place.get("fullLocation")),
            work_mode=mode,
            employment_type=employment_type((job.get("typeOfEmployment") or {}).get("label")),
            published_at=_iso_date(job.get("releasedDate")),
            seen_only=str(job["id"]) in known,
        )

    def detailed(job: dict[str, Any]) -> JobRecord:
        sections = (job.get("jobAd") or {}).get("sections") or {}
        order = ("jobDescription", "qualifications", "additionalInformation", "companyDescription")
        body = "".join(
            f"<h3>{section.get('title') or ''}</h3>{section['text']}"
            for section in (sections.get(name) or {} for name in order)
            if section.get("text")
        )
        return JobRecord(
            **{
                **vars(listed(job)),
                "url": _required(web_url(job["postingUrl"])),
                "description": html_to_text(body),
            }
        )

    details = 0
    for page in range(MAX_PAGES):
        params: dict[str, str | int] = {
            "country": "lk",
            "limit": PAGE_SIZE,
            "offset": page * PAGE_SIZE,
        }
        reply = _json(fetch.get(url, params))
        if not isinstance(reply, dict) or not isinstance(reply.get("content"), list):
            raise parse_error()
        for record in _each(reply["content"], listed):
            if record.seen_only:
                yield record
                continue
            if details >= MAX_DETAILS:
                continue
            details += 1
            if not re.fullmatch(r"[\w-]+", record.external_id or ""):
                continue
            try:
                job = _json(fetch.get(f"{url}/{record.external_id}"))
            except NotFoundError:
                continue  # Closed since the list was made.
            yield from _each([job], detailed)
        if (page + 1) * PAGE_SIZE >= int(reply.get("totalFound") or 0):
            return
    raise FetchError("The employer lists more jobs than can be read.")


ADAPTERS = {
    "itpro": Adapter(itpro),
    "remoteok": Adapter(remoteok),
    "weworkremotely": Adapter(weworkremotely),
    "lever": Adapter(lever, complete=True),
    "greenhouse": Adapter(greenhouse, complete=True),
    "smartrecruiters": Adapter(smartrecruiters, complete=True),
}
