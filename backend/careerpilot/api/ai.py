from datetime import datetime
from typing import Any, Literal

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.orm import Session

from careerpilot.ai.provider import MESSAGES
from careerpilot.ai.service import AIService, used_today
from careerpilot.api.deps import SessionDep
from careerpilot.api.settings import read_settings
from careerpilot.errors import AppError
from careerpilot.models import AITask, Job

router = APIRouter()


class Task(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    kind: str
    job_id: int | None
    status: Literal["queued", "running", "failed", "cancelled", "completed"]
    error_code: str | None
    error: str | None
    result_json: dict[str, Any] | None
    created_at: datetime
    started_at: datetime | None
    ended_at: datetime | None


class AIStatus(BaseModel):
    enabled: bool
    ready: bool
    version: str | None
    problem: str | None
    used_today: int
    daily_limit: int
    last_test: Task | None


def _service(request: Request) -> AIService:
    service: AIService = request.app.state.ai
    return service


@router.get("/ai/status")
def read_status(request: Request, session: SessionDep) -> AIStatus:
    """Looks at the installed program and its sign-in. It does not contact Codex."""
    settings = read_settings(session)
    used = used_today(session)
    last = session.scalar(
        select(AITask).where(AITask.kind == "connection_test").order_by(AITask.id.desc()).limit(1)
    )
    test = Task.model_validate(last) if last else None
    health = _service(request).provider.health()
    return AIStatus(
        enabled=settings.ai_enabled,
        ready=health.problem is None,
        version=health.version,
        problem=MESSAGES[health.problem] if health.problem else None,
        used_today=used,
        daily_limit=settings.ai_daily_limit,
        last_test=test,
    )


@router.post("/ai/test", status_code=202)
def test_connection(request: Request, session: SessionDep) -> Task:
    """One small real request with invented text."""
    task = _service(request).submit(session, "connection_test", fresh=True)
    return Task.model_validate(task)


class Report(BaseModel):
    """`kind` says how to read `result`; see careerpilot/ai/reports.py."""

    result: dict[str, Any] | None  # The newest finished report.
    created_at: datetime | None
    outdated: bool  # The advert, the profile or the preferences have changed since.
    task: Task | None  # The newest request, whatever became of it.
    unavailable: str | None  # Why a report cannot be made now.


class Reports(BaseModel):
    enabled: bool
    job: Report
    company: Report


class NewReport(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["job", "company"]
    fresh: bool = False  # Ask again even if nothing has changed.


def report_of(service: AIService, session: Session, job_id: int, kind: str) -> Report:
    tasks = (
        select(AITask)
        .where(AITask.kind == kind, AITask.job_id == job_id)
        .order_by(AITask.id.desc())
        .limit(1)
    )
    latest = session.scalar(tasks)
    done = session.scalar(tasks.where(AITask.status == "completed"))
    key = problem = None
    try:
        key = service.key(session, kind, job_id)
    except AppError as exc:
        problem = exc.message
    return Report(
        result=done.result_json if done else None,
        created_at=done.ended_at if done else None,
        outdated=done is not None and key is not None and done.input_hash != key,
        task=Task.model_validate(latest) if latest else None,
        unavailable=problem,
    )


@router.get("/jobs/{job_id}/analyses")
def read_reports(job_id: int, request: Request, session: SessionDep) -> Reports:
    if session.get(Job, job_id) is None:
        raise AppError(404, "not_found", "This job does not exist.")
    service = _service(request)
    return Reports(
        enabled=read_settings(session).ai_enabled,
        job=report_of(service, session, job_id, "job_report"),
        company=report_of(service, session, job_id, "company_report"),
    )


@router.post("/jobs/{job_id}/analyses", status_code=202)
def make_report(job_id: int, body: NewReport, request: Request, session: SessionDep) -> Task:
    task = _service(request).submit(session, f"{body.kind}_report", job_id, fresh=body.fresh)
    return Task.model_validate(task)


@router.get("/tasks/{task_id}")
def read_task(task_id: int, session: SessionDep) -> Task:
    return _found(session.get(AITask, task_id))


@router.post("/tasks/{task_id}/cancel", status_code=202)
def cancel_task(task_id: int, request: Request, session: SessionDep) -> Task:
    """A running task stops within a moment; until then it is still shown as running."""
    return _found(_service(request).cancel(session, task_id))


def _found(task: AITask | None) -> Task:
    if task is None:
        raise AppError(404, "not_found", "This task does not exist.")
    return Task.model_validate(task)
