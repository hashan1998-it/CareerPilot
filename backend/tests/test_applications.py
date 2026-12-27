"""Saved jobs, applications, reminders and the checklist. All data is invented."""

from datetime import timedelta
from itertools import pairwise

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update
from sqlalchemy.orm import Session
from test_matching import DEVELOPER

from careerpilot.api.applications import Status
from careerpilot.app import create_app
from careerpilot.applications.checklist import Facts, Written, checklist
from careerpilot.models import APPLICATION_STATUSES, Application, Job, utcnow

API = "/api/v1"
ADVERT = "Python developer for ferries.\nSend your CV to jobs@example.com before Friday."


def add_job(client, title="Synthetic Engineer", **extra):
    body = {"title": title, "company": "Example Ltd", "description": ADVERT} | extra
    return client.post(f"{API}/jobs/import", json=body).json()["id"]


def start(client, job_id, status="saved"):
    response = client.post(f"{API}/applications", json={"job_id": job_id, "status": status})
    assert response.status_code == 201, response.text
    return response.json()


def edit(client, application_id, **changes):
    response = client.patch(f"{API}/applications/{application_id}", json=changes)
    assert response.status_code == 200, response.text
    return response.json()


def moves(application):
    return [(change["old_status"], change["new_status"]) for change in application["history"]]


def test_the_api_knows_every_status_of_the_database():
    assert Status.__args__ == APPLICATION_STATUSES


def test_every_status_is_recorded_and_survives_a_restart(config):
    path = APPLICATION_STATUSES[1:]
    with TestClient(create_app(config), base_url=config.url) as client:
        application = start(client, add_job(client))
        for status in path:
            application = edit(client, application["id"], status=status)
            assert application["status"] == status
    with TestClient(create_app(config), base_url=config.url) as client:
        saved = client.get(f"{API}/applications/{application['id']}").json()
    steps = [None, "saved", *path]
    assert moves(saved) == list(pairwise(steps))[::-1]
    assert saved["changed_at"] == saved["history"][0]["changed_at"]


def test_the_same_status_again_is_not_history(client):
    application = start(client, add_job(client))
    assert len(edit(client, application["id"], status="saved")["history"]) == 1


def test_the_day_of_applying(client):
    application = start(client, add_job(client), "preparing")
    key = application["id"]
    assert application["applied_at"] is None
    assert edit(client, key, status="applied")["applied_at"] is not None
    chosen = "2026-12-01T06:30:00Z"
    assert edit(client, key, applied_at=chosen)["applied_at"] == chosen
    assert edit(client, key, status="interview")["applied_at"] == chosen  # It stays.
    assert edit(client, key, status="saved")["applied_at"] is None
    assert edit(client, key, status="withdrawn")["applied_at"] is None  # Before applying.
    future = (utcnow() + timedelta(days=3)).isoformat()
    response = client.patch(f"{API}/applications/{key}", json={"applied_at": future})
    assert response.json()["details"] == [
        {"field": ["body", "applied_at"], "problem": "Choose today or an earlier date"}
    ]


def test_one_application_per_job(client):
    job_id = add_job(client)
    start(client, job_id)
    again = client.post(f"{API}/applications", json={"job_id": job_id})
    assert (again.status_code, again.json()["code"]) == (409, "conflict")
    assert client.post(f"{API}/applications", json={"job_id": 999}).status_code == 404


def test_notes_and_steps_are_kept_and_other_fields_untouched(client):
    key = start(client, add_job(client))["id"]
    edit(client, key, notes="Ask about Galle\n", done_steps=["cv", "advert", "cv"])
    saved = edit(client, key, status="preparing")
    assert saved["notes"] == "Ask about Galle\n"
    assert saved["done_steps"] == ["cv", "advert"]
    bad = client.patch(f"{API}/applications/{key}", json={"done_steps": ["submit"]})
    assert bad.status_code == 422


def test_the_job_list_shows_the_status(client):
    job_id, other = add_job(client, country="Sri Lanka"), add_job(client, "Baker")
    start(client, job_id, "applied")
    assert client.get(f"{API}/jobs").json()["items"][0]["application_status"] == "applied"
    assert client.get(f"{API}/jobs/{job_id}").json()["application_status"] == "applied"
    assert client.get(f"{API}/jobs/{other}").json()["application_status"] is None


def test_the_list_has_the_last_changed_first(client):
    first, second = (start(client, add_job(client, title)) for title in ("Baker", "Painter"))
    edit(client, first["id"], status="applied")
    with Session(client.app.state.engine) as session:
        session.execute(update(Job).where(Job.id == second["job_id"]).values(state="expired"))
        session.commit()
    rows = client.get(f"{API}/applications").json()
    assert [(row["job_title"], row["job_ended"]) for row in rows] == [
        ("Baker", False),
        ("Painter", True),
    ]


def test_reminders(client):
    application = start(client, add_job(client), "applied")
    key = application["id"]

    def add(days, note=""):
        due = (utcnow() + timedelta(days=days)).isoformat()
        body = {"application_id": key, "due_at": due, "note": note}
        return client.post(f"{API}/reminders", json=body).json()

    late, soon = add(20), add(2, " Follow up ")
    assert (soon["note"], soon["job_title"]) == ("Follow up", "Synthetic Engineer")
    assert [r["id"] for r in client.get(f"{API}/reminders").json()] == [soon["id"], late["id"]]
    assert client.get(f"{API}/applications").json()[0]["next_reminder"] == soon["due_at"]
    assert client.get(f"{API}/dashboard").json()["reminders_due"] == 1

    path = f"{API}/reminders/{soon['id']}"
    assert client.patch(path, json={"completed": True}).json()["completed_at"]
    assert client.get(f"{API}/dashboard").json()["reminders_due"] == 0
    detail = client.get(f"{API}/applications/{key}").json()
    assert [r["id"] for r in detail["reminders"]] == [late["id"], soon["id"]]  # Done ones last.
    assert client.patch(path, json={"completed": False}).json()["completed_at"] is None
    assert client.delete(path).status_code == 204
    assert client.delete(path).status_code == 404
    without_zone = {"application_id": key, "due_at": "2026-12-30T09:00:00"}
    assert client.post(f"{API}/reminders", json=without_zone).status_code == 422
    missing = {"application_id": 99, "due_at": soon["due_at"]}
    assert client.post(f"{API}/reminders", json=missing).status_code == 404


def test_removing_takes_history_and_reminders_but_not_the_job(client):
    job_id = add_job(client)
    key = start(client, job_id)["id"]
    body = {"application_id": key, "due_at": utcnow().isoformat()}
    client.post(f"{API}/reminders", json=body)
    assert client.delete(f"{API}/applications/{key}").status_code == 204
    assert client.get(f"{API}/reminders").json() == []
    assert client.get(f"{API}/applications/{key}").status_code == 404
    assert client.get(f"{API}/jobs/{job_id}/application").json()["application"] is None
    assert moves(start(client, job_id)) == [(None, "saved")]
    with Session(client.app.state.engine) as session:
        assert len(session.scalars(select(Application)).all()) == 1


# Checklist


def steps_of(**changes):
    facts = {"description": "", "ended": False, "expires_at": None, "listings": [], "checks": []}
    return {step.id: step for step in checklist(Facts(**facts | changes))}


@pytest.mark.parametrize(
    ("key", "url", "expected"),
    [
        ("itpro", "https://itpro.lk/job/1/", "Open the advert on ITPro.lk and follow"),
        ("lever:freebalance.com", "https://jobs.lever.co/x", "This is FreeBalance's own job board"),
        ("remoteok", "https://remoteok.com/1", "Look the employer up"),
        ("manual", "https://lk.linkedin.com/jobs/1", "Open the advert on LinkedIn"),
        ("manual", "https://notlinkedin.com/jobs/1", "Open the original listing"),
        ("manual", None, "No web address is saved"),
    ],
)
def test_the_way_to_apply_depends_on_the_source(key, url, expected):
    step = steps_of(listings=[(key, url)])["send"]
    assert expected in step.points[0]
    assert [link.url for link in step.links] == ([url] if url else [])


def test_the_advert_is_quoted_not_obeyed():
    text = (
        "We build ferries. Send your CV to jobs@example.com with the code F7 in the subject line.\n"
        "A refundable training deposit is payable.\n• Knowledge of accounts payable"
    )
    steps = steps_of(description=text)
    assert steps["send"].quotes == [
        "Send your CV to jobs@example.com with the code F7 in the subject line."
    ]
    assert any("jobs@example.com" in point for point in steps["send"].points)
    assert steps["conditions"].quotes == ["A refundable training deposit is payable."]
    assert "Do not pay" in steps["conditions"].warnings[0]
    assert steps_of(description="Accounts payable. Deposit products.")["conditions"].warnings == []
    long = steps_of(description="Send your CV " + "x" * 500)["send"].quotes[0]
    assert len(long) == 241


def test_conditions_and_documents():
    checks = [
        {"status": "fail", "reason": "Only for Canada.", "quote": None},
        {"status": "unknown", "reason": "It mentions a licence.", "quote": "Driving licence"},
        {"status": "pass", "reason": "In your country.", "quote": None},
    ]
    steps = steps_of(checks=checks, documents={"cv": Written(3, ["Check the 9."])}, ended=True)
    assert steps["conditions"].warnings == ["Only for Canada."]
    assert steps["conditions"].points == ["It mentions a licence."]
    assert steps["conditions"].quotes == ["Driving licence"]
    assert steps["cv"].points[0].startswith("Version 3 is ready")
    assert steps["cv"].warnings == ["Check the 9."]
    assert "no cover letter" in steps["cover_letter"].points[0]
    assert "has closed" in steps["advert"].warnings[0]
    assert "Save your profile" in steps_of(checks=None)["conditions"].points[0]


def test_the_checklist_of_a_stored_job(client):
    job_id = add_job(client)
    client.put(f"{API}/profile", json={"version": 0, "profile": DEVELOPER})
    client.app.state.matching.update()
    client.post(f"{API}/jobs/{job_id}/documents", json={"kind": "cv"})
    client.post(f"{API}/jobs/{job_id}/documents", json={"kind": "cover_letter"})
    body = client.get(f"{API}/jobs/{job_id}/application").json()
    steps = {step["id"]: step for step in body["steps"]}
    assert list(steps) == ["advert", "conditions", "cv", "cover_letter", "send", "record"]
    assert steps["cv"]["points"][0].startswith("Version 1 is ready")
    assert steps["cover_letter"]["warnings"]  # The gaps that the user has to fill in.
    assert client.get(f"{API}/jobs/999/application").status_code == 404
