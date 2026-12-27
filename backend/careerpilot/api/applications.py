"""Saved jobs, applications, their history and reminders. The user applies; this only records."""

from datetime import datetime, timedelta
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Response
from pydantic import AwareDatetime, BaseModel, ConfigDict, StringConstraints, field_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from careerpilot.api import documents
from careerpilot.api.deps import SessionDep
from careerpilot.api.jobs import listings_of
from careerpilot.applications.checklist import Facts, Step, StepId, Written, checklist
from careerpilot.db import begin_write
from careerpilot.errors import AppError
from careerpilot.models import (
    Application,
    Company,
    Document,
    Job,
    Match,
    Reminder,
    StatusHistory,
    utcnow,
)

router = APIRouter()
Status = Literal[
    "saved", "preparing", "applied", "screening", "assessment", "interview",
    "offer", "accepted", "rejected", "withdrawn", "expired", "no_response",
]  # fmt: skip
NOT_APPLIED_YET = ("saved", "preparing")
# The user can withdraw, or the vacancy can close, before anything was sent.
MAYBE_APPLIED = ("withdrawn", "expired")


class Change(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    old_status: Status | None
    new_status: Status
    changed_at: datetime


class ReminderRow(BaseModel):
    id: int
    application_id: int
    job_id: int
    job_title: str
    company: str | None
    due_at: datetime
    note: str
    completed_at: datetime | None


class ApplicationRow(BaseModel):
    id: int
    job_id: int
    job_title: str
    company: str | None
    job_ended: bool  # The vacancy has closed.
    status: Status
    applied_at: datetime | None
    changed_at: datetime  # When the status last changed.
    next_reminder: datetime | None


class ApplicationDetail(ApplicationRow):
    notes: str
    done_steps: list[StepId]
    history: list[Change]  # Newest first.
    reminders: list[ReminderRow]  # Open ones first, by date.


class JobApplication(BaseModel):
    application: ApplicationDetail | None
    steps: list[Step]


class NewApplication(BaseModel):
    model_config = ConfigDict(extra="forbid")
    job_id: int
    status: Status = "saved"


def _not_in_the_future(value: datetime | None) -> datetime | None:
    if value and value > utcnow() + timedelta(days=1):
        raise ValueError("Choose today or an earlier date")
    return value


class ApplicationEdit(BaseModel):
    """Only the fields that are sent are changed."""

    model_config = ConfigDict(extra="forbid")
    status: Status | None = None
    applied_at: AwareDatetime | None = None
    notes: Annotated[str, StringConstraints(max_length=20_000)] | None = None
    done_steps: list[StepId] | None = None

    _applied = field_validator("applied_at")(_not_in_the_future)


Note = Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)]


class NewReminder(BaseModel):
    model_config = ConfigDict(extra="forbid")
    application_id: int
    due_at: AwareDatetime
    note: Note = ""


class ReminderEdit(BaseModel):
    model_config = ConfigDict(extra="forbid")
    completed: bool


def _application(session: Session, application_id: int) -> Application:
    application = session.get(Application, application_id)
    if application is None:
        raise AppError(404, "not_found", "This application does not exist.")
    return application


def find_job(session: Session, job_id: int) -> Job:
    job = session.get(Job, job_id)
    if job is None:
        raise AppError(404, "not_found", "This job does not exist.")
    return job


def _ended(job: Job) -> bool:
    return job.state != "active" or (job.expires_at is not None and job.expires_at < utcnow())


def _rows(session: Session, *where: Any) -> list[ApplicationRow]:
    """The last changed first."""
    last = (
        select(func.max(StatusHistory.id))
        .where(StatusHistory.application_id == Application.id)
        .correlate(Application)
        .scalar_subquery()
    )
    due = (
        select(func.min(Reminder.due_at))
        .where(Reminder.application_id == Application.id, Reminder.completed_at.is_(None))
        .correlate(Application)
        .scalar_subquery()
    )
    rows = session.execute(
        select(Application, Job, Company.name, StatusHistory.changed_at, due)
        .join(Job, Job.id == Application.job_id)
        .outerjoin(Company, Company.id == Job.company_id)
        .join(StatusHistory, StatusHistory.id == last)
        .where(*where)
        .order_by(StatusHistory.id.desc())
    )
    return [
        ApplicationRow.model_validate(
            {
                "id": application.id,
                "job_id": job.id,
                "job_title": job.title,
                "company": company,
                "job_ended": _ended(job),
                "status": application.status,
                "applied_at": application.applied_at,
                "changed_at": changed,
                "next_reminder": reminder,
            }
        )
        for application, job, company, changed, reminder in rows
    ]


def _reminders(session: Session, *where: Any) -> list[ReminderRow]:
    rows = session.execute(
        select(Reminder, Job, Company.name)
        .join(Application, Application.id == Reminder.application_id)
        .join(Job, Job.id == Application.job_id)
        .outerjoin(Company, Company.id == Job.company_id)
        .where(*where)
        .order_by(Reminder.completed_at.is_not(None), Reminder.due_at, Reminder.id)
    )
    return [
        ReminderRow(
            id=reminder.id,
            application_id=reminder.application_id,
            job_id=job.id,
            job_title=job.title,
            company=company,
            due_at=reminder.due_at,
            note=reminder.note,
            completed_at=reminder.completed_at,
        )
        for reminder, job, company in rows
    ]


def _detail(session: Session, application: Application) -> ApplicationDetail:
    (row,) = _rows(session, Application.id == application.id)
    history = session.scalars(
        select(StatusHistory)
        .where(StatusHistory.application_id == application.id)
        .order_by(StatusHistory.id.desc())
    )
    return ApplicationDetail.model_validate(
        row.model_dump()
        | {
            "notes": application.notes or "",
            "done_steps": application.done_steps,
            "history": [Change.model_validate(change) for change in history],
            "reminders": _reminders(session, Reminder.application_id == application.id),
        }
    )


def set_status(session: Session, application: Application, status: Status) -> None:
    old = application.status if application.id else None
    if old == status:
        return
    application.status = status
    if status in NOT_APPLIED_YET:
        application.applied_at = None  # "Applied" was a mistake. The history still shows it.
    elif status not in MAYBE_APPLIED and application.applied_at is None:
        application.applied_at = utcnow()
    session.add(application)
    session.flush()
    session.add(StatusHistory(application_id=application.id, old_status=old, new_status=status))


def _steps(session: Session, job: Job) -> list[Step]:
    match = session.scalar(select(Match).where(Match.job_id == job.id))
    written = {}
    for kind in ("cv", "cover_letter"):
        document = session.scalar(
            select(Document)
            .where(Document.job_id == job.id, Document.kind == kind)
            .order_by(Document.version.desc())
            .limit(1)
        )
        if document:
            notes = documents.detail(session, document).notes
            written[kind] = Written(document.version, notes)
    listings = listings_of(session, [job.id])[job.id]
    return checklist(
        Facts(
            description=job.description or "",
            ended=_ended(job),
            expires_at=job.expires_at,
            listings=[(listing.source, listing.url) for listing in listings],
            checks=match.explanation_json.get("checks", []) if match else None,
            documents=written,
        )
    )


@router.get("/jobs/{job_id}/application")
def job_application(job_id: int, session: SessionDep) -> JobApplication:
    """How to apply for this job, and how far the user is."""
    job = find_job(session, job_id)
    application = session.scalar(select(Application).where(Application.job_id == job_id))
    return JobApplication(
        application=_detail(session, application) if application else None,
        steps=_steps(session, job),
    )


@router.get("/applications")
def list_applications(session: SessionDep) -> list[ApplicationRow]:
    return _rows(session)


@router.post("/applications", status_code=201)
def start_application(body: NewApplication, session: SessionDep) -> ApplicationDetail:
    begin_write(session)
    find_job(session, body.job_id)
    if session.scalar(select(Application.id).where(Application.job_id == body.job_id)):
        raise AppError(409, "conflict", "This job is already saved. Reload the page to see it.")
    application = Application(job_id=body.job_id)
    set_status(session, application, body.status)
    session.commit()
    return _detail(session, application)


@router.get("/applications/{application_id}")
def read_application(application_id: int, session: SessionDep) -> ApplicationDetail:
    return _detail(session, _application(session, application_id))


@router.patch("/applications/{application_id}")
def edit_application(
    application_id: int, body: ApplicationEdit, session: SessionDep
) -> ApplicationDetail:
    begin_write(session)
    application = _application(session, application_id)
    if body.status:
        set_status(session, application, body.status)
    if "applied_at" in body.model_fields_set:
        application.applied_at = body.applied_at
    if body.notes is not None:
        application.notes = body.notes
    if body.done_steps is not None:
        application.done_steps = list(dict.fromkeys(body.done_steps))
    session.commit()
    return _detail(session, application)


@router.delete("/applications/{application_id}", status_code=204)
def remove_application(application_id: int, session: SessionDep) -> Response:
    """Also removes its history, notes and reminders. The job and its documents stay."""
    begin_write(session)
    session.delete(_application(session, application_id))
    session.commit()
    return Response(status_code=204)


@router.get("/reminders")
def list_reminders(session: SessionDep) -> list[ReminderRow]:
    """The open ones, the earliest first."""
    return _reminders(session, Reminder.completed_at.is_(None))


@router.post("/reminders", status_code=201)
def add_reminder(body: NewReminder, session: SessionDep) -> ReminderRow:
    begin_write(session)
    _application(session, body.application_id)
    reminder = Reminder(**body.model_dump())
    session.add(reminder)
    session.commit()
    return _reminders(session, Reminder.id == reminder.id)[0]


def _reminder(session: Session, reminder_id: int) -> Reminder:
    reminder = session.get(Reminder, reminder_id)
    if reminder is None:
        raise AppError(404, "not_found", "This reminder does not exist.")
    return reminder


@router.patch("/reminders/{reminder_id}")
def edit_reminder(reminder_id: int, body: ReminderEdit, session: SessionDep) -> ReminderRow:
    begin_write(session)
    reminder = _reminder(session, reminder_id)
    if not body.completed:
        reminder.completed_at = None
    elif reminder.completed_at is None:
        reminder.completed_at = utcnow()
    session.commit()
    return _reminders(session, Reminder.id == reminder_id)[0]


@router.delete("/reminders/{reminder_id}", status_code=204)
def remove_reminder(reminder_id: int, session: SessionDep) -> Response:
    begin_write(session)
    session.delete(_reminder(session, reminder_id))
    session.commit()
    return Response(status_code=204)
