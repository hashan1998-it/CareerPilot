from typing import Literal

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from careerpilot.config import BUILD
from careerpilot.db import current_revision

router = APIRouter()


class Health(BaseModel):
    app: Literal["careerpilot"] = "careerpilot"
    version: str
    build: str
    status: Literal["ok", "degraded"]
    database: Literal["ok", "unavailable"]
    schema_revision: str | None


@router.get("/health", responses={503: {"model": Health}})
def health(request: Request, response: Response) -> Health:
    engine = request.app.state.engine
    version = request.app.version
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1 FROM settings LIMIT 1"))
        revision = current_revision(engine)
    except SQLAlchemyError:
        response.status_code = 503
        return Health(
            version=version,
            build=BUILD,
            status="degraded",
            database="unavailable",
            schema_revision=None,
        )
    return Health(
        version=version, build=BUILD, status="ok", database="ok", schema_revision=revision
    )
