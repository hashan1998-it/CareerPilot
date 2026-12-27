"""Stores vacancies. Repeated checks update a job instead of adding it again."""

import re
from datetime import datetime
from typing import Literal

from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from careerpilot.discovery.catalogue import info
from careerpilot.discovery.records import JobRecord, normalize_url
from careerpilot.models import Company, Job, JobSource, Match, Source, utcnow

MISSED_CHECKS = 2  # One missing answer can be a glitch at the source.
FIELDS = (
    "title", "description", "country", "city", "location_text", "allowed_countries",
    "work_mode", "employment_type", "salary", "published_at", "expires_at",
)  # fmt: skip
SUFFIXES = re.compile(
    r"\b(pvt|private|pte|pty|ltd|limited|plc|inc|incorporated|llc|llp|gmbh|co|corp|corporation)\b"
)


def _key(text: str | None) -> str:
    return " ".join(re.findall(r"[^\W_]+(?:[+#]+)?", (text or "").casefold()))


def company_key(name: str | None) -> str:
    key = _key(name)
    return " ".join(SUFFIXES.sub(" ", key).split()) or key


def _region(text: str | None) -> str:
    words = _key(text).removesuffix(" only")
    words = {"usa": "us", "u s": "us", "united states": "us"}.get(words, words)
    return "" if words in {"worldwide", "anywhere", "anywhere in the world"} else words


def _same_place(job: Job, record: JobRecord) -> bool:
    if job.country != record.country:
        return False
    if job.country is None:  # Remote roles for different regions are different vacancies.
        return _region(job.location_text) == _region(record.location_text)
    return not job.city or not record.city or _key(job.city) == _key(record.city)


def _find_duplicate(
    session: Session, source_id: int, record: JobRecord, company: Company | None
) -> Job | None:
    """The same vacancy from another source, or posted again word for word by the same one."""
    if company is None:
        return None
    candidates = session.scalars(
        select(Job).where(Job.company_id == company.id, Job.state == "active").order_by(Job.id)
    )
    for job in candidates:
        if _key(job.title) != _key(record.title) or not _same_place(job, record):
            continue
        same_source = session.scalar(
            select(JobSource.id).where(JobSource.job_id == job.id, JobSource.source_id == source_id)
        )
        if not same_source or job.description == record.description:
            return job
    return None


def _company(session: Session, name: str | None) -> Company | None:
    if not name:
        return None
    key = company_key(name)
    for company in session.scalars(select(Company).order_by(Company.id)):
        if company_key(company.name) == key:
            return company
    company = Company(name=name)
    session.add(company)
    session.flush()
    return company


def _apply(job: Job, record: JobRecord, company: Company | None, overwrite: bool) -> None:
    """A value the source no longer states is kept rather than erased."""
    for name in FIELDS:
        column = "salary_json" if name == "salary" else name
        value, current = getattr(record, name), getattr(job, column)
        if value in (None, "unknown"):
            continue
        if name == "allowed_countries":
            value = list(value)
        if overwrite or current in (None, "unknown"):
            setattr(job, column, value)
    if company and (overwrite or job.company_id is None):
        job.company_id = company.id


def ingest(
    session: Session, source: Source, record: JobRecord
) -> tuple[Job, Literal["added", "known"]]:
    """Call inside a write transaction. The caller commits."""
    now = utcnow()
    link = None
    if record.external_id:
        link = session.scalar(
            select(JobSource).where(
                JobSource.source_id == source.id, JobSource.external_id == record.external_id
            )
        )
    address = normalize_url(record.url) if record.url else None
    same_url = (
        session.scalar(select(JobSource).where(JobSource.normalized_url == address))
        if address
        else None
    )
    if link is None and same_url and same_url.source_id == source.id and not record.external_id:
        link = same_url

    if link:
        job = session.get_one(Job, link.job_id)
        link.missed = 0
        if not record.seen_only and link.content_hash != record.content_hash:
            first = session.scalar(select(func.min(JobSource.id)).where(JobSource.job_id == job.id))
            company = _company(session, record.company)
            _apply(job, record, company, overwrite=link.id == first)
            _forget_score(session, job)
            link.content_hash = record.content_hash
            link.url = record.url
        result: Literal["added", "known"] = "known"
    else:
        company = _company(session, record.company)
        duplicate = (
            session.get(Job, same_url.job_id)
            if same_url
            else _find_duplicate(session, source.id, record, company)
        )
        result = "known" if duplicate else "added"
        if duplicate:
            job = duplicate
            _apply(job, record, company, overwrite=False)
            _forget_score(session, job)
        else:
            job = Job(title=record.title, first_seen=now)
            session.add(job)
            _apply(job, record, company, overwrite=True)
            session.flush()
        session.add(
            JobSource(
                job_id=job.id,
                source_id=source.id,
                external_id=record.external_id,
                url=record.url,
                normalized_url=None if same_url else address,
                content_hash=record.content_hash,
            )
        )
    job.last_seen = now
    if job.state != "archived":
        job.state = "expired" if _passed(job, now) else "active"
    session.flush()
    return job, result


def _forget_score(session: Session, job: Job) -> None:
    session.execute(delete(Match).where(Match.job_id == job.id))


def _passed(job: Job, now: datetime) -> bool:
    return job.expires_at is not None and job.expires_at <= now


def expire_passed(session: Session) -> None:
    session.execute(
        update(Job)
        .where(Job.state == "active", Job.expires_at <= utcnow())
        .values(state="expired")
        .execution_options(synchronize_session=False)
    )


def close_missing(session: Session, source: Source, seen: set[str]) -> None:
    """After a successful check of an employer's full list, close what is no longer on it."""
    links = session.scalars(select(JobSource).where(JobSource.source_id == source.id)).all()
    for link in links:
        if link.external_id in seen:
            continue
        link.missed += 1
        if link.missed < MISSED_CHECKS:
            continue
        others = session.execute(
            select(Source.key, JobSource.missed)
            .join(JobSource, JobSource.source_id == Source.id)
            .where(JobSource.job_id == link.job_id, JobSource.id != link.id)
        )
        still_listed = any(
            missed < MISSED_CHECKS and (adapter := info(key).adapter) and adapter.complete
            for key, missed in others
        )
        job = session.get_one(Job, link.job_id)
        if job.state == "active" and not still_listed:
            job.state = "expired"
