"""Scores in the database and the API. All data is invented."""

import time

import feeds
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session
from test_discovery import app, check, jobs, sites  # noqa: F401
from test_matching import DEVELOPER, WISHES

from careerpilot.discovery.adapters import _countries
from careerpilot.matching import service
from careerpilot.matching.service import facts
from careerpilot.models import Job, Match


def save_profile(client, version=0, **changes):
    body = {"version": version, "profile": DEVELOPER | changes}
    assert client.put("/api/v1/profile", json=body).status_code == 200


def save_wishes(client, **changes):
    assert client.put("/api/v1/preferences", json=WISHES | changes).status_code == 200


def add(client, title="Software Engineer", **extra):
    body = {
        "title": title,
        "country": "Sri Lanka",
        "city": "Colombo",
        "description": "Python, React and SQL\n2 years of experience",
    } | extra
    response = client.post("/api/v1/jobs/import", json=body)
    assert response.status_code == 200, response.text
    return response.json()["id"]


def settle(client):
    """When this returns, no job waits for a score, whichever thread worked it out."""
    client.app.state.matching.update()


def test_no_scores_before_a_profile_is_confirmed(client):
    job_id = add(client)
    save_wishes(client)  # Preferences alone are not a profile.
    settle(client)
    assert jobs(client)["unscored"] is None
    assert jobs(client)["items"][0]["match"] is None
    detail = client.get(f"/api/v1/jobs/{job_id}").json()
    assert (detail["match"], detail["scoring"]) == (None, False)


def test_scores_follow_the_profile_and_preferences(client):
    job_id = add(client)
    save_profile(client)
    save_wishes(client)
    settle(client)
    page = jobs(client)
    assert page["unscored"] == 0
    first = page["items"][0]["match"]
    assert first["eligibility"] == "pass"
    detail = client.get(f"/api/v1/jobs/{job_id}").json()["match"]
    assert detail["score"] == first["score"]
    assert {skill["name"] for skill in detail["matched_skills"]} == {"Python", "React", "SQL"}
    assert len(detail["parts"]) == 6

    save_profile(client, version=1, skills=["Knitting"])
    settle(client)
    lower = jobs(client)["items"][0]["match"]["score"]
    assert lower < first["score"]
    save_wishes(client, roles=["Accountant"], eligibility={"countries": ["India"]})
    settle(client)
    last = jobs(client)["items"][0]["match"]
    assert last["score"] < lower
    assert last["eligibility"] == "fail"
    with Session(client.app.state.engine) as session:
        assert session.scalar(select(func.count(Match.id))) == 1


def test_the_background_thread_scores_without_being_asked(client):

    save_profile(client)
    add(client)
    deadline = time.monotonic() + 10
    while jobs(client)["unscored"] and time.monotonic() < deadline:
        time.sleep(0.02)
    assert jobs(client)["items"][0]["match"]


def test_only_outdated_scores_are_worked_out_again(client, monkeypatch):
    for number in range(3):
        add(client, f"Software Engineer {number}")
    save_profile(client)
    settle(client)
    matching = client.app.state.matching
    assert matching.update() == 0
    monkeypatch.setattr(service, "RULES_VERSION", 999)
    monkeypatch.setattr(service, "BATCH", 2)
    assert matching.update() == 3


def test_changes_during_scoring_are_noticed(client, monkeypatch):
    job_id = add(client)
    save_profile(client)
    settle(client)
    save_calls = []
    score = service.Matcher.score

    def slow_score(self, facts):
        """The user saves, and the advert changes, while the first score is worked out."""
        if not save_calls:
            save_calls.append(1)
            save_wishes(client, roles=["Accountant"])  # Fails if the database is locked.
        elif len(save_calls) == 1:
            save_calls.append(1)
            with Session(client.app.state.engine) as session:
                session.execute(update(Job).values(country="India"))
                session.commit()
        return score(self, facts)

    client.app.state.matching.stop()
    client.app.state.matching._stop.clear()  # Only this test's own call scores now.
    monkeypatch.setattr(service.Matcher, "score", slow_score)
    monkeypatch.setattr(service, "RULES_VERSION", 999)
    settle(client)
    match = client.get(f"/api/v1/jobs/{job_id}").json()["match"]
    assert match["eligibility"] == "fail"  # India, from the changed advert.
    preferences = next(part for part in match["parts"] if part["key"] == "preferences")
    assert any("Accountant" in r or "unlike" in r for r in preferences["reasons"])


def test_a_changed_advert_loses_its_old_score(app, sites):  # noqa: F811
    save_profile(app)
    check(app, "itpro")
    settle(app)
    sites.itpro[0] = feeds.itpro_item(1, "Software Engineer", body="<p>Kubernetes</p>")
    app.app.state.matching.stop()  # So that the state in between can be seen.
    check(app, "itpro")
    assert jobs(app)["unscored"] == 1


def test_filters_and_order(client):
    save_profile(client)
    save_wishes(client)
    ids = [add(client, title) for title in ("Accountant", "Software Engineer", "Web Developer")]
    settle(client)
    with Session(client.app.state.engine) as session:
        for job_id, score, state in zip(
            ids, (95, 60, 80), ("fail", "unknown", "pass"), strict=True
        ):
            session.execute(
                update(Match).where(Match.job_id == job_id).values(score=score, eligibility=state)
            )
        session.commit()

    def titles(**params):
        return [item["title"] for item in jobs(client, **params)["items"]]

    # The best score is not eligible, so it comes last.
    assert titles() == ["Web Developer", "Software Engineer", "Accountant"]
    assert titles(sort="found") == ["Web Developer", "Software Engineer", "Accountant"]
    assert titles(min_score=75) == ["Web Developer", "Accountant"]
    assert titles(min_score=75, hide_ineligible=True) == ["Web Developer"]
    assert jobs(client, min_score=75, hide_ineligible=True)["total"] == 1
    assert client.get("/api/v1/jobs", params={"min_score": 101}).status_code == 422
    assert client.get("/api/v1/dashboard").json()["strong_matches"] == 1


def test_jobs_without_a_score_come_after_scored_ones(client):
    save_profile(client)
    settle(client)
    add(client, "Software Engineer")
    settle(client)
    client.app.state.matching.stop()
    add(client, "Accountant")
    items = jobs(client)["items"]
    assert [item["match"] is None for item in items] == [False, True]
    assert jobs(client, hide_ineligible=True)["total"] == 2  # Unknown is not hidden.
    assert client.get(f"/api/v1/jobs/{items[1]['id']}").json()["scoring"] is True


def test_the_sources_country_list_decides(app, sites):  # noqa: F811
    text = "\U0001f1e8\U0001f1e6 Canada, \U0001f1e7\U0001f1f4 Bolivia (Plurinational State of), "
    text += "and \U0001f1f5\U0001f1ea Peru"
    assert _countries(text) == ("Canada", "Bolivia (Plurinational State of)", "Peru")
    assert _countries(None) is _countries("") is None
    sites.wwr = [feeds.wwr_item("a", "Example: Software Engineer", countries=text)]
    save_profile(app)
    save_wishes(app)
    check(app, "weworkremotely")
    settle(app)
    (item,) = jobs(app, country="other")["items"]
    assert item["location_text"] == "Anywhere in the World"
    assert item["match"]["eligibility"] == "fail"
    with Session(app.app.state.engine) as session:
        assert len(session.scalars(select(Job)).one().allowed_countries) == 3


def test_a_slower_thread_does_not_store_the_same_scores_again(client):
    save_profile(client)
    settle(client)
    job_id = add(client)
    settle(client)
    matching = client.app.state.matching
    with Session(matching.engine) as session:
        before = session.scalar(select(Match.id).where(Match.job_id == job_id))
        basis = matching._current(session)
        scored = {job_id: facts(session.get(Job, job_id))}
    assert matching._store(basis, scored, {job_id: basis.matcher.score(scored[job_id])}) == 0
    with Session(matching.engine) as session:
        assert session.scalar(select(Match.id).where(Match.job_id == job_id)) == before
