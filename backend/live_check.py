"""Developer tool: python live_check.py reads every real job source once into a temporary database.

It contacts the job sites, so it is never part of the automatic checks.
"""

import sys
import tempfile
from collections import Counter
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from careerpilot.app import create_app
from careerpilot.config import Config
from careerpilot.discovery.catalogue import info
from careerpilot.models import DiscoveryRun, Job, Source

folder = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(tempfile.mkdtemp())
app = create_app(Config(data_dir=folder))
with Session(app.state.engine) as session:
    sources = {source.id: source.key for source in session.scalars(select(Source))}
for source_id in sources:
    app.state.discovery.check(source_id)
with Session(app.state.engine) as session:
    for run in session.scalars(select(DiscoveryRun)):
        seconds = (run.ended_at - run.started_at).seconds if run.ended_at else "?"
        name = info(sources[run.source_id]).name
        print(f"{name:20} {run.status} found={run.found} new={run.added} {seconds}s {run.error}")
    jobs = session.scalars(select(Job)).all()
    print("Jobs:", len(jobs), Counter(job.country for job in jobs))
    print("Work modes:", Counter(job.work_mode for job in jobs))
    print("Without description:", sum(not job.description for job in jobs))
print("Database:", folder)
