from collections import defaultdict
from collections.abc import Sequence
from datetime import datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Query, Request
from pydantic import AfterValidator, BaseModel, ConfigDict, StringConstraints
from sqlalchemy import case, func, or_, select
from sqlalchemy.orm import Session

from careerpilot.api.deps import SessionDep
from careerpilot.db import begin_write
from careerpilot.discovery.catalogue import MANUAL, info
from careerpilot.discovery.ingest import ingest
from careerpilot.discovery.records import SRI_LANKA, JobRecord, tidy, web_url
from careerpilot.errors import AppError
from careerpilot.matching.score import Explanation
from careerpilot.matching.service import pending
from careerpilot.models import Application, Company, Job, JobSource, Match, Source, utcnow

router = APIRouter()
WorkMode = Literal["onsite", "hybrid", "remote", "unknown"]


class Listing(BaseModel):
    """Where the vacancy was found."""

    source: str
    name: str
    url: str | None


class MatchSummary(BaseModel):
    score: int
    eligibility: Literal["pass", "fail", "unknown"]


class MatchDetail(MatchSummary, Explanation):
    pass


class JobSummary(BaseModel):
    """Null and "unknown" mean that the source did not say."""

    id: int
    title: str
    company: str | None
    country: str | None
    city: str | None
    location_text: str | None
    work_mode: WorkMode
    employment_type: str | None
    salary: dict[str, Any] | None
    published_at: datetime | None
    expires_at: datetime | None
    first_seen: datetime
    last_seen: datetime
    state: str
    listings: list[Listing]
    match: MatchSummary | None
    application_status: str | None  # Null if the user has not saved this job.


class JobDetail(JobSummary):
    description: str | None
    match: MatchDetail | None
    scoring: bool  # A score is on its way.


class JobPage(BaseModel):
    total: int
    items: list[JobSummary]
    # Open jobs still waiting for a score. Null until a profile has been saved.
    unscored: int | None


def listings_of(session: Session, job_ids: Sequence[int]) -> dict[int, list[Listing]]:
    rows = session.execute(
        select(JobSource.job_id, Source.key, JobSource.url)
        .join(Source, Source.id == JobSource.source_id)
        .where(JobSource.job_id.in_(job_ids))
        .order_by(JobSource.id)
    )
    found = defaultdict(list)
    for job_id, key, url in rows:
        found[job_id].append(Listing(source=key, name=info(key).name, url=url))
    return found


def _fields(job: Job, company: str | None, listings: list[Listing]) -> dict[str, Any]:
    names = set(JobSummary.model_fields) - {
        "company",
        "salary",
        "listings",
        "match",
        "application_status",
    }
    values = {name: getattr(job, name) for name in names}
    return values | {"company": company, "salary": job.salary_json, "listings": listings}


@router.get("/jobs")
def list_jobs(
    session: SessionDep,
    search: Annotated[str, Query(max_length=200)] = "",
    country: Literal["sri_lanka", "other"] = "sri_lanka",
    work_mode: WorkMode | None = None,
    source: Annotated[str | None, Query(max_length=100)] = None,
    min_score: Annotated[int, Query(ge=0, le=100)] = 0,
    hide_ineligible: bool = False,
    sort: Literal["match", "posted", "found"] = "match",
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> JobPage:
    """Open vacancies. "other" holds every job that is not stated to be in Sri Lanka."""
    query = (
        select(Job, Company.name, Match.score, Match.eligibility, Application.status)
        .outerjoin(Company, Company.id == Job.company_id)
        .outerjoin(Match, Match.job_id == Job.id)
        .outerjoin(Application, Application.job_id == Job.id)
        .where(Job.state == "active", or_(Job.expires_at.is_(None), Job.expires_at > utcnow()))
        .where(
            Job.country == SRI_LANKA
            if country == "sri_lanka"
            else func.coalesce(Job.country, "") != SRI_LANKA
        )
    )
    for word in search.split():
        columns = (Job.title, Company.name, Job.description, Job.city)
        query = query.where(or_(*(c.icontains(word, autoescape=True) for c in columns)))
    if work_mode:
        query = query.where(Job.work_mode == work_mode)
    if source:
        listed = select(JobSource.job_id).join(Source, Source.id == JobSource.source_id)
        query = query.where(Job.id.in_(listed.where(Source.key == source)))
    if min_score:
        query = query.where(Match.score >= min_score)
    if hide_ineligible:
        query = query.where(or_(Match.eligibility.is_(None), Match.eligibility != "fail"))
    posted = func.coalesce(Job.published_at, Job.first_seen)
    order: list[Any] = [Job.first_seen if sort == "found" else posted]
    if sort == "match":
        # Jobs the user cannot apply for go last, whatever their score.
        order = [case((Match.eligibility == "fail", 0), else_=1), Match.score, *order]
    total = session.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = session.execute(
        query.order_by(*(column.desc() for column in order), Job.id.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    listings = listings_of(session, [row[0].id for row in rows])
    return JobPage(
        total=total,
        items=[
            JobSummary.model_validate(
                _fields(job, company, listings[job.id])
                | {"match": None if score is None else {"score": score, "eligibility": state}}
                | {"application_status": status}
            )
            for job, company, score, state, status in rows
        ],
        unscored=pending(session),
    )


@router.get("/jobs/{job_id}")
def read_job(job_id: int, session: SessionDep) -> JobDetail:
    job = session.get(Job, job_id)
    if job is None:
        raise AppError(404, "not_found", "This job does not exist.")
    company = session.get(Company, job.company_id) if job.company_id else None
    values = _fields(job, company.name if company else None, listings_of(session, [job.id])[job.id])
    row = session.scalar(select(Match).where(Match.job_id == job.id))
    match = row and {"score": row.score, "eligibility": row.eligibility, **row.explanation_json}
    scoring = row is None and job.state == "active" and pending(session) is not None
    return JobDetail.model_validate(
        values
        | {"description": job.description, "match": match, "scoring": scoring}
        | {
            "application_status": session.scalar(
                select(Application.status).where(Application.job_id == job.id)
            )
        }
    )


def _web_address(value: str) -> str:
    if value and not web_url(value):
        raise ValueError("Enter a full web address that starts with https://")
    return value


Text = Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)]


class ManualJob(BaseModel):
    """Details copied by the user. The address is stored but never opened by CareerPilot."""

    model_config = ConfigDict(extra="forbid")
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]
    company: Text = ""
    url: Annotated[
        str,
        StringConstraints(strip_whitespace=True, max_length=2000),
        AfterValidator(_web_address),
    ] = ""
    country: Text = ""
    city: Text = ""
    work_mode: WorkMode = "unknown"
    description: Annotated[str, StringConstraints(strip_whitespace=True, max_length=50_000)] = ""


class Imported(BaseModel):
    id: int
    created: bool


@router.post("/jobs/import")
def import_job(body: ManualJob, request: Request, session: SessionDep) -> Imported:
    begin_write(session)
    source = session.scalars(select(Source).where(Source.key == MANUAL)).one()
    is_local = body.country.casefold() == SRI_LANKA.casefold()
    record = JobRecord(
        title=body.title,
        company=body.company or None,
        url=body.url or None,
        country=SRI_LANKA if is_local else body.country or None,
        city=body.city or None,
        work_mode=body.work_mode,
        description=tidy(body.description),
    )
    job, result = ingest(session, source, record)
    session.commit()
    request.app.state.matching.request()
    return Imported(id=job.id, created=result == "added")
