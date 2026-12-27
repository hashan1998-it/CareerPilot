from typing import Literal

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from careerpilot.api.deps import SessionDep
from careerpilot.models import Setting

router = APIRouter()


class AppSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")
    theme: Literal["system", "light", "dark"] = "system"
    discovery_interval_hours: int = Field(default=4, ge=1, le=168)
    ai_enabled: bool = False  # Also the consent to send text to Codex.
    ai_daily_limit: int = Field(default=20, ge=1, le=200)


@router.get("/settings")
def read_settings(session: SessionDep) -> AppSettings:
    stored = {row.key: row.value for row in session.scalars(select(Setting))}
    known = {key: stored[key] for key in AppSettings.model_fields if key in stored}
    return AppSettings.model_validate(known)


@router.put("/settings")
def replace_settings(settings: AppSettings, request: Request, session: SessionDep) -> AppSettings:
    for key, value in settings.model_dump().items():
        session.merge(Setting(key=key, value=value))
    session.commit()
    if not settings.ai_enabled:
        request.app.state.ai.cancel_all()
    return settings
