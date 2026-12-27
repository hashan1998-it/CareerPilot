"""The approved job sources. Add employers here after checking that their board is public."""

from dataclasses import dataclass
from typing import Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from careerpilot.discovery.adapters import ADAPTERS, Adapter
from careerpilot.models import Source


@dataclass(frozen=True)
class SourceInfo:
    name: str
    homepage: str | None
    kind: Literal["feed", "employer", "manual"]
    adapter: Adapter | None = None
    board: str = ""


BOARDS = {
    "lever": "https://jobs.lever.co/",
    "smartrecruiters": "https://careers.smartrecruiters.com/",
    "greenhouse": "https://job-boards.greenhouse.io/",
}


def _employer(name: str, system: str, board: str) -> tuple[str, SourceInfo]:
    homepage = f"{BOARDS[system]}{board}"
    return f"{system}:{board}", SourceInfo(name, homepage, "employer", ADAPTERS[system], board)


MANUAL = "manual"
CATALOGUE: dict[str, SourceInfo] = dict(
    [
        ("itpro", SourceInfo("ITPro.lk", "https://itpro.lk/", "feed", ADAPTERS["itpro"])),
        _employer("Dijital Team", "lever", "dijital-team-pty-ltd"),
        _employer("IFS", "smartrecruiters", "IFS1"),
        _employer("Navitas", "smartrecruiters", "Navitas"),
        _employer("Q4", "smartrecruiters", "Q4US"),
        _employer("Bosch", "smartrecruiters", "BoschGroup"),
        _employer("INFUSE", "greenhouse", "infuse"),
        _employer("FreeBalance", "lever", "freebalance.com"),
        (
            "remoteok",
            SourceInfo("Remote OK", "https://remoteok.com/", "feed", ADAPTERS["remoteok"]),
        ),
        (
            "weworkremotely",
            SourceInfo(
                "We Work Remotely",
                "https://weworkremotely.com/",
                "feed",
                ADAPTERS["weworkremotely"],
            ),
        ),
        (MANUAL, SourceInfo("Added by you", None, "manual")),
    ]
)
ORDER = {key: position for position, key in enumerate(CATALOGUE)}


def info(key: str) -> SourceInfo:
    return CATALOGUE.get(key) or SourceInfo(key, None, "feed")


def add_missing_sources(session: Session) -> None:
    """New sources start turned on; the user's own choices are never changed."""
    known = set(session.scalars(select(Source.key)))
    session.add_all(Source(key=key) for key in CATALOGUE if key not in known)
