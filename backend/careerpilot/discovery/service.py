"""Checks the job sources in one background thread.

Whether a source is due is worked out from the stored run history, so checks missed while the
PC was off or asleep are made up for at the next start, and a changed interval applies at once.
"""

import logging
import threading
from collections.abc import Callable
from datetime import datetime, timedelta

from sqlalchemy import Engine, func, select, update
from sqlalchemy.orm import Session

from careerpilot.api.settings import read_settings
from careerpilot.db import begin_write
from careerpilot.discovery.catalogue import ORDER, add_missing_sources, info
from careerpilot.discovery.fetch import Fetcher, FetchError, Stopped
from careerpilot.discovery.ingest import close_missing, expire_passed, ingest
from careerpilot.models import DiscoveryRun, JobSource, Source, utcnow

log = logging.getLogger(__name__)
TICK_SECONDS = 60
RETRY = timedelta(hours=1)
RECENT = timedelta(minutes=5)


def latest_runs(session: Session) -> dict[int, DiscoveryRun]:
    newest = select(func.max(DiscoveryRun.id)).group_by(DiscoveryRun.source_id)
    runs = session.scalars(select(DiscoveryRun).where(DiscoveryRun.id.in_(newest)))
    return {run.source_id: run for run in runs}


def next_check(run: DiscoveryRun | None, interval: timedelta) -> datetime | None:
    """None means as soon as possible."""
    if run is None or run.status == "interrupted":
        return None
    return run.started_at + (min(RETRY, interval) if run.status == "failed" else interval)


class DiscoveryService:
    def __init__(self, engine: Engine, on_jobs_changed: Callable[[], None]) -> None:
        self.engine = engine
        self._on_jobs_changed = on_jobs_changed
        self._stop = threading.Event()
        self._wake = threading.Event()
        self._lock = threading.Lock()
        self._requested: set[int] = set()
        self._current: int | None = None
        self._thread: threading.Thread | None = None
        self._fetcher = Fetcher(self._stop)
        with Session(engine) as session:
            begin_write(session)
            add_missing_sources(session)
            # Only one copy of CareerPilot runs, so nothing can really be running yet.
            session.execute(
                update(DiscoveryRun)
                .where(DiscoveryRun.status == "running")
                .values(status="interrupted", ended_at=utcnow())
            )
            session.commit()

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self) -> None:
        self._thread = threading.Thread(target=self._loop, name="discovery", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._wake.set()
        if self._thread:
            self._thread.join(timeout=5)
        self._fetcher.close()

    def request(self, source_ids: list[int]) -> None:
        with self._lock:
            self._requested.update(source_ids)
        self._wake.set()

    def activity(self, source_id: int) -> str:
        with self._lock:
            if self._current == source_id:
                return "running"
            return "waiting" if source_id in self._requested else "idle"

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                self._queue_due()
                while (source_id := self._take()) is not None:
                    try:
                        self.check(source_id)
                    finally:
                        with self._lock:
                            self._current = None
            except Stopped:
                return
            except Exception as exc:  # The thread must survive, or checks would silently end.
                log.error("Discovery problem: %s", type(exc).__name__)
            self._wake.wait(TICK_SECONDS)
            self._wake.clear()

    def _queue_due(self) -> None:
        now = utcnow()
        with Session(self.engine) as session:
            begin_write(session)
            expire_passed(session)
            interval = timedelta(hours=read_settings(session).discovery_interval_hours)
            runs = latest_runs(session)
            due = [
                source.id
                for source in session.scalars(select(Source).where(Source.enabled))
                if info(source.key).adapter
                and (next_check(runs.get(source.id), interval) or now) <= now
            ]
            session.commit()
        with self._lock:
            self._requested.update(due)

    def _take(self) -> int | None:
        if self._stop.is_set():
            return None
        with Session(self.engine) as session:
            keys = {source.id: source.key for source in session.scalars(select(Source))}
        with self._lock:
            waiting = sorted(self._requested, key=lambda id: ORDER.get(keys.get(id, ""), 99))
            if not waiting:
                return None
            self._requested.discard(waiting[0])
            self._current = waiting[0]
            return waiting[0]

    def check(self, source_id: int) -> None:
        """Read one source. A failure is recorded and never affects the other sources."""
        with Session(self.engine) as session:
            source = session.get(Source, source_id)
            if source is None or not source.enabled:
                return
            details = info(source.key)
            if details.adapter is None:
                return
            run = DiscoveryRun(source_id=source.id)
            session.add(run)
            session.commit()

            found = added = 0
            seen: set[str] = set()
            status, error = "succeeded", None
            try:
                known = frozenset(
                    external_id
                    for external_id in session.scalars(
                        select(JobSource.external_id).where(JobSource.source_id == source.id)
                    )
                    if external_id
                )
                session.rollback()  # Do not hold a read lock while waiting for the network.
                for record in details.adapter.read(self._fetcher, details.board, known):
                    if details.kind == "employer" and not record.company:
                        record = record.with_company(details.name)
                    begin_write(session)
                    found += 1
                    added += ingest(session, source, record)[1] == "added"
                    session.commit()
                    if record.external_id:
                        seen.add(record.external_id)
                if details.adapter.complete:
                    begin_write(session)
                    close_missing(session, source, seen)
                    session.commit()
            except FetchError as exc:
                status, error = "failed", str(exc)
            except Stopped:
                status = "interrupted"
                raise
            except Exception as exc:
                log.error("Source %s failed: %s", details.name, type(exc).__name__)
                status, error = "failed", "Something went wrong while reading this source."
            finally:
                session.rollback()
                begin_write(session)
                run.status, run.error, run.ended_at = status, error, utcnow()
                run.found, run.added = found, added
                session.commit()
                self._on_jobs_changed()
            log.info("Source %s %s: %d found, %d new", details.name, status, found, added)
