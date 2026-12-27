import threading
import time
from datetime import timedelta

import feeds
import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from careerpilot.app import create_app
from careerpilot.config import Config
from careerpilot.discovery import fetch
from careerpilot.discovery.adapters import ADAPTERS
from careerpilot.discovery.fetch import Fetcher, FetchError, Stopped
from careerpilot.discovery.ingest import company_key
from careerpilot.discovery.records import html_to_text, normalize_url, web_url
from careerpilot.models import DiscoveryRun, Job, JobSource, Source, utcnow

LEVER = "lever:dijital-team-pty-ltd"
SMART = "smartrecruiters:IFS1"


@pytest.fixture
def sites(monkeypatch):
    fake = feeds.FakeSites()
    monkeypatch.setattr(fetch, "transport", httpx.MockTransport(fake))
    monkeypatch.setattr(fetch, "HOSTS", dict.fromkeys(fetch.HOSTS, 0.0))
    monkeypatch.setattr(fetch, "RETRY_AFTER_SECONDS", (0.0, 0.0))
    return fake


@pytest.fixture
def app(sites, client):
    return client  # The client must be created after the fake sites are in place.


def check(client, *keys):
    app = client.app
    with Session(app.state.engine) as session:
        ids = {source.key: source.id for source in session.scalars(select(Source))}
    for key in keys:
        app.state.discovery.check(ids[key])


def jobs(client, **params):
    response = client.get("/api/v1/jobs", params=params)
    assert response.status_code == 200, response.text
    return response.json()


def source(client, key):
    return next(item for item in client.get("/api/v1/sources").json() if item["key"] == key)


def read(name, board="example", known=frozenset()):
    return list(ADAPTERS[name].read(Fetcher(), board, known))


# Reading each source


def test_itpro(sites):
    first, second = read("itpro")
    assert (first.title, first.company) == ("Software Engineer", "Example Tech (Pvt) Ltd")
    assert (first.country, first.city, first.work_mode) == ("Sri Lanka", "Colombo", "unknown")
    assert first.description == "Synthetic advert for Software Engineer.\n\n• Python\n• SQL"
    assert (first.external_id, first.employment_type) == ("1", "Full-time")
    assert first.published_at == feeds.NOW - feeds.DAY
    assert first.expires_at is None  # The feed does not say.
    assert (second.title, second.city, second.work_mode) == ("QA Engineer & Tester", None, "remote")


def test_remote_feeds_do_not_claim_sri_lankan_eligibility(sites):
    (job,) = read("weworkremotely")
    assert (job.title, job.company, job.country) == ("Data Analyst", "Example Remote", None)
    assert (job.location_text, job.work_mode) == ("Anywhere in the World", "remote")
    assert job.description == "Synthetic & remote"
    assert job.expires_at == feeds.NOW + 20 * feeds.DAY
    sites.remoteok = [feeds.remoteok_job(1, "Engineer", location="US Only", salary_max=9)]
    (job,) = read("remoteok")
    assert (job.country, job.location_text) == (None, "US Only")
    assert job.description == "It hasn’t changed"  # noqa: RUF001  (repaired)
    assert job.salary == {"min": None, "max": 9, "currency": None, "period": None}


def test_employer_boards_keep_only_sri_lankan_jobs(sites):
    sites.lever["example"] = [
        feeds.lever_job(1, "Accountant"),
        feeds.lever_job(2, "Tester", location="Kandy, Central Province, Sri Lanka", country=None),
        feeds.lever_job(3, "Developer", location="Krakow, Poland", country="PL"),
        feeds.lever_job(4, "Writer", location="Sri Lanka", workplaceType="unspecified"),
    ]
    found = read("lever")
    assert [(job.title, job.city, job.work_mode) for job in found] == [
        ("Accountant", "Colombo", "hybrid"),
        ("Tester", "Kandy", "hybrid"),
        ("Writer", None, "unknown"),
    ]
    assert found[0].description == "About the Role\n\nSynthetic role.\n\nYou bring\n\n• Care"
    sites.greenhouse["example"] = [
        feeds.greenhouse_job(1, "Deal Desk (Remote, Contract)"),
        feeds.greenhouse_job(2, "Seller", location="Singapore"),
    ]
    (job,) = read("greenhouse")
    assert (job.work_mode, job.description) == ("remote", "Synthetic Greenhouse role")


def test_smartrecruiters_asks_for_details_only_once(sites):
    sites.smart["example"] = [
        feeds.smart_job(1, "Consultant"),
        feeds.smart_job(2, "Analyst", remote=True),
    ]
    first, second = read("smartrecruiters", known=frozenset({"1"}))
    assert first.seen_only
    assert (second.title, second.work_mode, second.city) == ("Analyst", "remote", "Colombo")
    assert second.description.startswith("Job Description\n\nDo things")
    assert second.url == "https://jobs.smartrecruiters.com/Example/2"
    assert len(sites.requests) == 2


def test_long_employer_lists_are_read_page_by_page(sites):
    sites.lever["example"] = [feeds.lever_job(n, f"Job {n}") for n in range(250)]
    sites.smart["example"] = [feeds.smart_job(n, f"Job {n}") for n in range(150)]
    assert len(read("lever")) == 250
    known = frozenset(str(n) for n in range(150))
    assert len(read("smartrecruiters", known=known)) == 150
    # New jobs are limited per check, to be polite; the others follow next time.
    assert len(read("smartrecruiters")) == 60


@pytest.mark.parametrize(
    ("name", "reply"),
    [
        ("itpro", "<html>Maintenance</html>"),
        ("itpro", "not xml"),
        ("itpro", feeds.rss()),
        ("itpro", feeds.rss("<item><title>x</title></item>")),
        ("itpro", '<!DOCTYPE r [<!ENTITY a "b">]>' + feeds.rss(feeds.itpro_item(1, "A"))),
        ("remoteok", "[]"),
        ("remoteok", '{"error": 1}'),
        ("remoteok", '[{"id": 1}]'),
        ("lever", '{"ok": false}'),
        ("greenhouse", '{"jobs": null}'),
        ("smartrecruiters", "[]"),
        ("smartrecruiters", "[" * 100_000),
    ],
)
def test_changed_formats_are_reported_not_ignored(sites, name, reply):
    for host in fetch.HOSTS:
        sites.override[host] = httpx.Response(200, text=reply)
    with pytest.raises(FetchError):
        read(name)


def test_one_damaged_entry_does_not_lose_the_others(sites):
    sites.itpro.insert(0, "<item><title>No link</title></item>")
    assert len(read("itpro")) == 2
    sites.remoteok += [{"id": 5}, feeds.remoteok_job(6, "OK")]
    assert len(read("remoteok")) == 2


def test_markup_from_job_sites_becomes_plain_text():
    text = html_to_text(
        "<style>x{}</style><script>alert(1)</script><p onclick='x'>Hello&nbsp;<b>there</b></p>"
        "<ul><li><p>One</p></li><li>Two</li></ul>&lt;img src=x&gt;\x00"
    )
    assert text == "Hello there\n\n• One\n• Two\n\n<img src=x>"
    assert html_to_text("<p> </p>") is None


# Fetching


def test_only_approved_hosts_can_be_fetched(sites):
    for url in (
        "http://itpro.lk/",
        "https://xpress.jobs/",
        "https://www.linkedin.com/jobs/",
        "https://127.0.0.1/",
        "https://itpro.lk.example.com/",
    ):
        with pytest.raises(FetchError, match="not an approved"):
            Fetcher().get(url)
    assert sites.requests == []


def test_requests_carry_no_personal_details(sites):
    read("itpro")
    headers = sites.requests[0].headers
    assert headers["user-agent"] == "job-feed-reader/1.0"
    assert not {"cookie", "from", "referer", "authorization"} & set(headers)


@pytest.mark.parametrize(
    ("reply", "attempts", "message"),
    [
        (httpx.Response(503), 3, "code 503"),
        (httpx.Response(429), 3, "code 429"),
        (httpx.Response(429, headers={"retry-after": "3600"}), 1, "code 429"),
        (httpx.Response(403), 1, "refused"),
        (httpx.Response(302, headers={"location": "http://127.0.0.1/"}), 1, "code 302"),
        (httpx.Response(404), 1, "no longer"),
        (httpx.ConnectTimeout("private detail"), 3, "did not respond"),
    ],
)
def test_problems_are_retried_only_when_that_can_help(sites, reply, attempts, message):
    sites.override["itpro.lk"] = reply
    with pytest.raises(FetchError, match=message):
        read("itpro")
    assert len(sites.requests) == attempts


def test_replies_are_limited(sites, monkeypatch):
    monkeypatch.setattr(fetch, "MAX_BYTES", 100)
    with pytest.raises(FetchError, match="too large"):
        read("itpro")


def test_requests_to_one_site_are_spaced_out(sites, monkeypatch):
    monkeypatch.setitem(fetch.HOSTS, "itpro.lk", 0.2)
    fetcher = Fetcher()
    started = time.monotonic()
    fetcher.get("https://itpro.lk/rss/all/")
    fetcher.get("https://itpro.lk/rss/all/")
    # The clock of Windows moves in steps of 16 ms.
    assert time.monotonic() - started >= 0.18


def test_waiting_ends_when_the_app_closes(sites, monkeypatch):
    monkeypatch.setitem(fetch.HOSTS, "itpro.lk", 60)
    stop = threading.Event()
    fetcher = Fetcher(stop)
    fetcher.get("https://itpro.lk/rss/all/")
    stop.set()
    with pytest.raises(Stopped):
        fetcher.get("https://itpro.lk/rss/all/")


# Storing


def test_repeated_checks_do_not_duplicate_jobs(app):
    for _ in range(3):
        check(app, "itpro", LEVER, SMART)
    page = jobs(app)
    assert page["total"] == 4
    assert source(app, "itpro")["found"] == 2
    assert source(app, "itpro")["added"] == 0
    accountant = next(job for job in page["items"] if job["title"] == "Accountant")
    assert accountant["company"] == "Dijital Team"  # The board does not repeat its own name.
    assert accountant["listings"] == [
        {"source": LEVER, "name": "Dijital Team",
         "url": "https://jobs.lever.co/example/synthetic-1"}
    ]  # fmt: skip


def test_a_changed_advert_is_updated_in_place(app, sites):
    check(app, "itpro")
    before = jobs(app, search="software")["items"][0]
    sites.itpro[0] = feeds.itpro_item(1, "Senior Software Engineer", place="Kandy")
    check(app, "itpro")
    (after,) = jobs(app, search="software")["items"]
    assert after["id"] == before["id"]
    assert (after["title"], after["city"]) == ("Senior Software Engineer", "Kandy")
    assert after["first_seen"] == before["first_seen"]


def test_the_same_job_from_two_sources_is_shown_once(app, sites):
    sites.itpro = [feeds.itpro_item(1, "Accountant", company="Dijital Team Pty Ltd")]
    check(app, "itpro", LEVER)
    (job,) = jobs(app)["items"]
    assert [listing["source"] for listing in job["listings"]] == ["itpro", LEVER]
    assert job["work_mode"] == "hybrid"  # Filled in from the second source.
    check(app, "itpro", LEVER)
    assert jobs(app)["total"] == 1


def test_different_jobs_stay_separate(app, sites):
    sites.itpro = [
        feeds.itpro_item(1, "Engineer"),
        feeds.itpro_item(2, "Engineer", place="Kandy"),
        feeds.itpro_item(3, "Engineer", body="<p>A different team</p>"),
        feeds.itpro_item(4, "Engineer", company="Another Example"),
        feeds.itpro_item(5, "Engineer"),  # The first one posted again word for word.
        feeds.itpro_item(6, "Engineer (C++)"),
    ]
    check(app, "itpro")
    assert jobs(app)["total"] == 5


def test_remote_roles_for_different_regions_stay_separate(app, sites):
    sites.remoteok = [
        feeds.remoteok_job(1, "Data Analyst", location="Worldwide"),
        feeds.remoteok_job(2, "Data Analyst", location="US Only"),
    ]
    check(app, "remoteok", "weworkremotely")
    page = jobs(app, country="other")
    assert page["total"] == 2
    assert sorted(len(job["listings"]) for job in page["items"]) == [1, 2]
    assert jobs(app)["total"] == 0


def test_a_job_closes_after_two_checks_without_it(app, sites):
    check(app, LEVER)
    sites.lever["dijital-team-pty-ltd"] = []
    check(app, LEVER)
    assert jobs(app)["total"] == 1
    check(app, LEVER)
    assert jobs(app)["total"] == 0
    sites.lever["dijital-team-pty-ltd"] = [feeds.lever_job(1, "Accountant")]
    check(app, LEVER)
    assert jobs(app)["total"] == 1  # It opened again.


def test_failed_checks_never_close_jobs(app, sites):
    check(app, LEVER)
    sites.override["api.lever.co"] = httpx.Response(500)
    for _ in range(4):
        check(app, LEVER)
    assert jobs(app)["total"] == 1


def test_a_job_leaving_a_newest_jobs_feed_stays_open(app, sites):
    check(app, "itpro")
    sites.itpro = [feeds.itpro_item(9, "Newer")]
    for _ in range(3):
        check(app, "itpro")
    assert jobs(app)["total"] == 3


def test_jobs_end_on_their_closing_date(app, sites):
    sites.wwr = [feeds.wwr_item("old", "Example: Ended", expires=-1), *sites.wwr]
    check(app, "weworkremotely")
    assert [job["title"] for job in jobs(app, country="other")["items"]] == ["Data Analyst"]


# Running


def test_a_failing_source_does_not_affect_the_others(app, sites):
    sites.override["itpro.lk"] = httpx.ConnectError("synthetic")
    sites.override["remoteok.com"] = lambda _request: 1 / 0
    check(app, "itpro", "remoteok", LEVER)
    failed = source(app, "itpro")
    assert (failed["last_status"], failed["last_error"]) == ("failed", "The site did not respond.")
    assert source(app, "remoteok")["last_error"].startswith("Something went wrong")
    assert source(app, LEVER)["last_status"] == "succeeded"


def test_jobs_read_before_a_failure_are_kept(app, sites):
    sites.lever["dijital-team-pty-ltd"] = [feeds.lever_job(n, f"Job {n}") for n in range(100)]

    def fail_on_second_page(request):
        if request.url.params["skip"] != "0":
            return httpx.Response(500)
        return httpx.Response(200, json=sites.lever["dijital-team-pty-ltd"])

    sites.override["api.lever.co"] = fail_on_second_page
    check(app, LEVER)
    assert source(app, LEVER)["last_status"] == "failed"
    assert jobs(app)["total"] == 100


def wait_for(condition):
    for _ in range(200):
        if condition():
            return
        time.sleep(0.05)
    raise AssertionError("Timed out")


def started(config):
    config = Config(data_dir=config.data_dir, static_dir=config.static_dir, discovery=True)
    return TestClient(create_app(config), base_url=config.url)


def finished(client):
    states = client.get("/api/v1/sources").json()
    return all(s["activity"] == "idle" and s["last_status"] == "succeeded" for s in states)


def test_starting_checks_every_source_once(sites, config):
    with started(config) as client:
        wait_for(lambda: finished(client))
        assert jobs(client)["total"] == 5
        requests = len(sites.requests)
    with started(config) as client:  # A restart soon afterwards has nothing to do.
        time.sleep(0.3)
        assert len(sites.requests) == requests
        reply = client.post("/api/v1/discovery/runs", json={}).json()
        assert reply["started"] == []
        assert len(reply["recent"]) == 10


def test_missed_and_interrupted_checks_are_made_up_for(sites, config):
    with started(config) as client:
        wait_for(lambda: finished(client))
        engine = client.app.state.engine
        with Session(engine) as session:
            ids = {s.key: s.id for s in session.scalars(select(Source))}
            old = utcnow() - timedelta(hours=5)
            session.execute(
                update(DiscoveryRun)
                .where(DiscoveryRun.source_id == ids["itpro"])
                .values(started_at=old)
            )
            session.add(DiscoveryRun(source_id=ids["remoteok"], status="running"))
            session.commit()
        sites.requests.clear()
    with started(config) as client:
        wait_for(lambda: len(sites.requests) == 2 and finished(client))
        assert {r.url.host for r in sites.requests} == {"itpro.lk", "remoteok.com"}
        statuses = [run["status"] for run in client.get("/api/v1/discovery/runs").json()]
        assert statuses.count("interrupted") == 1


def test_a_failed_source_is_tried_again_after_an_hour(app, sites):
    sites.override["itpro.lk"] = httpx.Response(500)
    check(app, "itpro", LEVER)
    failed, working = source(app, "itpro"), source(app, LEVER)

    def hours(item):
        last, following = (item[k].replace("Z", "+00:00") for k in ("last_run_at", "next_run_at"))
        from datetime import datetime

        return (datetime.fromisoformat(following) - datetime.fromisoformat(last)).seconds / 3600

    assert (hours(failed), hours(working)) == (1, 4)


def test_sources_can_be_turned_off(app, sites):
    itpro = source(app, "itpro")
    reply = app.patch(f"/api/v1/sources/{itpro['id']}", json={"enabled": False})
    assert (reply.json()["enabled"], reply.json()["next_run_at"]) == (False, None)
    check(app, "itpro")
    assert sites.requests == []
    assert app.patch("/api/v1/sources/9999", json={"enabled": False}).status_code == 404
    with Session(app.app.state.engine) as session:
        manual = session.scalars(select(Source).where(Source.key == "manual")).one()
    assert app.patch(f"/api/v1/sources/{manual.id}", json={"enabled": True}).status_code == 404


def test_checking_by_hand_needs_the_background_service(client):
    response = client.post("/api/v1/discovery/runs", json={})
    assert (response.status_code, response.json()["code"]) == (503, "discovery_off")


# Listing and adding by hand


def test_search_filters_and_pages(app, sites):
    sites.itpro = [
        feeds.itpro_item(n, f"Engineer {n}", body=f"<p>Skill{n} 100%</p>", age=n) for n in range(30)
    ]
    check(app, "itpro", LEVER)
    first = jobs(app)
    assert (first["total"], len(first["items"])) == (31, 25)
    assert first["items"][0]["title"] == "Engineer 0"  # Newest first.
    assert len(jobs(app, offset=25)["items"]) == 6
    assert jobs(app, search="skill7 engineer")["total"] == 1
    assert jobs(app, search="100%")["total"] == 30
    assert jobs(app, search="%")["total"] == 30  # A plain character, not a wildcard.
    assert jobs(app, search="DIJITAL")["total"] == 1
    assert jobs(app, work_mode="hybrid")["total"] == 1
    assert jobs(app, source=LEVER)["total"] == 1
    assert app.get("/api/v1/jobs", params={"limit": 1000}).status_code == 422


def test_job_details_state_what_is_unknown(app):
    check(app, "itpro")
    job_id = jobs(app, search="software")["items"][0]["id"]
    job = app.get(f"/api/v1/jobs/{job_id}").json()
    assert job["description"].startswith("Synthetic advert")
    assert (job["salary"], job["expires_at"], job["work_mode"]) == (None, None, "unknown")
    assert app.get("/api/v1/jobs/9999").status_code == 404


def add(client, **fields):
    return client.post("/api/v1/jobs/import", json={"title": "Synthetic Clerk"} | fields)


def test_jobs_added_by_hand_are_never_fetched(app, sites):
    url = "https://xpress.jobs/jobs/view/1?utm_source=x"
    reply = add(app, url=url, company="Example", country="sri lanka", description="Text\n\n\n\nEnd")
    assert reply.json()["created"] is True
    job = app.get(f"/api/v1/jobs/{reply.json()['id']}").json()
    assert (job["country"], job["description"]) == ("Sri Lanka", "Text\n\nEnd")
    assert job["listings"] == [{"source": "manual", "name": "Added by you", "url": url}]
    again = add(app, title="Other words", url="http://www.xpress.jobs/jobs/view/1/#top").json()
    assert again == {"id": job["id"], "created": False}
    assert sites.requests == []
    assert "manual" not in [s["key"] for s in app.get("/api/v1/sources").json()]


def test_a_job_added_by_hand_is_recognised_when_a_source_finds_it(app):
    url = "https://itpro.lk/job/1/synthetic/"
    added = add(app, title="Software Engineer", url=url).json()
    check(app, "itpro")
    job = app.get(f"/api/v1/jobs/{added['id']}").json()
    assert [listing["source"] for listing in job["listings"]] == ["manual", "itpro"]
    assert job["city"] == "Colombo"


@pytest.mark.parametrize(
    "fields",
    [
        {"title": " "},
        {"url": "javascript:alert(1)"},
        {"url": "file:///C:/secret"},
        {"work_mode": "moon"},
        {"state": "expired"},
    ],
)
def test_invalid_jobs_are_refused(app, fields):
    assert add(app, **fields).status_code == 422


def test_addresses_and_names_compare_equal():
    same = {
        normalize_url(url)
        for url in (
            "https://www.example.com/job/1/?b=2&a=1&utm_source=x#top",
            "http://EXAMPLE.com/job/1?a=1&b=2&ref=y",
        )
    }
    assert same == {"https://example.com/job/1?a=1&b=2"}
    assert company_key("Example Tech (Pvt) Ltd.") == company_key("EXAMPLE TECH Private Limited")
    assert company_key("Ltd") == "ltd"
    assert web_url("https://[broken") is None


def test_stored_adverts_contain_no_markup(app, sites):
    sites.itpro = [
        feeds.itpro_item(1, "A", body="<img src=x onerror=alert(1)>Hi<script>1</script>")
    ]
    check(app, "itpro")
    with Session(app.app.state.engine) as session:
        assert session.scalars(select(Job.description)).one() == "Hi"
        assert session.scalars(select(JobSource.missed)).one() == 0
