from collections.abc import Iterator
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from careerpilot.models import Setting

router = APIRouter()


class AppSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")
    theme: Literal["system", "light", "dark"] = "system"
    discovery_interval_hours: int = Field(default=4, ge=1, le=168)


def get_session(request: Request) -> Iterator[Session]:
    with Session(request.app.state.engine) as session:
        yield session


SessionDep = Annotated[Session, Depends(get_session)]


@router.get("/settings")
def read_settings(session: SessionDep) -> AppSettings:
    stored = {row.key: row.value for row in session.scalars(select(Setting))}
    known = {key: stored[key] for key in AppSettings.model_fields if key in stored}
    return AppSettings.model_validate(known)


@router.put("/settings")
def replace_settings(settings: AppSettings, session: SessionDep) -> AppSettings:
    for key, value in settings.model_dump().items():
        session.merge(Setting(key=key, value=value))
    session.commit()
    return settings
