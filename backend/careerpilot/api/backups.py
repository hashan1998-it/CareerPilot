"""Backup and restore. See careerpilot/backups.py."""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Request
from pydantic import BaseModel

from careerpilot import backups
from careerpilot.config import Config
from careerpilot.errors import AppError

router = APIRouter()


class BackupRow(BaseModel):
    name: str
    reason: Literal["manual", "update", "restore", "damaged", "other"]
    created_at: datetime
    size: int


class Backups(BaseModel):
    folder: str
    restore_pending: bool  # It takes place at the next start.
    backups: list[BackupRow]  # Newest first.


def _config(request: Request) -> Config:
    config: Config = request.app.state.config
    return config


def _state(config: Config) -> Backups:
    return Backups(
        folder=str(config.backup_dir),
        restore_pending=backups.pending(config),
        backups=[
            BackupRow.model_validate(row, from_attributes=True)
            for row in backups.list_backups(config)
        ],
    )


@contextmanager
def _explained() -> Iterator[None]:
    try:
        yield
    except backups.BackupError as exc:
        raise AppError(409, "backup_problem", str(exc)) from exc


@router.get("/backups")
def read_backups(request: Request) -> Backups:
    return _state(_config(request))


@router.post("/backups", status_code=201)
def create(request: Request) -> Backups:
    with _explained():
        backups.create_backup(_config(request))
    return _state(_config(request))


@router.delete("/backups/{name}")
def remove(name: str, request: Request) -> Backups:
    with _explained():
        backups.delete_backup(_config(request), name)
    return _state(_config(request))


@router.post("/backups/{name}/restore")
def restore(name: str, request: Request) -> Backups:
    """Prepares it. Nothing changes until CareerPilot is started again."""
    with _explained():
        backups.prepare_restore(_config(request), name)
    return _state(_config(request))


@router.delete("/restore")
def cancel(request: Request) -> Backups:
    backups.cancel_restore(_config(request))
    return _state(_config(request))
