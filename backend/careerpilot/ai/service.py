"""The queue of AI tasks. One runs at a time, and only when the user asked for it."""

import hashlib
import json
import logging
import shutil
import threading
from datetime import timedelta
from pathlib import Path

from pydantic import ValidationError
from sqlalchemy import Engine, func, or_, select, update
from sqlalchemy.orm import Session

from careerpilot.ai.kinds import KINDS
from careerpilot.ai.provider import (
    AFFECTS_ALL,
    MESSAGES,
    AIError,
    Answer,
    Cancelled,
    ProblemCode,
    Provider,
    strict_schema,
)
from careerpilot.api.settings import read_settings
from careerpilot.db import begin_write
from careerpilot.documents.store import Draft, add_version
from careerpilot.errors import AppError
from careerpilot.models import AITask, utcnow

log = logging.getLogger(__name__)
ACTIVE = ("queued", "running")
DAY = timedelta(days=1)


def used_today(session: Session) -> int:
    """Requests in the last 24 hours, and those still waiting. Failed ones can cost quota too."""
    counted = or_(AITask.started_at > utcnow() - DAY, AITask.status == "queued")
    return session.scalar(select(func.count(AITask.id)).where(counted)) or 0


class AIService:
    def __init__(self, engine: Engine, provider: Provider, folder: Path) -> None:
        self.engine = engine
        self.provider = provider
        self._stop = threading.Event()
        self._wake = threading.Event()
        self._lock = threading.Lock()
        self._current: tuple[int, threading.Event] | None = None
        self._thread: threading.Thread | None = None
        shutil.rmtree(folder, ignore_errors=True)  # Left over from a crash.
        with Session(engine) as session:
            # It may have used quota already, so it is not repeated without the user. Tasks
            # that were still waiting simply continue.
            session.execute(
                update(AITask)
                .where(AITask.status == "running")
                .values(
                    status="failed",
                    error_code="interrupted",
                    error=MESSAGES["interrupted"],
                    ended_at=utcnow(),
                )
            )
            session.commit()

    def start(self) -> None:
        self._thread = threading.Thread(target=self._loop, name="ai", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._wake.set()
        with self._lock:
            if self._current:
                self._current[1].set()
        if self._thread:
            self._thread.join(timeout=10)

    # Used by the API

    def submit(
        self, session: Session, kind: str, job_id: int | None = None, fresh: bool = False
    ) -> AITask:
        """Queue a task, or return the same one if it is waiting or was answered before.

        `fresh` asks again even if there is an answer.
        """
        begin_write(session)
        settings = read_settings(session)
        if not settings.ai_enabled:
            raise AppError(409, "ai_off", "Turn on Codex in Settings first.")
        key = self.key(session, kind, job_id)
        usable = ACTIVE if fresh else (*ACTIVE, "completed")
        known = session.scalar(
            select(AITask)
            .where(AITask.input_hash == key, AITask.status.in_(usable))
            .order_by(AITask.id.desc())
            .limit(1)
        )
        if known:
            return known
        if used_today(session) >= settings.ai_daily_limit:
            raise AppError(
                429,
                "daily_limit",
                f"You have reached your own limit of {settings.ai_daily_limit} Codex requests "
                "in 24 hours. You can change it in Settings.",
            )
        task = AITask(kind=kind, job_id=job_id, input_hash=key)
        session.add(task)
        session.commit()
        self._wake.set()
        return task

    def key(self, session: Session, kind: str, job_id: int | None) -> str:
        """Identifies the question. It changes when the advert or the profile does."""
        return self._key(kind, KINDS[kind].data(session, job_id))

    def cancel(self, session: Session, task_id: int) -> AITask | None:
        begin_write(session)
        task = session.get(AITask, task_id)
        if task and task.status == "queued":
            task.status, task.ended_at = "cancelled", utcnow()
        session.commit()
        with self._lock:
            if self._current and self._current[0] == task_id:
                self._current[1].set()
        return task

    def cancel_all(self) -> None:
        with Session(self.engine) as session:
            for task_id in session.scalars(select(AITask.id).where(AITask.status.in_(ACTIVE))):
                with Session(self.engine) as other:
                    self.cancel(other, task_id)

    # The worker

    def _loop(self) -> None:
        while not self._stop.is_set():
            self._wake.clear()
            try:
                while self.run_next():
                    pass
            except Exception as exc:  # The thread must survive one bad moment.
                log.error("AI queue problem: %s", type(exc).__name__)
            self._wake.wait(3600)

    def run_next(self) -> bool:
        """Work on the oldest waiting task. False when there is none."""
        if self._stop.is_set():
            return False
        cancel = threading.Event()
        with Session(self.engine) as session:
            begin_write(session)
            task = session.scalar(
                select(AITask).where(AITask.status == "queued").order_by(AITask.id).limit(1)
            )
            if task is None:
                return False
            if not read_settings(session).ai_enabled:
                task.status, task.ended_at = "cancelled", utcnow()
                session.commit()
                return True
            task_id = task.id
            # Known before it is visible as running, so that cancelling always finds it.
            with self._lock:
                self._current = (task_id, cancel)
            task.status, task.started_at = "running", utcnow()
            session.commit()
        try:
            self._work(task_id, cancel)
        finally:
            with self._lock:
                self._current = None
        return True

    def _work(self, task_id: int, cancel: threading.Event) -> None:
        try:
            with Session(self.engine) as session:
                task = session.get_one(AITask, task_id)
                kind = KINDS[task.kind]
                data = kind.data(session, task.job_id)
                # The profile or the advert may have changed while the task was waiting.
                key = self._key(task.kind, data)
                to_draft = kind.prepare(session, task.job_id) if kind.prepare else None
            answer = self.provider.ask(
                kind.prompt(data), strict_schema(kind.output), cancel, kind.model, kind.effort
            )
            try:
                parsed = kind.output.model_validate_json(answer.text)
            except ValidationError as exc:
                raise AIError("malformed") from exc
            result = kind.check(data, parsed)
            draft = to_draft(result) if to_draft else None
        except Cancelled:
            if self._stop.is_set():
                self._fail(task_id, "interrupted")
            else:
                self._finish(task_id, status="cancelled")
        except AIError as exc:
            log.info("AI task %s failed: %s", task_id, exc.code)
            self._fail(task_id, exc.code)
        except Exception as exc:
            log.error("AI task %s failed: %s", task_id, type(exc).__name__)
            self._fail(task_id, "internal")
        else:
            self._finish(
                task_id,
                draft=draft,
                status="completed",
                input_hash=key,
                result_json=result,
                **_usage(answer),
            )

    def _fail(self, task_id: int, code: ProblemCode) -> None:
        self._finish(task_id, status="failed", error_code=code, error=MESSAGES[code])
        if code in AFFECTS_ALL:
            with Session(self.engine) as session:
                session.execute(
                    update(AITask)
                    .where(AITask.status == "queued")
                    .values(
                        status="failed", error_code=code, error=MESSAGES[code], ended_at=utcnow()
                    )
                )
                session.commit()

    def _finish(self, task_id: int, draft: Draft | None = None, **values: object) -> None:
        with Session(self.engine) as session:
            begin_write(session)
            session.execute(
                update(AITask)
                .where(AITask.id == task_id, AITask.status == "running")
                .values(ended_at=utcnow(), **values)
            )
            if draft:  # Together with the task, so that "completed" always means it is there.
                add_version(session, draft)
            session.commit()

    def _key(self, kind: str, data: dict[str, object]) -> str:
        model = KINDS[kind].model or self.provider.model
        parts = [kind, KINDS[kind].version, model, data]
        return hashlib.sha256(json.dumps(parts, sort_keys=True).encode()).hexdigest()


def _usage(answer: Answer) -> dict[str, int | None]:
    return {"input_tokens": answer.input_tokens, "output_tokens": answer.output_tokens}
