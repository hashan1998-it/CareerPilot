"""Versions of documents. Nothing is ever overwritten; only the user deletes."""

from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from careerpilot.documents.content import Content, DocumentKind
from careerpilot.models import Document


@dataclass(frozen=True)
class Draft:
    job_id: int
    kind: DocumentKind
    content: Content
    origin: str
    changes: dict[str, Any] | None = None


def newest(session: Session, job_id: int, kind: str) -> Document | None:
    return session.scalar(
        select(Document)
        .where(Document.job_id == job_id, Document.kind == kind)
        .order_by(Document.version.desc())
        .limit(1)
    )


def add_version(session: Session, draft: Draft) -> Document:
    """Call it with the write lock, and commit afterwards."""
    last = newest(session, draft.job_id, draft.kind)
    content = draft.content.model_dump(mode="json")
    if last and draft.origin == "edited" and last.content_json == content:
        return last
    document = Document(
        job_id=draft.job_id,
        kind=draft.kind,
        version=last.version + 1 if last else 1,
        content_json=content,
        origin=draft.origin,
        changes_json=draft.changes,
    )
    session.add(document)
    session.flush()
    return document
