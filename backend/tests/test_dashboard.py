from datetime import timedelta

from sqlalchemy.orm import Session

from careerpilot.models import (
    Application,
    DiscoveryRun,
    Job,
    Match,
    Profile,
    Reminder,
    Source,
    utcnow,
)


def test_empty_database(client):
    assert client.get("/api/v1/dashboard").json() == {
        "new_jobs": 0,
        "strong_matches": 0,
        "active_applications": 0,
        "reminders_due": 0,
        "sources": [],
    }


def test_counts_only_what_needs_attention(client):
    now = utcnow()
    day = timedelta(days=1)
    with Session(client.app.state.engine) as session:
        jobs = [
            Job(title="new"),
            Job(title="also new"),
            Job(title="new but expired", state="expired"),
            Job(title="old", first_seen=now - 8 * day),
        ]
        session.add_all([*jobs, Profile(verified_json={}, version=2)])
        session.flush()

        def match(job, score=90, version=2, **extra):
            return Match(
                job_id=job.id, score=score, profile_version=version, explanation_json={}, **extra
            )

        applied = Application(job_id=jobs[0].id, status="applied")
        session.add_all(
            [
                match(jobs[0], score=75),
                match(jobs[1], score=74.9),
                match(jobs[1], version=1),
                match(jobs[2]),
                match(jobs[3], eligibility="fail"),
                applied,
                Application(job_id=jobs[1].id, status="saved"),
                Application(job_id=jobs[2].id, status="rejected"),
            ]
        )
        session.flush()
        session.add_all(
            [
                Reminder(application_id=applied.id, due_at=now - day),
                Reminder(application_id=applied.id, due_at=now + 6 * day),
                Reminder(application_id=applied.id, due_at=now + 8 * day),
                Reminder(application_id=applied.id, due_at=now - day, completed_at=now),
            ]
        )
        session.commit()
    body = client.get("/api/v1/dashboard").json()
    assert (body["new_jobs"], body["strong_matches"]) == (2, 1)
    assert (body["active_applications"], body["reminders_due"]) == (1, 2)


def test_sources_show_their_latest_run(client):
    now = utcnow()
    with Session(client.app.state.engine) as session:
        ran, never = Source(key="a-ran"), Source(key="b-never", enabled=False)
        session.add_all([ran, never])
        session.flush()
        session.add(DiscoveryRun(source_id=ran.id, status="succeeded", started_at=now))
        session.flush()
        session.add(DiscoveryRun(source_id=ran.id, status="failed", started_at=now))
        session.commit()
    first, second = client.get("/api/v1/dashboard").json()["sources"]
    assert (first["key"], first["last_status"]) == ("a-ran", "failed")
    assert first["last_run_at"].endswith("Z")
    assert second == {
        "key": "b-never",
        "enabled": False,
        "last_status": None,
        "last_run_at": None,
    }
