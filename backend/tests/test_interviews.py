"""Interview dates, preparation and mock interviews. The AI is a stand-in, people are invented."""

import copy
from datetime import timedelta

import pytest
from fake_ai import FEEDBACK, PREP, feedback
from sqlalchemy.orm import Session
from test_ai_tasks import finished, on  # noqa: F401
from test_reports import add, ready, sent  # noqa: F401

from careerpilot.ai.provider import AIError
from careerpilot.api.interviews import _choose
from careerpilot.interviews.basic import Question, basic_questions
from careerpilot.models import AITask, utcnow

API = "/api/v1"


@pytest.fixture
def job_id(ready):  # noqa: F811
    return add(ready)


def read(client, job_id):
    return client.get(f"{API}/jobs/{job_id}/interview").json()


def prepare(client, job_id):
    task = client.post(f"{API}/jobs/{job_id}/interview-prep", json={}).json()
    return finished(client, task["id"])


def start(client, job_id):
    response = client.post(f"{API}/jobs/{job_id}/mock-interviews")
    assert response.status_code == 201, response.text
    return response.json()


def answer(client, mock_id, *texts):
    answers = [*texts, *[""] * (5 - len(texts))]
    return client.patch(f"{API}/mock-interviews/{mock_id}", json={"answers": answers})


def ask(client, mock_id):
    return client.post(f"{API}/mock-interviews/{mock_id}/feedback")


# Preparation


def test_questions_with_invented_evidence_are_removed(ready, ai, job_id):  # noqa: F811
    assert prepare(ready, job_id)["status"] == "completed"
    prep = read(ready, job_id)["prep"]
    assert len(prep["result"]["questions"]) == 6
    assert "juggl" not in str(prep["result"])
    assert [story["theme"] for story in prep["result"]["stories"]] == ["Your work with Python"]
    assert prep["result"]["removed"] == 2
    assert prep["outdated"] is False
    prompt = ai.prompts[-1].casefold()
    for private in ("nimal", "testperson", "@example.com", "123 4567", "kandy"):
        assert private not in prompt


def test_an_invented_link_to_the_profile_is_dropped_but_the_question_stays(ready, ai, job_id):  # noqa: F811
    reply = copy.deepcopy(PREP)
    reply["questions"][0]["profile_quote"] = "ten years at a circus"
    ai.replies = [reply]
    prepare(ready, job_id)
    first = read(ready, job_id)["prep"]["result"]["questions"][0]
    assert first["profile_quote"] is None


def test_a_prep_without_real_questions_fails(ready, ai, job_id):  # noqa: F811
    ai.replies = [PREP | {"questions": PREP["questions"][-1:]}]
    assert prepare(ready, job_id)["error_code"] == "malformed"


# Without Codex


def test_practice_works_without_codex(client):
    job_id = add(client)
    page = read(client, job_id)
    assert (page["enabled"], page["prep"]["result"]) == (False, None)
    assert page["prep"]["unavailable"] == "Save your profile first."
    assert len(page["basic"]) >= 5
    mock = start(client, job_id)
    assert len(mock["items"]) == 5
    assert answer(client, mock["id"], "Invented answer").status_code == 200
    assert read(client, job_id)["mocks"][0]["items"][0]["answer"] == "Invented answer"
    assert ask(client, mock["id"]).json()["code"] == "ai_off"


def test_general_questions_name_skills_from_the_match():
    match = {
        "matched_skills": [{"name": "Python"}, {"name": "SQL"}, {"name": "Git"}],
        "missing_skills": [{"name": "Kubernetes", "optional": False}],
    }
    texts = [item.question for item in basic_questions(match)]
    assert "How have you used Python in your work?" in texts
    assert "The advert asks for Kubernetes. What is your experience with it?" in texts
    assert not any("Git" in text for text in texts)


def test_a_mock_mixes_kinds_and_prefers_new_questions():
    def make(name, kind):
        return Question(question=name, kind=kind, tip="")

    pool = [make(f"t{n}", "technical") for n in range(5)]
    pool += [make("b", "behavioural"), make("c", "company")]
    first = [item.question for item in _choose(pool, set())]
    assert first == ["t0", "b", "c", "t1", "t2"]
    second = [item.question for item in _choose(pool, set(first))]
    assert second[:2] == ["t3", "t4"]
    assert len(set(second)) == 5


# Mock interviews


def test_feedback_is_checked_and_kept_with_the_answers(ready, ai, job_id):  # noqa: F811
    prepare(ready, job_id)
    mock = start(ready, job_id)
    assert mock["items"][0]["question"].startswith("Invented question")
    mine = "I am Nimal. I built booking APIs with Kubernetes, call 077 123 4567."
    answer(ready, mock["id"], mine, "", "Short")
    ai.replies = [
        FEEDBACK
        | {"answers": [feedback(1, "built booking APIs"), feedback(3, "never"), feedback(9)]}
    ]
    assert finished(ready, ask(ready, mock["id"]).json()["id"])["status"] == "completed"
    data = sent(ai)["mock"]["answers"]
    assert [entry["number"] for entry in data] == [1, 3]  # Only what was answered.
    assert data[0]["answer"] == "I am [name]. I built booking APIs with Kubernetes, call [phone]."

    saved = read(ready, job_id)["mocks"][0]
    first, third = saved["feedback"]["answers"]
    assert (first["quote"], third["quote"]) == ("built booking APIs", None)
    assert first["not_in_profile"] == ["Kubernetes"]
    assert third["answer"] == "Short"
    assert saved["feedback"]["removed"] == 1

    # The answers can be improved. The old feedback still shows what it was about.
    answer(ready, mock["id"], "Better")
    page = read(ready, job_id)["mocks"][0]
    assert page["items"][0]["answer"] == "Better"
    assert page["feedback"]["answers"][0]["answer"].startswith("I am [name]")


def test_the_same_answers_are_not_sent_twice(ready, ai, job_id):  # noqa: F811
    mock = start(ready, job_id)
    answer(ready, mock["id"], "One")
    first = ask(ready, mock["id"]).json()
    finished(ready, first["id"])
    assert ask(ready, mock["id"]).json()["id"] == first["id"]
    assert len(ai.prompts) == 1


def test_feedback_needs_an_answer(ready, job_id):  # noqa: F811
    mock = start(ready, job_id)
    answer(ready, mock["id"], "  ")
    assert ask(ready, mock["id"]).json()["code"] == "no_answers"
    assert (
        ready.patch(f"{API}/mock-interviews/{mock['id']}", json={"answers": []}).status_code == 422
    )
    assert answer(ready, mock["id"], "x" * 3001).status_code == 422
    assert ask(ready, 99).status_code == 404


def test_nothing_changes_while_codex_reads(ready, ai, job_id):  # noqa: F811
    mock = start(ready, job_id)
    answer(ready, mock["id"], "One")
    ai.hold.clear()
    task = ask(ready, mock["id"]).json()
    assert ai.started.wait(5)
    assert answer(ready, mock["id"], "Two").json()["code"] == "busy"
    assert ready.post(f"{API}/jobs/{job_id}/mock-interviews").json()["code"] == "busy"
    assert ready.delete(f"{API}/mock-interviews/{mock['id']}").json()["code"] == "busy"
    ai.hold.set()
    finished(ready, task["id"])
    assert answer(ready, mock["id"], "Two").status_code == 200


def test_only_the_newest_mock_can_be_answered(ready, job_id):  # noqa: F811
    old, new = start(ready, job_id), start(ready, job_id)
    assert answer(ready, old["id"], "Late").json()["code"] == "conflict"
    assert answer(ready, new["id"], "Fine").status_code == 200
    assert [mock["id"] for mock in read(ready, job_id)["mocks"]] == [new["id"], old["id"]]


def test_deleting_a_mock_deletes_the_answers_everywhere(ready, job_id):  # noqa: F811
    mock = start(ready, job_id)
    answer(ready, mock["id"], "Very private words")
    finished(ready, ask(ready, mock["id"]).json()["id"])
    assert ready.delete(f"{API}/mock-interviews/{mock['id']}").status_code == 204
    assert read(ready, job_id)["mocks"] == []
    with Session(ready.app.state.engine) as session:
        assert "private words" not in str([t.result_json for t in session.query(AITask)])
    again = start(ready, job_id)
    assert read(ready, job_id)["mocks"][0]["feedback"] is None
    assert again["items"][0]["answer"] == ""


def test_a_failed_request_keeps_the_answers(ready, ai, job_id):  # noqa: F811
    mock = start(ready, job_id)
    answer(ready, mock["id"], "One")
    ai.replies = [AIError("quota")]
    assert finished(ready, ask(ready, mock["id"]).json()["id"])["error_code"] == "quota"
    page = read(ready, job_id)
    assert page["mocks"][0]["items"][0]["answer"] == "One"
    assert page["feedback_task"]["status"] == "failed"


# Dates


def test_interview_dates(client):
    job_id, other = add(client), add(client, "Baker")
    started = client.post(f"{API}/applications", json={"job_id": other, "status": "applied"})

    def plan(job, days, notes=""):
        body = {"scheduled_at": (utcnow() + timedelta(days=days)).isoformat(), "notes": notes}
        return client.post(f"{API}/jobs/{job}/interviews", json=body).json()

    later, soon, _past = plan(job_id, 5), plan(other, 1, " Online "), plan(other, -3)
    page = client.get(f"{API}/interviews").json()
    assert [row["id"] for row in page["upcoming"]] == [soon["id"], later["id"]]
    assert (soon["notes"], soon["job_title"]) == ("Online", "Baker")
    assert len(read(client, other)["interviews"]) == 2
    # A new application starts with this status. A known one is left to the user.
    assert client.get(f"{API}/jobs/{job_id}").json()["application_status"] == "interview"
    assert client.get(f"{API}/jobs/{other}").json()["application_status"] == "applied"
    assert client.delete(f"{API}/interviews/{soon['id']}").status_code == 204
    assert client.delete(f"{API}/interviews/{soon['id']}").status_code == 404
    client.delete(f"{API}/applications/{started.json()['id']}")
    assert read(client, other)["interviews"] == []


def test_the_overview_lists_prepared_jobs(ready, job_id):  # noqa: F811
    other = add(ready, "Baker")
    add(ready, "Painter")
    prepare(ready, job_id)
    start(ready, other)
    jobs = ready.get(f"{API}/interviews").json()["jobs"]
    assert [(job["job_title"], job["prepared"], job["mocks"]) for job in jobs] == [
        ("Baker", False, 1),
        ("Developer", True, 0),
    ]
    assert ready.get(f"{API}/jobs/999/interview").status_code == 404
