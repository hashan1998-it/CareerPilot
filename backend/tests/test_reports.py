"""Job and company reports with invented people and employers. The AI is a stand-in."""

import copy
import json

import pytest
from fake_ai import COMPANY_REPORT, JOB_REPORT
from sqlalchemy import select
from sqlalchemy.orm import Session
from test_ai_tasks import finished, on  # noqa: F401

from careerpilot.ai.codex import MAX_PROMPT_CHARACTERS
from careerpilot.ai.reports import _quoted, _tokens, without_contacts
from careerpilot.models import Company, Job, JobSource, Source

PROFILE = {
    "full_name": "Nimal Testperson",
    "email": "nimal@example.com",
    "phone": "+94 77 123 4567",
    "location": "12 Synthetic Road, Kandy",
    "links": ["https://example.com/nimal"],
    "summary": "Nimal is a developer. Call 077 123 4567 or write to nimal@example.com. "
    "See https://example.com/nimal or visit 12 Synthetic Road, Kandy.",
    "skills": ["Python", "C++"],
    "experience": [
        {
            "title": "Software Engineer",
            "company": "Example",
            "start": "2021-03",
            "current": True,
            "description": "Testperson built booking APIs.\nLed three people",
        }
    ],
    "languages": ["Sinhala"],
}
ADVERT = "We need Python and SQL.\n• 3+ years’ experience\nWrite to hr@example.com or 011 234 5678."  # noqa: RUF001


@pytest.fixture
def ready(on):  # noqa: F811
    body = {"version": 0, "profile": PROFILE}
    assert on.put("/api/v1/profile", json=body).status_code == 200
    wishes = {"eligibility": {"countries": ["Sri Lanka"]}}
    assert on.put("/api/v1/preferences", json=wishes).status_code == 200
    return on


def add(client, title="Developer", company="Example Ltd", text=ADVERT, source=None):
    with Session(client.app.state.engine) as session:
        row = session.scalar(select(Company).where(Company.name == company)) if company else None
        if company and row is None:
            row = Company(name=company)
        job = Job(title=title, description=text, country="Sri Lanka", city="Colombo")
        session.add_all([job, *([row] if row else [])])
        session.flush()
        job.company_id = row.id if row else None
        key = source or "itpro"
        found = session.scalars(select(Source).where(Source.key == key)).one()
        link = JobSource(job_id=job.id, source_id=found.id, external_id=title, content_hash="x")
        session.add(link)
        session.commit()
        return job.id


def make(client, job_id, kind="job", **extra):
    response = client.post(f"/api/v1/jobs/{job_id}/analyses", json={"kind": kind} | extra)
    assert response.status_code == 202, response.text
    return finished(client, response.json()["id"])


def read(client, job_id, kind="job"):
    return client.get(f"/api/v1/jobs/{job_id}/analyses").json()[kind]


def sent(ai):
    """The data block of the last prompt."""
    return json.loads(ai.prompts[-1].split("<DATA>\n")[1].split("\n</DATA>")[0])


def test_personal_details_are_not_sent(ready, ai):
    make(ready, add(ready))
    prompt = ai.prompts[-1].casefold()
    for private in ("nimal", "testperson", "@example.com", "123 4567", "234 5678", "kandy",
                    "synthetic road", "example.com/"):  # fmt: skip
        assert private not in prompt
    data = sent(ai)
    assert data["candidate"]["skills"] == ["Python", "C++"]
    assert "built booking APIs" in data["candidate"]["experience"][0]["description"]
    assert data["candidate"]["may_work_in"] == ["Sri Lanka"]
    assert "3+ years" in data["advert"]["text"]


def test_contacts_are_removed_but_other_numbers_stay():
    text = "10,000 users, 2019-2024, 24/7, LKR 150,000 - 200,000, ISO 27001"
    assert without_contacts(text) == text
    for number in ("+94 77 123 4567", "077-123-4567", "(011) 234 5678", "0771234567"):
        assert without_contacts(f"Call {number} now") == "Call [phone] now"
    assert "4567" not in without_contacts("Call (+94) 77-123-4567 now")
    assert without_contacts("Al Li and Alan", "Al Li") == "[name] and Alan"


def test_invented_evidence_is_removed(ready, ai):
    job_id = add(ready)
    assert make(ready, job_id)["status"] == "completed"
    report = read(ready, job_id)["result"]
    assert [item["requirement"] for item in report["requirements"]] == ["Python", "SQL"]
    assert report["removed"] == 1
    assert report["keywords"] == [
        {"term": "Python", "in_profile": True},
        {"term": "SQL", "in_profile": False},
    ]


def test_a_claim_without_evidence_in_the_profile_becomes_unclear(ready, ai):
    answer = copy.deepcopy(JOB_REPORT)
    answer["requirements"][0]["profile_quote"] = "Ten years of Python"
    answer["requirements"][1]["status"] = "met"
    answer["conditions"] = [{"condition": "Age", "advert_quote": "under 30"}]
    ai.replies = [answer]
    job_id = add(ready)
    make(ready, job_id)
    report = read(ready, job_id)["result"]
    assert {item["status"] for item in report["requirements"]} == {"unclear"}
    assert all(item["profile_quote"] is None for item in report["requirements"])
    assert (report["conditions"], report["removed"]) == ([], 3)


def test_a_report_with_only_invented_quotes_is_refused(ready, ai):
    answer = JOB_REPORT | {"requirements": JOB_REPORT["requirements"][2:]}
    facts = COMPANY_REPORT | {"facts": COMPANY_REPORT["facts"][1:]}
    ai.replies = [answer, facts]
    job_id = add(ready)
    for kind in ("job", "company"):
        task = make(ready, job_id, kind)
        assert (task["status"], task["error_code"]) == ("failed", "malformed")
        assert read(ready, job_id, kind)["result"] is None


@pytest.mark.parametrize(
    ("quote", "found"),
    [
        ("3+ years' experience", True),  # Other punctuation.
        ("need Python … 3+ years", True),
        ("need PYTHON and sql", True),
        ("need Python and Java", False),
        ("ython", False),
        ("•", False),
        ("", False),
        (None, False),
    ],
)
def test_quotes(quote, found):
    assert _quoted(quote, _tokens(ADVERT)) is found


def test_quotes_do_not_run_across_profile_fields(ready, ai):
    answer = copy.deepcopy(JOB_REPORT)
    answer["requirements"][0]["profile_quote"] = "Python C++"  # Two separate skills.
    ai.replies = [answer]
    job_id = add(ready)
    make(ready, job_id)
    assert read(ready, job_id)["result"]["requirements"][0]["status"] == "unclear"


def test_reports_notice_changes(ready, ai):
    job_id = add(ready)
    make(ready, job_id)
    assert read(ready, job_id)["outdated"] is False
    make(ready, job_id)
    assert len(ai.prompts) == 1  # The stored report is used.
    make(ready, job_id, fresh=True)
    assert len(ai.prompts) == 2
    body = {"version": 1, "profile": PROFILE | {"skills": ["Python", "SQL"]}}
    assert ready.put("/api/v1/profile", json=body).status_code == 200
    state = read(ready, job_id)
    assert state["outdated"] is True
    assert state["result"]  # Still readable.
    make(ready, job_id)
    assert read(ready, job_id)["outdated"] is False


def test_a_failed_attempt_keeps_the_earlier_report(ready, ai):
    job_id = add(ready)
    make(ready, job_id)
    ai.replies = ["nonsense"]
    make(ready, job_id, fresh=True)
    state = read(ready, job_id)
    assert state["task"]["status"] == "failed"
    assert state["result"]["summary"] == "An invented summary."


def test_what_is_missing_is_explained(on, ai):  # noqa: F811
    job_id = add(on)
    state = on.get(f"/api/v1/jobs/{job_id}/analyses").json()
    assert (state["enabled"], state["job"]["unavailable"]) == (True, "Save your profile first.")
    assert state["company"]["unavailable"] is None  # Needs no profile.
    path = f"/api/v1/jobs/{add(on, 'Other', None, None)}/analyses"
    assert "not state the company" in on.get(path).json()["company"]["unavailable"]
    assert "no description" in on.get(path).json()["job"]["unavailable"]
    for kind in ("job", "company"):
        assert on.post(path, json={"kind": kind}).status_code == 409
    assert on.post(path, json={"kind": "other"}).status_code == 422
    assert on.get("/api/v1/jobs/999/analyses").status_code == 404
    assert on.post("/api/v1/jobs/999/analyses", json={"kind": "job"}).status_code == 404
    assert ai.prompts == []


def test_a_company_report_uses_only_its_own_adverts(on, ai):  # noqa: F811
    first = add(on, "Developer")
    add(on, "Tester")
    add(on, "Stranger", "Another Ltd")
    add(on, "From a feed that declines AI", source="remoteok")
    make(on, first, "company")
    data = sent(ai)
    assert [advert["title"] for advert in data["adverts"]] == ["Developer", "Tester"]
    assert "candidate" not in data
    report = read(on, first, "company")["result"]
    assert [fact["statement"] for fact in report["facts"]] == ["It uses Python."]
    assert report["removed"] == 1
    assert report["sources"][0] == {
        "number": 1,
        "job_id": first,
        "title": "Developer",
        "posted": None,
    }


def test_a_quote_must_come_from_the_advert_that_is_named(on, ai):  # noqa: F811
    first = add(on, "Developer")
    add(on, "Tester", text="We test.")
    facts = [fact | {"advert_number": n} for n in (1, 2, 7) for fact in COMPANY_REPORT["facts"][:1]]
    ai.replies = [COMPANY_REPORT | {"facts": facts}]
    make(on, first, "company")
    report = read(on, first, "company")["result"]
    assert [fact["advert_number"] for fact in report["facts"]] == [1]


def test_very_long_adverts_still_fit(ready, ai):
    ids = [add(ready, f"Job {n}", text=f"Python <b> and SQL {n}\n" * 5000) for n in range(7)]
    for kind in ("job", "company"):
        assert make(ready, ids[0], kind)["status"] == "completed"
        assert len(ai.prompts[-1]) < MAX_PROMPT_CHARACTERS
    assert sent(ai)["adverts"][0]["text_was_cut"] is True
