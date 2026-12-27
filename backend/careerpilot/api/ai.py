from datetime import datetime
from typing import Any, Literal

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select

from careerpilot.ai.provider import MESSAGES
from careerpilot.ai.service import AIService, used_today
from careerpilot.api.deps import SessionDep
from careerpilot.api.settings import read_settings
from careerpilot.errors import AppError
from careerpilot.models import AITask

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
