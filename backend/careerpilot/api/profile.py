from datetime import datetime
from typing import Any

from fastapi import APIRouter, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from careerpilot.api.deps import SessionDep
from careerpilot.errors import AppError
from careerpilot.models import Preferences, Profile
from careerpilot.profile.extract import MAX_FILE_BYTES, extract_text
from careerpilot.profile.parse import Draft, parse_cv
from careerpilot.profile.schema import PreferencesData, ProfileData, WorkEligibility

router = APIRouter()


class SavedProfile(BaseModel):
    """Version 0 with no profile means that nothing has been confirmed yet."""

    version: int
    updated_at: datetime | None
    profile: ProfileData | None


class ProfileUpdate(BaseModel):
    version: int = Field(ge=0, description="The version this edit started from")
    profile: ProfileData


def _row(session: Session) -> Profile | None:
    return session.scalar(select(Profile).order_by(Profile.id).limit(1))


def _row_for_update(session: Session) -> Profile:
    row = _row(session)
    if row is None:
        row = Profile(verified_json={}, version=0)
        session.add(row)
        session.flush()
    return row


def _saved(row: Profile | None) -> SavedProfile:
    if row is None or row.version == 0:
        return SavedProfile(version=0, updated_at=None, profile=None)
    return SavedProfile(
        version=row.version,
        updated_at=row.updated_at,
        profile=ProfileData.model_validate(row.verified_json),
    )


@router.get("/profile")
def read_profile(session: SessionDep) -> SavedProfile:
    return _saved(_row(session))


@router.put("/profile")
def save_profile(update: ProfileUpdate, session: SessionDep) -> SavedProfile:
    """Save facts the user has confirmed. The version changes only when the facts do."""
    session.connection().exec_driver_sql("BEGIN IMMEDIATE")
    row = _row_for_update(session)
    if row.version != update.version:
        raise AppError(
            409,
            "conflict",
            "Your profile was changed somewhere else, for example in another tab. "
            "Reload the page to see the latest version.",
        )
    facts: dict[str, Any] = update.profile.model_dump(mode="json")
    if facts != row.verified_json:
        row.verified_json = facts
        row.version += 1
    session.commit()
    return _saved(row)


@router.post("/profile/import")
def import_cv(file: UploadFile) -> Draft:
    """Read a CV and propose a draft. Nothing is saved, including the file."""
    data = file.file.read(MAX_FILE_BYTES + 1)
    if len(data) > MAX_FILE_BYTES:
        raise AppError(413, "too_large", "Choose a file smaller than 10 MB.")
    extracted = extract_text(data)
    draft = parse_cv(extracted.text)
    draft.warnings[:0] = extracted.warnings
    return draft


@router.get("/preferences")
def read_preferences(session: SessionDep) -> PreferencesData:
    row = _row(session)
    saved = session.get(Preferences, row.id) if row else None
    if saved is None:
        return PreferencesData()
    return PreferencesData.model_validate(
        {
            "roles": saved.roles,
            "locations": saved.locations,
            "work_modes": saved.work_modes,
            "salary": saved.salary,
            "eligibility": saved.eligibility or WorkEligibility(),
        }
    )


@router.put("/preferences")
def save_preferences(preferences: PreferencesData, session: SessionDep) -> PreferencesData:
    session.connection().exec_driver_sql("BEGIN IMMEDIATE")
    row = _row_for_update(session)
    session.merge(Preferences(profile_id=row.id, **preferences.model_dump(mode="json")))
    session.commit()
    return preferences
