"""Database schema (docs/DATABASE.md). Unknown values are stored as NULL or 'unknown'."""

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import (
    JSON,
    CheckConstraint,
    DateTime,
    Dialect,
    ForeignKey,
    MetaData,
    TypeDecorator,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

ELIGIBILITY = ("pass", "fail", "unknown")
WORK_MODES = ("onsite", "hybrid", "remote", "unknown")
JOB_STATES = ("active", "expired", "archived")
RUN_STATUSES = ("running", "succeeded", "failed", "interrupted")
TASK_STATUSES = ("queued", "running", "failed", "cancelled", "completed")
ANALYSIS_KINDS = ("job", "company")
DOCUMENT_KINDS = ("cv", "cover_letter")
DOCUMENT_ORIGINS = ("profile", "codex", "edited")
APPLICATION_STATUSES = (
    "saved", "preparing", "applied", "screening", "assessment", "interview",
    "offer", "accepted", "rejected", "withdrawn", "expired", "no_response",
)  # fmt: skip


class UTCDateTime(TypeDecorator[datetime]):
    """Stores UTC; rejects naive values so local times cannot slip in."""

    impl = DateTime
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:
            raise ValueError("Datetimes must be timezone-aware")
        return value.astimezone(UTC).replace(tzinfo=None)

    def process_result_value(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        return None if value is None else value.replace(tzinfo=UTC)


def utcnow() -> datetime:
    return datetime.now(UTC)


def one_of(column: str, values: tuple[str, ...]) -> CheckConstraint:
    allowed = ", ".join(f"'{value}'" for value in values)
    return CheckConstraint(f"{column} IN ({allowed})", name=column)


class Base(DeclarativeBase):
    type_annotation_map = {  # noqa: RUF012
        datetime: UTCDateTime,
        dict[str, Any]: JSON,
        list[str]: JSON,
    }
    metadata = MetaData(
        naming_convention={
            "ix": "ix_%(table_name)s_%(column_0_N_name)s",
            "uq": "uq_%(table_name)s_%(column_0_N_name)s",
            "ck": "ck_%(table_name)s_%(constraint_name)s",
            "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
            "pk": "pk_%(table_name)s",
        }
    )


class Profile(Base):
    __tablename__ = "profile"
    id: Mapped[int] = mapped_column(primary_key=True)
    verified_json: Mapped[dict[str, Any]]
    version: Mapped[int] = mapped_column(default=1)
    photo: Mapped[bytes | None]  # See careerpilot/profile/photo.py.
    updated_at: Mapped[datetime] = mapped_column(default=utcnow, onupdate=utcnow)


class Preferences(Base):
    __tablename__ = "preferences"
    profile_id: Mapped[int] = mapped_column(
        ForeignKey("profile.id", ondelete="CASCADE"), primary_key=True
    )
    roles: Mapped[list[str]] = mapped_column(default=list)
    locations: Mapped[list[str]] = mapped_column(default=list)
    work_modes: Mapped[list[str]] = mapped_column(default=list)
    salary: Mapped[dict[str, Any] | None]
    eligibility: Mapped[dict[str, Any] | None]


class Company(Base):
    __tablename__ = "companies"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(index=True)
    domain: Mapped[str | None]


class Source(Base):
    __tablename__ = "sources"
    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(unique=True)
    enabled: Mapped[bool] = mapped_column(default=True)
    config_json: Mapped[dict[str, Any]] = mapped_column(default=dict)


class Job(Base):
    __tablename__ = "jobs"
    __table_args__ = (one_of("work_mode", WORK_MODES), one_of("state", JOB_STATES))
    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int | None] = mapped_column(ForeignKey("companies.id"), index=True)
    title: Mapped[str]
    description: Mapped[str | None]
    country: Mapped[str | None] = mapped_column(index=True)
    city: Mapped[str | None]
    location_text: Mapped[str | None]  # The source's own words, such as "US Only".
    allowed_countries: Mapped[list[str] | None]  # Where applicants may be, if the source lists it.
    work_mode: Mapped[str] = mapped_column(default="unknown")
    employment_type: Mapped[str | None]
    salary_json: Mapped[dict[str, Any] | None]
    published_at: Mapped[datetime | None] = mapped_column(index=True)
    expires_at: Mapped[datetime | None]
    first_seen: Mapped[datetime] = mapped_column(default=utcnow)
    last_seen: Mapped[datetime] = mapped_column(default=utcnow)
    state: Mapped[str] = mapped_column(default="active", index=True)


class JobSource(Base):
    __tablename__ = "job_sources"
    __table_args__ = (UniqueConstraint("source_id", "external_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), index=True)
    source_id: Mapped[int] = mapped_column(ForeignKey("sources.id"))
    external_id: Mapped[str | None]
    url: Mapped[str | None]
    normalized_url: Mapped[str | None] = mapped_column(unique=True)
    content_hash: Mapped[str]
    # Successful full checks in a row that no longer listed this job.
    missed: Mapped[int] = mapped_column(default=0, server_default="0")


class DiscoveryRun(Base):
    __tablename__ = "discovery_runs"
    __table_args__ = (one_of("status", RUN_STATUSES),)
    id: Mapped[int] = mapped_column(primary_key=True)
    source_id: Mapped[int] = mapped_column(ForeignKey("sources.id"), index=True)
    status: Mapped[str] = mapped_column(default="running")
    started_at: Mapped[datetime] = mapped_column(default=utcnow)
    ended_at: Mapped[datetime | None]
    error: Mapped[str | None]
    found: Mapped[int | None]
    added: Mapped[int | None]


class Match(Base):
    __tablename__ = "matches"
    __table_args__ = (
        UniqueConstraint("job_id", "profile_version"),
        one_of("eligibility", ELIGIBILITY),
        CheckConstraint("score BETWEEN 0 AND 100", name="score"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"))
    profile_version: Mapped[int]
    score: Mapped[float] = mapped_column(index=True)
    eligibility: Mapped[str] = mapped_column(default="unknown")
    explanation_json: Mapped[dict[str, Any]]
    # Identifies the profile, preferences and rules that were used.
    basis: Mapped[str] = mapped_column(default="", server_default="")


class Analysis(Base):
    __tablename__ = "analyses"
    __table_args__ = (one_of("kind", ANALYSIS_KINDS),)
    id: Mapped[int] = mapped_column(primary_key=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str]
    input_hash: Mapped[str]
    result_json: Mapped[dict[str, Any]]
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


class Application(Base):
    __tablename__ = "applications"
    __table_args__ = (one_of("status", APPLICATION_STATUSES),)
    id: Mapped[int] = mapped_column(primary_key=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id"), unique=True)
    status: Mapped[str] = mapped_column(default="saved", index=True)
    applied_at: Mapped[datetime | None]
    notes: Mapped[str | None]
    # The steps of the checklist that the user has ticked.
    done_steps: Mapped[list[str]] = mapped_column(default=list, server_default="[]")


class StatusHistory(Base):
    __tablename__ = "status_history"
    __table_args__ = (
        one_of("old_status", APPLICATION_STATUSES),
        one_of("new_status", APPLICATION_STATUSES),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    application_id: Mapped[int] = mapped_column(
        ForeignKey("applications.id", ondelete="CASCADE"), index=True
    )
    old_status: Mapped[str | None]
    new_status: Mapped[str]
    changed_at: Mapped[datetime] = mapped_column(default=utcnow)


class Document(Base):
    """One version. Versions are never changed, only deleted; an edit adds a new one."""

    __tablename__ = "documents"
    __table_args__ = (
        UniqueConstraint("job_id", "kind", "version"),
        one_of("kind", DOCUMENT_KINDS),
        one_of("origin", DOCUMENT_ORIGINS),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id"))
    kind: Mapped[str]
    version: Mapped[int] = mapped_column(default=1)
    content_json: Mapped[dict[str, Any]]
    origin: Mapped[str]
    # For a draft by Codex: what it reworded, so that the user can compare.
    changes_json: Mapped[dict[str, Any] | None]
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


class Interview(Base):
    __tablename__ = "interviews"
    id: Mapped[int] = mapped_column(primary_key=True)
    application_id: Mapped[int] = mapped_column(
        ForeignKey("applications.id", ondelete="CASCADE"), index=True
    )
    scheduled_at: Mapped[datetime | None]
    notes: Mapped[str | None]


class MockInterview(Base):
    """A written practice interview. The feedback on it is in ai_tasks."""

    __tablename__ = "mock_interviews"
    id: Mapped[int] = mapped_column(primary_key=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), index=True)
    content_json: Mapped[dict[str, Any]]  # {"items": [{question, kind, tip, answer}]}
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


class Reminder(Base):
    __tablename__ = "reminders"
    id: Mapped[int] = mapped_column(primary_key=True)
    application_id: Mapped[int] = mapped_column(
        ForeignKey("applications.id", ondelete="CASCADE"), index=True
    )
    due_at: Mapped[datetime] = mapped_column(index=True)
    note: Mapped[str] = mapped_column(default="", server_default="")
    completed_at: Mapped[datetime | None]


class AITask(Base):
    __tablename__ = "ai_tasks"
    __table_args__ = (one_of("status", TASK_STATUSES),)
    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str]
    job_id: Mapped[int | None] = mapped_column(
        ForeignKey("jobs.id", ondelete="CASCADE"), index=True
    )
    status: Mapped[str] = mapped_column(default="queued", index=True)
    input_hash: Mapped[str] = mapped_column(index=True)
    result_json: Mapped[dict[str, Any] | None]
    error: Mapped[str | None]
    error_code: Mapped[str | None]
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    started_at: Mapped[datetime | None]
    ended_at: Mapped[datetime | None]
    input_tokens: Mapped[int | None]
    output_tokens: Mapped[int | None]


class Setting(Base):
    __tablename__ = "settings"
    key: Mapped[str] = mapped_column(primary_key=True)
    value: Mapped[Any] = mapped_column(JSON)
