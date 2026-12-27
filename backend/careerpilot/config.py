"""Startup configuration. User-editable preferences live in the database instead."""

import hashlib
import os
from dataclasses import dataclass, field
from pathlib import Path

HOST = "127.0.0.1"  # Localhost only by design, so this is deliberately not configurable.
DEFAULT_PORT = 8765
REPO_ROOT = Path(__file__).resolve().parents[2]


def _build() -> str:
    code = hashlib.sha256()
    for file in sorted(Path(__file__).parent.rglob("*.py")):
        code.update(file.read_bytes())
    return code.hexdigest()[:12]


BUILD = _build()  # Tells a running copy apart from the code that is installed now.


def _default_data_dir() -> Path:
    local = os.environ.get("LOCALAPPDATA")
    return Path(local) / "CareerPilot" if local else Path.home() / ".careerpilot"


@dataclass(frozen=True)
class Config:
    data_dir: Path = field(default_factory=_default_data_dir)
    port: int = DEFAULT_PORT
    static_dir: Path = REPO_ROOT / "frontend" / "dist"
    dev_origins: frozenset[str] = frozenset()
    discovery: bool = False  # Checks job sources in the background.

    @classmethod
    def from_env(cls) -> "Config":
        raw_port = os.environ.get("CAREERPILOT_PORT", str(DEFAULT_PORT))
        if not raw_port.isdigit() or not 1024 <= int(raw_port) <= 65535:
            raise ValueError("CAREERPILOT_PORT must be a number from 1024 to 65535")
        data_dir = os.environ.get("CAREERPILOT_DATA_DIR")
        origins = os.environ.get("CAREERPILOT_DEV_ORIGINS", "")
        return cls(
            data_dir=Path(data_dir).expanduser().resolve() if data_dir else _default_data_dir(),
            port=int(raw_port),
            discovery=os.environ.get("CAREERPILOT_DISCOVERY", "on") != "off",
            dev_origins=frozenset(o.strip() for o in origins.split(",") if o.strip()),
        )

    @property
    def db_path(self) -> Path:
        return self.data_dir / "careerpilot.db"

    @property
    def backup_dir(self) -> Path:
        return self.data_dir / "backups"

    @property
    def restore_path(self) -> Path:
        """A checked copy of a backup that replaces the database at the next start."""
        return self.data_dir / "restore.db"

    @property
    def log_dir(self) -> Path:
        return self.data_dir / "logs"

    @property
    def ai_dir(self) -> Path:
        return self.data_dir / "ai-tasks"

    @property
    def url(self) -> str:
        return f"http://{HOST}:{self.port}"

    @property
    def allowed_hosts(self) -> frozenset[str]:
        return frozenset({f"{HOST}:{self.port}", f"localhost:{self.port}"})

    @property
    def allowed_origins(self) -> frozenset[str]:
        return frozenset(f"http://{host}" for host in self.allowed_hosts) | self.dev_origins
