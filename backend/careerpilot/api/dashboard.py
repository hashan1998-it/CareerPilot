from datetime import datetime, timedelta

from fastapi import APIRouter
from pydantic import BaseModel
from sqlalchemy import func, select

from careerpilot.api.deps import SessionDep
from careerpilot.discovery.catalogue import MANUAL, ORDER, info
from careerpilot.discovery.records import SRI_LANKA
from careerpilot.models import (
    Application,
    DiscoveryRun,
    Job,
    Match,
    Profile,
    Reminder,
    Source,
    utcnow,
)

router = APIRouter()

STRONG_MATCH_SCORE = 75  # Provisional until matching is built and tuned in Phase 05.
WINDOW = timedelta(days=7)
ACTIVE_STATUSES = ("preparing", "applied", "screening", "assessment", "interview", "offer")


class SourceHealth(BaseModel):
    key: str
    name: str
    enabled: bool
    last_status: str | None
    last_run_at: datetime | None


class Dashboard(BaseModel):
    new_jobs: int
    strong_matches: int
    active_applications: int
    reminders_due: int
    sources: list[SourceHealth]


@router.get("/dashboard")
def dashboard(session: SessionDep) -> Dashboard:
    """New jobs are in Sri Lanka, from the last 7 days. Reminders are due by 7 days from now."""
    now = utcnow()

    new_jobs = select(func.count(Job.id)).where(
        Job.state == "active", Job.country == SRI_LANKA, Job.first_seen >= now - WINDOW
    )
    strong_matches = (
        select(func.count(Match.id))
        .join(Job, Job.id == Match.job_id)
        .where(
            Job.state == "active",
            Match.score >= STRONG_MATCH_SCORE,
            Match.eligibility != "fail",
            Match.profile_version == select(func.max(Profile.version)).scalar_subquery(),
        )
    )
    active_applications = select(func.count(Application.id)).where(
        Application.status.in_(ACTIVE_STATUSES)
    )
    reminders_due = select(func.count(Reminder.id)).where(
        Reminder.completed_at.is_(None), Reminder.due_at <= now + WINDOW
    )
    latest_run = select(func.max(DiscoveryRun.id)).group_by(DiscoveryRun.source_id)
    sources = session.execute(
        select(Source.key, Source.enabled, DiscoveryRun.status, DiscoveryRun.started_at)
        .outerjoin(
            DiscoveryRun,
            (DiscoveryRun.source_id == Source.id) & DiscoveryRun.id.in_(latest_run),
        )
        .where(Source.key != MANUAL)
    )
    return Dashboard(
        new_jobs=session.scalar(new_jobs) or 0,
        strong_matches=session.scalar(strong_matches) or 0,
        active_applications=session.scalar(active_applications) or 0,
        reminders_due=session.scalar(reminders_due) or 0,
        sources=[
            SourceHealth(
                key=key,
                name=info(key).name,
                enabled=enabled,
                last_status=status,
                last_run_at=started,
            )
            for key, enabled, status, started in sorted(
                sources, key=lambda row: ORDER.get(row[0], len(ORDER))
            )
        ],
    )
