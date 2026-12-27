from datetime import datetime, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Query, Request
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select

from careerpilot.api.deps import SessionDep
from careerpilot.api.settings import read_settings
from careerpilot.discovery.catalogue import ORDER, info
from careerpilot.discovery.service import RECENT, DiscoveryService, latest_runs, next_check
from careerpilot.errors import AppError
from careerpilot.models import DiscoveryRun, Source, utcnow

router = APIRouter()


class SourceState(BaseModel):
    id: int
    key: str
    name: str
    homepage: str | None
    kind: Literal["feed", "employer"]
    enabled: bool
    activity: str
    last_status: str | None
    last_run_at: datetime | None
    last_error: str | None
    found: int | None
    added: int | None
    next_run_at: datetime | None


class SourceChange(BaseModel):
    model_config = ConfigDict(extra="forbid")
    enabled: bool


class CheckRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source_id: int | None = None


class CheckReply(BaseModel):
    started: list[int]
    recent: list[int]


class Run(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    source_id: int
    status: str
    started_at: datetime
    ended_at: datetime | None
    error: str | None
    found: int | None
    added: int | None


@router.get("/sources")
def list_sources(request: Request, session: SessionDep) -> list[SourceState]:
    """Automatic sources in the order they are checked. Jobs added by hand have no source here."""
    service: DiscoveryService = request.app.state.discovery
    interval = timedelta(hours=read_settings(session).discovery_interval_hours)
    runs = latest_runs(session)
    result = []
    for source in session.scalars(select(Source)):
        details, run = info(source.key), runs.get(source.id)
        if details.adapter is None or details.kind == "manual":
            continue
        activity = service.activity(source.id)
        result.append(
            SourceState(
                id=source.id,
                key=source.key,
                name=details.name,
                homepage=details.homepage,
                kind=details.kind,
                enabled=source.enabled,
                activity=activity,
                last_status=run.status if run else None,
                last_run_at=run.started_at if run else None,
                last_error=run.error if run else None,
                found=run.found if run else None,
                added=run.added if run else None,
                next_run_at=next_check(run, interval) if source.enabled else None,
            )
        )
    return sorted(result, key=lambda source: ORDER[source.key])


@router.patch("/sources/{source_id}")
def change_source(
    source_id: int, change: SourceChange, request: Request, session: SessionDep
) -> SourceState:
    source = session.get(Source, source_id)
    if source is None or info(source.key).adapter is None:
        raise AppError(404, "not_found", "This source does not exist.")
    source.enabled = change.enabled
    session.commit()
    return next(item for item in list_sources(request, session) if item.id == source_id)


@router.post("/discovery/runs", status_code=202)
def check_now(body: CheckRequest, request: Request, session: SessionDep) -> CheckReply:
    """Check the sources that are turned on, except those checked in the last few minutes."""
    service: DiscoveryService = request.app.state.discovery
    if not service.running:
        raise AppError(503, "discovery_off", "Automatic checking is not running.")
    runs = latest_runs(session)
    started: list[int] = []
    recent: list[int] = []
    for source in session.scalars(select(Source).where(Source.enabled)):
        if info(source.key).adapter is None or body.source_id not in (None, source.id):
            continue
        run = runs.get(source.id)
        is_recent = run and run.status != "interrupted" and utcnow() - run.started_at < RECENT
        (recent if is_recent else started).append(source.id)
    service.request(started)
    return CheckReply(started=started, recent=recent)


@router.get("/discovery/runs")
def list_runs(
    session: SessionDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[Run]:
    query = select(DiscoveryRun).order_by(DiscoveryRun.id.desc()).limit(limit).offset(offset)
    return [Run.model_validate(run) for run in session.scalars(query)]
