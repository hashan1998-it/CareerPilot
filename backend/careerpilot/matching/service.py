"""Keeps one up-to-date score per open job, worked out in a background thread."""

import hashlib
import json
import logging
import threading
from dataclasses import dataclass
from datetime import date

from sqlalchemy import ColumnElement, Engine, delete, func, or_, select
from sqlalchemy.orm import Session

from careerpilot.db import begin_write
from careerpilot.matching.score import RULES_VERSION, JobFacts, Matcher, Result
from careerpilot.models import Job, Match, Preferences, Profile
from careerpilot.profile.schema import PreferencesData, ProfileData

log = logging.getLogger(__name__)
BATCH = 50
STRONG_SCORE = 75


@dataclass(frozen=True)
class Basis:
    """What the scores depend on, apart from the job. A different key means they are outdated."""

    key: str
    version: int
    matcher: Matcher


def load_preferences(session: Session, profile_id: int | None) -> PreferencesData:
    saved = session.get(Preferences, profile_id) if profile_id else None
    if saved is None:
        return PreferencesData()
    return PreferencesData.model_validate(
        {
            "roles": saved.roles,
            "locations": saved.locations,
            "work_modes": saved.work_modes,
            "salary": saved.salary,
            "eligibility": saved.eligibility or {},
        }
    )


def _key(session: Session, today: date) -> tuple[str, Profile, PreferencesData] | None:
    """None until the user has confirmed a profile."""
    row = session.scalar(select(Profile).order_by(Profile.id).limit(1))
    if row is None or row.version == 0:
        return None
    preferences = load_preferences(session, row.id)
    # The month is included because the length of a current job grows.
    parts = [RULES_VERSION, today.strftime("%Y-%m"), row.verified_json, preferences.model_dump()]
    key = hashlib.sha256(json.dumps(parts, sort_keys=True).encode()).hexdigest()
    return key, row, preferences


def _outdated(key: str) -> ColumnElement[bool]:
    return or_(Match.id.is_(None), Match.basis != key)


def pending(session: Session) -> int | None:
    """How many open jobs still wait for a score. None without a confirmed profile."""
    found = _key(session, date.today())
    if found is None:
        return None
    return (
        session.scalar(
            select(func.count(Job.id))
            .outerjoin(Match, Match.job_id == Job.id)
            .where(Job.state == "active", _outdated(found[0]))
        )
        or 0
    )


def facts(job: Job) -> JobFacts:
    return JobFacts(
        title=job.title,
        description=job.description or "",
        country=job.country,
        city=job.city,
        location_text=job.location_text,
        allowed_countries=tuple(job.allowed_countries or ()),
        work_mode=job.work_mode,
        salary=job.salary_json,
    )


class MatchingService:
    def __init__(self, engine: Engine) -> None:
        self.engine = engine
        self._stop = threading.Event()
        self._wake = threading.Event()
        self._thread: threading.Thread | None = None
        self._basis: Basis | None = None

    def start(self) -> None:
        self._thread = threading.Thread(target=self._loop, name="matching", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._wake.set()
        if self._thread:
            self._thread.join(timeout=5)

    def request(self) -> None:
        """Call after the profile, the preferences or the jobs changed."""
        self._wake.set()

    def _loop(self) -> None:
        while not self._stop.is_set():
            self._wake.clear()
            try:
                self.update()
            except Exception as exc:  # The thread must survive one bad moment.
                log.error("Matching problem: %s", type(exc).__name__)
            self._wake.wait(3600)

    def update(self) -> int:
        """Score every open job whose score is missing or outdated."""
        done = 0
        while not self._stop.is_set():
            with Session(self.engine) as session:
                basis = self._current(session)
                if basis is None:
                    return done
                jobs = session.scalars(
                    select(Job)
                    .outerjoin(Match, Match.job_id == Job.id)
                    .where(Job.state == "active", _outdated(basis.key))
                    .order_by(Job.id.desc())
                    .limit(BATCH)
                ).all()
                waiting = {job.id: facts(job) for job in jobs}
            if not waiting:
                return done
            # This takes a while, so it happens without locking the database. Otherwise the
            # user could not save anything while many jobs are being scored.
            results = {job_id: basis.matcher.score(job) for job_id, job in waiting.items()}
            done += self._store(basis, waiting, results)
        return done

    def _store(self, basis: Basis, scored: dict[int, JobFacts], results: dict[int, Result]) -> int:
        with Session(self.engine) as session:
            begin_write(session)
            current = self._current(session)
            if current is None or current.key != basis.key:
                return 0  # The profile or preferences changed in the meantime.
            # Another thread may have stored the same scores already.
            jobs = session.scalars(
                select(Job)
                .outerjoin(Match, Match.job_id == Job.id)
                .where(Job.id.in_(scored), _outdated(basis.key))
            ).all()
            unchanged = [job.id for job in jobs if facts(job) == scored[job.id]]
            session.execute(delete(Match).where(Match.job_id.in_(unchanged)))
            session.add_all(
                Match(
                    job_id=job_id,
                    profile_version=basis.version,
                    basis=basis.key,
                    score=results[job_id].score,
                    eligibility=results[job_id].eligibility,
                    explanation_json=results[job_id].explanation.model_dump(),
                )
                for job_id in unchanged
            )
            session.commit()
            return len(unchanged)

    def _current(self, session: Session) -> Basis | None:
        today = date.today()
        found = _key(session, today)
        if found is None:
            return None
        key, row, preferences = found
        if self._basis is None or self._basis.key != key:
            profile = ProfileData.model_validate(row.verified_json)
            self._basis = Basis(key, row.version, Matcher(profile, preferences, today))
        return self._basis
