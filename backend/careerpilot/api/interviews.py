"""Interview dates, preparation and written mock interviews."""

from datetime import datetime, timedelta
from typing import Annotated, Any

from fastapi import APIRouter, Request, Response
from pydantic import AwareDatetime, BaseModel, ConfigDict, StringConstraints
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from careerpilot.ai.interviews import MAX_ANSWER, newest_mock
from careerpilot.ai.service import ACTIVE, AIService
from careerpilot.api.ai import Report, Task, report_of
from careerpilot.api.applications import find_job, set_status
from careerpilot.api.deps import SessionDep
from careerpilot.api.settings import read_settings
from careerpilot.db import begin_write
from careerpilot.errors import AppError
from careerpilot.interviews.basic import Question, basic_questions
from careerpilot.models import (
    AITask,
    Application,
    Company,
    Interview,
    Job,
    Match,
    MockInterview,
    utcnow,
)

router = APIRouter()
QUESTIONS_EACH = 5
JUST_PAST = timedelta(hours=12)  # An interview stays on the list for the rest of the day.


class InterviewRow(BaseModel):
    id: int
    job_id: int
    job_title: str
    company: str | None
    scheduled_at: datetime
    notes: str


class MockItem(Question):
    answer: str


class Mock(BaseModel):
    id: int
    created_at: datetime
    items: list[MockItem]
    feedback: dict[str, Any] | None  # See careerpilot/ai/interviews.py.
    feedback_at: datetime | None


class JobInterview(BaseModel):
    enabled: bool
    interviews: list[InterviewRow]
    prep: Report
    basic: list[Question]  # They need no AI.
    mocks: list[Mock]  # Newest first. Only the newest can still be answered.
    feedback_task: Task | None  # The newest request for feedback.


class PreparedJob(BaseModel):
    job_id: int
    job_title: str
    company: str | None
    prepared: bool
    mocks: int


class Overview(BaseModel):
    upcoming: list[InterviewRow]  # The next one first.
    jobs: list[PreparedJob]


class NewInterview(BaseModel):
    model_config = ConfigDict(extra="forbid")
    scheduled_at: AwareDatetime
    notes: Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)] = ""


class NewPrep(BaseModel):
    model_config = ConfigDict(extra="forbid")
    fresh: bool = False


class Answers(BaseModel):
    model_config = ConfigDict(extra="forbid")
    answers: list[Annotated[str, StringConstraints(max_length=MAX_ANSWER)]]


def _service(request: Request) -> AIService:
    service: AIService = request.app.state.ai
    return service


def _interviews(session: Session, *where: Any) -> list[InterviewRow]:
    rows = session.execute(
        select(Interview, Job, Company.name)
        .join(Application, Application.id == Interview.application_id)
        .join(Job, Job.id == Application.job_id)
        .outerjoin(Company, Company.id == Job.company_id)
        .where(Interview.scheduled_at.is_not(None), *where)
        .order_by(Interview.scheduled_at, Interview.id)
    )
    return [
        InterviewRow.model_validate(
            {
                "id": interview.id,
                "job_id": job.id,
                "job_title": job.title,
                "company": company,
                "scheduled_at": interview.scheduled_at,
                "notes": interview.notes or "",
            }
        )
        for interview, job, company in rows
    ]


def _tasks(session: Session, job_id: int, kind: str) -> list[AITask]:
    """Newest first."""
    query = select(AITask).where(AITask.kind == kind, AITask.job_id == job_id)
    return list(session.scalars(query.order_by(AITask.id.desc())))


def _feedback(tasks: list[AITask], mock_id: int) -> list[AITask]:
    return [t for t in tasks if t.result_json and t.result_json.get("mock_id") == mock_id]


def _mock(mock: MockInterview, tasks: list[AITask]) -> Mock:
    found = next(iter(_feedback(tasks, mock.id)), None)
    return Mock(
        id=mock.id,
        created_at=mock.created_at,
        items=[MockItem.model_validate(item) for item in mock.content_json["items"]],
        feedback=found.result_json if found else None,
        feedback_at=found.ended_at if found else None,
    )


def _basic(session: Session, job_id: int) -> list[Question]:
    match = session.scalar(select(Match).where(Match.job_id == job_id))
    return basic_questions(match.explanation_json if match else None)


@router.get("/jobs/{job_id}/interview")
def job_interview(job_id: int, request: Request, session: SessionDep) -> JobInterview:
    find_job(session, job_id)
    tasks = _tasks(session, job_id, "interview_feedback")
    mocks = session.scalars(
        select(MockInterview)
        .where(MockInterview.job_id == job_id)
        .order_by(MockInterview.id.desc())
    )
    return JobInterview(
        enabled=read_settings(session).ai_enabled,
        interviews=_interviews(session, Job.id == job_id),
        prep=report_of(_service(request), session, job_id, "interview_prep"),
        basic=_basic(session, job_id),
        mocks=[_mock(mock, tasks) for mock in mocks],
        feedback_task=Task.model_validate(tasks[0]) if tasks else None,
    )


@router.get("/interviews")
def overview(session: SessionDep) -> Overview:
    mocks = (
        select(MockInterview.job_id, func.count().label("count"))
        .group_by(MockInterview.job_id)
        .subquery()
    )
    prepared = (
        select(AITask.job_id)
        .where(AITask.kind == "interview_prep", AITask.status == "completed")
        .distinct()
        .subquery()
    )
    rows = session.execute(
        select(Job.id, Job.title, Company.name, prepared.c.job_id, mocks.c.count)
        .outerjoin(Company, Company.id == Job.company_id)
        .outerjoin(prepared, prepared.c.job_id == Job.id)
        .outerjoin(mocks, mocks.c.job_id == Job.id)
        .where(prepared.c.job_id.is_not(None) | mocks.c.count.is_not(None))
        .order_by(Job.id.desc())
    )
    return Overview(
        upcoming=_interviews(session, Interview.scheduled_at > utcnow() - JUST_PAST),
        jobs=[
            PreparedJob(
                job_id=job_id,
                job_title=title,
                company=company,
                prepared=prep is not None,
                mocks=count or 0,
            )
            for job_id, title, company, prep, count in rows
        ],
    )


@router.post("/jobs/{job_id}/interviews", status_code=201)
def add_interview(job_id: int, body: NewInterview, session: SessionDep) -> InterviewRow:
    """A job that is not tracked yet is tracked from now on. A known status is not changed."""
    begin_write(session)
    find_job(session, job_id)
    application = session.scalar(select(Application).where(Application.job_id == job_id))
    if application is None:
        application = Application(job_id=job_id)
        set_status(session, application, "interview")
    interview = Interview(application_id=application.id, **body.model_dump())
    session.add(interview)
    session.commit()
    return _interviews(session, Interview.id == interview.id)[0]


@router.delete("/interviews/{interview_id}", status_code=204)
def remove_interview(interview_id: int, session: SessionDep) -> Response:
    begin_write(session)
    interview = session.get(Interview, interview_id)
    if interview is None:
        raise AppError(404, "not_found", "This interview does not exist.")
    session.delete(interview)
    session.commit()
    return Response(status_code=204)


@router.post("/jobs/{job_id}/interview-prep", status_code=202)
def prepare(job_id: int, body: NewPrep, request: Request, session: SessionDep) -> Task:
    task = _service(request).submit(session, "interview_prep", job_id, fresh=body.fresh)
    return Task.model_validate(task)


# Mock interviews


def _not_busy(session: Session, job_id: int) -> None:
    if any(task.status in ACTIVE for task in _tasks(session, job_id, "interview_feedback")):
        raise AppError(409, "busy", "Codex is reading your answers. Wait until it has finished.")


def _open_mock(session: Session, mock_id: int) -> MockInterview:
    mock = session.get(MockInterview, mock_id)
    if mock is None:
        raise AppError(404, "not_found", "This mock interview does not exist.")
    return mock


def _newest(session: Session, mock_id: int) -> MockInterview:
    mock = _open_mock(session, mock_id)
    newest = newest_mock(session, mock.job_id)
    if newest is None or newest.id != mock.id:
        raise AppError(409, "conflict", "You have started a newer mock interview. Reload the page.")
    return mock


def _choose(questions: list[Question], asked: set[str]) -> list[Question]:
    """New questions first, and a mix of kinds instead of five of the same."""
    chosen: list[Question] = []
    left = sorted(questions, key=lambda item: item.question in asked)  # Keeps the order.
    while left and len(chosen) < QUESTIONS_EACH:
        fresh = [item for item in left if item.question not in asked] or left
        kinds = [item.kind for item in chosen]
        best = min(fresh, key=lambda item: kinds.count(item.kind))
        chosen.append(best)
        left.remove(best)
    return chosen


@router.post("/jobs/{job_id}/mock-interviews", status_code=201)
def start_mock(job_id: int, session: SessionDep) -> Mock:
    """Uses the prepared questions, or the general ones."""
    begin_write(session)
    find_job(session, job_id)
    _not_busy(session, job_id)
    prep = next(
        (t for t in _tasks(session, job_id, "interview_prep") if t.status == "completed"), None
    )
    questions = _basic(session, job_id)
    if prep and prep.result_json:
        prepared = [Question.model_validate(item) for item in prep.result_json["questions"]]
        questions = prepared if len(prepared) >= QUESTIONS_EACH else [*prepared, *questions]
    earlier = session.scalars(select(MockInterview).where(MockInterview.job_id == job_id))
    asked = {item["question"] for mock in earlier for item in mock.content_json["items"]}
    items = [item.model_dump() | {"answer": ""} for item in _choose(questions, asked)]
    mock = MockInterview(job_id=job_id, content_json={"items": items})
    session.add(mock)
    session.commit()
    return _mock(mock, [])


@router.patch("/mock-interviews/{mock_id}")
def save_answers(mock_id: int, body: Answers, session: SessionDep) -> Mock:
    begin_write(session)
    mock = _newest(session, mock_id)
    _not_busy(session, mock.job_id)
    items = mock.content_json["items"]
    if len(body.answers) != len(items):
        raise AppError(422, "invalid_input", "The number of answers is not right.")
    mock.content_json = {
        "items": [
            item | {"answer": answer} for item, answer in zip(items, body.answers, strict=True)
        ]
    }
    session.commit()
    return _mock(mock, _tasks(session, mock.job_id, "interview_feedback"))


@router.post("/mock-interviews/{mock_id}/feedback", status_code=202)
def ask_feedback(mock_id: int, request: Request, session: SessionDep) -> Task:
    """The same answers are not sent twice."""
    mock = _newest(session, mock_id)
    job_id = mock.job_id
    session.rollback()  # The queue takes the write lock itself.
    return Task.model_validate(_service(request).submit(session, "interview_feedback", job_id))


@router.delete("/mock-interviews/{mock_id}", status_code=204)
def remove_mock(mock_id: int, session: SessionDep) -> Response:
    """Also deletes the feedback, because it repeats the answers."""
    begin_write(session)
    mock = _open_mock(session, mock_id)
    _not_busy(session, mock.job_id)
    for task in _feedback(_tasks(session, mock.job_id, "interview_feedback"), mock.id):
        task.result_json = None  # The request still counts towards the daily limit.
        task.input_hash = ""
    session.delete(mock)
    session.commit()
    return Response(status_code=204)
