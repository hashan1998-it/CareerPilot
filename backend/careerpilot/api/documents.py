"""CVs and cover letters for a job. Files are made when they are asked for and are not stored."""

import base64
from datetime import datetime
from typing import Any, Literal
from urllib.parse import quote

from fastapi import APIRouter, Request, Response
from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel, ConfigDict, ValidationError
from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from careerpilot.ai.drafts import after_edit
from careerpilot.ai.reports import saved_profile
from careerpilot.ai.service import AIService
from careerpilot.api.ai import Task
from careerpilot.api.deps import SessionDep
from careerpilot.api.settings import read_settings
from careerpilot.db import begin_write
from careerpilot.documents.content import Content, DocumentKind, cv, letter, parse
from careerpilot.documents.facts import review
from careerpilot.documents.files import (
    FileFormat,
    file_name,
    preview_with_text,
    room,
    to_docx,
    to_pdf,
)
from careerpilot.documents.store import Draft, add_version
from careerpilot.errors import AppError
from careerpilot.models import AITask, Company, Document, Job, Profile
from careerpilot.profile.schema import ProfileData

router = APIRouter()
Origin = Literal["profile", "codex", "edited"]
TASKS: dict[DocumentKind, str] = {"cv": "cv_draft", "cover_letter": "letter_draft"}
TITLES = {"cv": "CV", "cover_letter": "Cover letter"}
MEDIA_TYPES = {
    "pdf": "application/pdf",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}


class Version(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    version: int
    origin: Origin
    created_at: datetime


class DocumentRow(Version):
    """The newest version."""

    kind: DocumentKind
    job_id: int
    job_title: str
    company: str | None


class DocumentDetail(DocumentRow):
    content: dict[str, Any]
    changes: dict[str, Any] | None  # See careerpilot/ai/drafts.py.
    notes: list[str]  # What the fact check found.
    versions: list[Version]  # Newest first.


class JobDocument(BaseModel):
    latest: Version | None
    task: Task | None  # The newest draft request.


class JobDocuments(BaseModel):
    prompts: list[str] = []
    enabled: bool
    unavailable: str | None  # Why no document can be started.
    draft_unavailable: str | None  # Why Codex cannot write a draft.
    cv: JobDocument
    cover_letter: JobDocument


class Start(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: DocumentKind


class Edit(BaseModel):
    model_config = ConfigDict(extra="forbid")
    content: dict[str, Any]


class Preview(BaseModel):
    extracted: str
    total: int
    pages: list[str]  # Pictures as data addresses.
    room: int  # How many more lines fit on the last page.


def _job(session: Session, job_id: int) -> tuple[Job, Company | None]:
    job = session.get(Job, job_id)
    if job is None:
        raise AppError(404, "not_found", "This job does not exist.")
    return job, session.get(Company, job.company_id) if job.company_id else None


def _photo(session: Session) -> bytes | None:
    return session.scalar(select(Profile.photo).order_by(Profile.id).limit(1))


def _document(session: Session, document_id: int) -> Document:
    document = session.get(Document, document_id)
    if document is None:
        raise AppError(404, "not_found", "This document does not exist.")
    return document


def _row(document: Document, job: Job, company: Company | None) -> dict[str, Any]:
    return Version.model_validate(document).model_dump() | {
        "kind": document.kind,
        "job_id": job.id,
        "job_title": job.title,
        "company": company.name if company else None,
    }


def detail(session: Session, document: Document) -> DocumentDetail:
    job, company = _job(session, document.job_id)
    versions = session.scalars(
        select(Document)
        .where(Document.job_id == job.id, Document.kind == document.kind)
        .order_by(Document.version.desc())
    )
    try:
        _, profile = saved_profile(session)
    except AppError:
        profile = None
    content = parse(document.kind, document.content_json)
    context = [job.title, *([company.name] if company else [])]
    return DocumentDetail(
        **_row(document, job, company),
        content=content.model_dump(mode="json"),  # With the fields added since.
        changes=document.changes_json,
        notes=review(content, profile, context),
        versions=[Version.model_validate(version) for version in versions],
    )


@router.get("/documents")
def list_documents(session: SessionDep) -> list[DocumentRow]:
    """The newest version of each document, the last changed first."""
    last = select(func.max(Document.id)).group_by(Document.job_id, Document.kind).scalar_subquery()
    rows = session.execute(
        select(Document, Job, Company)
        .join(Job, Job.id == Document.job_id)
        .outerjoin(Company, Company.id == Job.company_id)
        .where(Document.id.in_(last))
        .order_by(Document.id.desc())
    )
    return [DocumentRow(**_row(*row)) for row in rows]


@router.get("/jobs/{job_id}/documents")
def job_documents(job_id: int, request: Request, session: SessionDep) -> JobDocuments:
    job, _ = _job(session, job_id)
    service: AIService = request.app.state.ai

    def problem(check: Any) -> str | None:
        try:
            check()
        except AppError as exc:
            return exc.message
        return None

    def state(kind: DocumentKind) -> JobDocument:
        latest = session.scalar(
            select(Document)
            .where(Document.job_id == job_id, Document.kind == kind)
            .order_by(Document.version.desc())
            .limit(1)
        )
        task = session.scalar(
            select(AITask)
            .where(AITask.kind == TASKS[kind], AITask.job_id == job_id)
            .order_by(AITask.id.desc())
            .limit(1)
        )
        return JobDocument(
            latest=Version.model_validate(latest) if latest else None,
            task=Task.model_validate(task) if task else None,
        )

    prompts = []
    if not problem(lambda: saved_profile(session)):
        _, person = saved_profile(session)
        if (
            "ai" in (job.description or "").lower().split()
            or "ai-" in (job.description or "").lower()
        ):
            prompts.append("Where did you use an AI assistant, and how did you verify its work?")
        for project in person.projects[:3]:
            if len(project.description.splitlines()) <= 1:
                prompts.append(f"Who uses {project.name} and what problem did you solve for them?")
        if person.experience:
            prompts.append(
                f"At {person.experience[0].company or 'your latest job'}, what did you deliver "
                "and what changed? Include figures only if verified."
            )
    return JobDocuments(
        prompts=prompts,
        enabled=read_settings(session).ai_enabled,
        unavailable=problem(lambda: saved_profile(session)),
        draft_unavailable=problem(lambda: service.key(session, "cv_draft", job_id)),
        cv=state("cv"),
        cover_letter=state("cover_letter"),
    )


@router.post("/jobs/{job_id}/documents", status_code=201)
def start_document(job_id: int, body: Start, session: SessionDep) -> DocumentDetail:
    """A new version from the saved profile, without AI."""
    begin_write(session)
    job, company = _job(session, job_id)
    _, profile = saved_profile(session)
    content: Content = cv(profile) if body.kind == "cv" else letter(profile, job, company)
    document = add_version(session, Draft(job_id, body.kind, content, "profile"))
    session.commit()
    return detail(session, document)


@router.post("/jobs/{job_id}/documents/draft", status_code=202)
def draft_document(job_id: int, body: Start, request: Request, session: SessionDep) -> Task:
    """Ask Codex. The draft becomes a new version when the task is completed."""
    service: AIService = request.app.state.ai
    task = service.submit(session, TASKS[body.kind], job_id, fresh=True)
    return Task.model_validate(task)


@router.get("/documents/{document_id}")
def read_document(document_id: int, session: SessionDep) -> DocumentDetail:
    return detail(session, _document(session, document_id))


@router.patch("/documents/{document_id}")
def save_document(document_id: int, body: Edit, session: SessionDep) -> DocumentDetail:
    """Saves as the newest version. Sending an old version's content brings it back."""
    begin_write(session)
    document = _document(session, document_id)
    try:
        content = parse(document.kind, body.content)
    except ValidationError as exc:
        problems = [{**e, "loc": ("body", "content", *e["loc"])} for e in exc.errors()]
        raise RequestValidationError(problems) from None
    kind: DocumentKind = "cv" if document.kind == "cv" else "cover_letter"
    changes = (
        after_edit(document.changes_json, content) if isinstance(content, ProfileData) else None
    )
    saved = add_version(session, Draft(document.job_id, kind, content, "edited", changes))
    session.commit()
    return detail(session, saved)


@router.delete("/documents/{document_id}", status_code=204)
def remove_document(document_id: int, session: SessionDep, all_versions: bool = False) -> Response:
    """Deletes one version, or the whole document."""
    begin_write(session)
    document = _document(session, document_id)
    kind: DocumentKind = "cv" if document.kind == "cv" else "cover_letter"
    # Codex's answers repeat the text of its drafts. Nothing needs them once a draft is made.
    session.execute(
        update(AITask)
        .where(AITask.job_id == document.job_id, AITask.kind == TASKS[kind])
        .values(result_json=None)
    )
    chosen = Document.id == document.id
    if all_versions:
        chosen = (Document.job_id == document.job_id) & (Document.kind == kind)
    session.execute(delete(Document).where(chosen))
    session.commit()
    return Response(status_code=204)


@router.get("/documents/{document_id}/preview")
def preview_document(document_id: int, session: SessionDep) -> Preview:
    document = _document(session, document_id)
    content, photo = parse(document.kind, document.content_json), _photo(session)
    total, pictures, extracted = preview_with_text(content, photo)
    pages = [f"data:image/png;base64,{base64.b64encode(p).decode()}" for p in pictures]
    return Preview(extracted=extracted, total=total, pages=pages, room=room(content, photo))


@router.get("/documents/{document_id}/download")
def download_document(document_id: int, format: FileFormat, session: SessionDep) -> Response:
    document = _document(session, document_id)
    _, company = _job(session, document.job_id)
    content = parse(document.kind, document.content_json)
    title = f"{TITLES[document.kind]} {content.full_name}"
    make = to_pdf if format == "pdf" else to_docx
    data = make(content, title, _photo(session))
    name = file_name(content.full_name, TITLES[document.kind], company.name if company else "")
    return Response(
        data,
        media_type=MEDIA_TYPES[format],
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{quote(f'{name}.{format}')}",
            "Cache-Control": "no-store",
        },
    )
