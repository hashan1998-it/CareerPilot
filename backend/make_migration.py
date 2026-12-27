"""Developer tool: python make_migration.py "message" writes a migration from model changes."""

import sys
import tempfile
from pathlib import Path

from alembic import command

from careerpilot.config import Config
from careerpilot.db import alembic_config, make_engine, migrate

with tempfile.TemporaryDirectory() as folder:
    config = Config(data_dir=Path(folder))
    engine = make_engine(config.db_path)
    cfg = alembic_config()
    if any((Path(__file__).parent / "careerpilot/migrations/versions").glob("*.py")):
        migrate(engine, config)
    with engine.begin() as connection:
        cfg.attributes["connection"] = connection
        command.revision(cfg, message=sys.argv[1], autogenerate=True, rev_id=sys.argv[2])
    engine.dispose()
