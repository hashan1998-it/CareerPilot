"""Documents with invented people and employers. The AI is a stand-in."""

import copy
import io

import docx
import pymupdf
import pytest
from fake_ai import CV_DRAFT
from test_ai_tasks import finished, on  # noqa: F401
from test_reports import add, sent

from careerpilot.ai.drafts import CvDraft, _cv
from careerpilot.documents.content import Letter, letter
from careerpilot.documents.facts import Evidence, numbers, review
from careerpilot.documents.files import file_name, pieces, preview, to_docx, to_pdf
from careerpilot.models import Company, Job
from careerpilot.profile.extract import extract_text
from careerpilot.profile.schema import ProfileData

PERSON = {
    "full_name": "Nimal Testperson",
    "email": "nimal@example.com",
    "phone": "+94 77 123 4567",
    "location": "12 Synthetic Road, Kandy",
    "links": ["https://example.com/nimal"],
    "summary": "Backend developer.",
    "skills": ["Python", "SQL", "Harbour planning"],
    "experience": [
        {
            "title": "Software Engineer",
            "company": "Example Hotels",
            "location": "Colombo",
            "start": "2021-03",
            "current": True,
            "description": "• Built booking APIs with Python\n• Tuned SQL queries for 40 hotels\n"
            "• Wrote to nimal@example.com every day",
        },
        {"title": "Intern", "company": "Example Ferries", "start": "2019", "end": "2020"},
    ],
    "education": [{"qualification": "BSc in IT", "institution": "Example College", "end": "2020"}],
    "certifications": ["Example Cloud Certificate"],
    "languages": ["Sinhala", "English"],
}
PROFILE = ProfileData.model_validate(PERSON)


@pytest.fixture
def ready(client):
    body = {"version": 0, "profile": PERSON}
    assert client.put("/api/v1/profile", json=body).status_code == 200
    return client


@pytest.fixture
def assisted(ready):
    settings = ready.get("/api/v1/settings").json() | {"ai_enabled": True}
    assert ready.put("/api/v1/settings", json=settings).status_code == 200
    return ready


def start(client, job_id, kind="cv"):
    response = client.post(f"/api/v1/jobs/{job_id}/documents", json={"kind": kind})
    assert response.status_code == 201, response.text
    return response.json()


def draft(client, job_id, kind="cv"):
    response = client.post(f"/api/v1/jobs/{job_id}/documents/draft", json={"kind": kind})
    assert response.status_code == 202, response.text
    return finished(client, response.json()["id"])


def latest(client, job_id, kind="cv"):
    found = client.get(f"/api/v1/jobs/{job_id}/documents").json()[kind]["latest"]
    return client.get(f"/api/v1/documents/{found['id']}").json()


def words(text):
    return " ".join(text.replace("•", " ").split())


# Files


def everything(kind):
    if kind == "cv":
        return PROFILE
    return Letter(
        full_name="Nimal Testperson", email="nimal@example.com", date="1 May 2026",
        recipient="Example & <b>Sons</b>", subject="Application for Engineer",
        greeting="Dear Hiring Manager,", closing="Yours faithfully,",
        body="First paragraph,\nstill first.\n\nSecond paragraph.",
    )  # fmt: skip


@pytest.mark.parametrize("kind", ["cv", "letter"])
def test_both_files_open_and_say_the_same(kind):
    content = everything(kind)
    pdf, word = to_pdf(content, "Synthetic"), to_docx(content, "Synthetic")
    expected = words(" ".join(piece.text for piece in pieces(content)))
    assert words(extract_text(pdf).text) == expected
    assert words(extract_text(word).text) == expected
    with pymupdf.open(stream=pdf, filetype="pdf") as opened:
        assert opened.metadata["title"] == "Synthetic"
        assert opened.page_count == 1
    assert docx.Document(io.BytesIO(word)).core_properties.author == "Nimal Testperson"


def test_a_cv_file_has_every_fact():
    text = words(extract_text(to_pdf(PROFILE, "x")).text)
    for fact in ("Nimal Testperson", "+94 77 123 4567", "https://example.com/nimal",
                 "Harbour planning", "Software Engineer, Example Hotels",
                 "Mar 2021 to Present | Colombo", "2019 to 2020", "40 hotels",
                 "BSc in IT, Example College", "Example Cloud Certificate", "Sinhala"):  # fmt: skip
        assert fact in text


def test_difficult_text_is_safe_in_both_files():
    hostile = "<script>x</script> & <img src='file:///c:/secret'> \x00\x0b ]]>"
    long = "W" * 3000
    description = f"{hostile}\n{long}\n" + "\n".join(f"Line {n} of many" for n in range(150))
    entry = {"title": "නිමල් தமிழ்", "description": description}
    content = PROFILE.model_copy(deep=True)
    content.experience = [type(content.experience[0]).model_validate(entry)]
    pdf, word = to_pdf(content, hostile), to_docx(content, "x")
    assert len(pdf) < 300_000
    for data in (pdf, word):
        text = extract_text(data).text
        assert "<script>x</script> &" in text
        assert "Line 149 of many" in text
    assert "නිමල්" in extract_text(word).text
    total, pictures = preview(content)
    assert total == len(pictures) > 1
    assert pictures[0].startswith(b"\x89PNG")


def test_letters_are_not_joined_in_the_pdf():
    body = "Certificate, office, flow, affluent"
    content = everything("letter").model_copy(update={"body": body})
    assert body in extract_text(to_pdf(content, "x")).text


def test_file_names():
    assert file_name("Nimal", "CV", "A/B: C*?") == "Nimal_CV_A_B_C"
    assert file_name("නිමල්", "CV", "") == "නිමල්_CV"
    assert file_name("../..", "", "") == "Document"


# Fact checks


def test_numbers():
    assert numbers("Led three people, 1,500 users, 2.5% and Twelve") == {"3", "1500", "2.5", "12"}


@pytest.mark.parametrize(
    ("text", "fine"),
    [
        ("Developed booking APIs using Python", True),
        ("Built 12 booking APIs with Python", False),
        ("Built a dozen or twelve booking APIs with Python", False),
        ("Built booking APIs with Python and Kubernetes", False),
        ("Built booking APIs with Python for Harbour planning", False),  # From another line.
        ("Led work on booking APIs with Python", False),
        ("Expert in booking APIs with Python", False),
        ("Built APIs with Python for [company]", False),
    ],
)
def test_what_a_line_supports(text, fine):
    evidence = Evidence("Built booking APIs with Python", names_to_spot=PROFILE.skills)
    assert evidence.supports(text) is fine


def test_an_unchanged_cv_has_no_notes():
    assert review(PROFILE, PROFILE) == []


def test_the_frame_of_a_letter_is_not_a_claim():
    job = Job(title="Senior Engineer 2")
    template = letter(PROFILE, job, Company(name="Example 7 Ltd"))
    (note,) = review(template, PROFILE, [job.title, "Example 7 Ltd"])
    assert note.startswith("Fill in or remove")
    done = template.model_copy(update={"body": "I tuned SQL queries for 40 hotels."})
    assert review(done, PROFILE, [job.title]) == []


def test_changed_facts_are_noticed():
    cv = PROFILE.model_copy(deep=True)
    cv.phone = "+94 77 000 0000"
    cv.skills = [*cv.skills, "Kubernetes", "Falconry"]
    cv.experience[0].title = "Senior Engineer"
    cv.experience[1].end = "2021"
    cv.education[0].qualification = "MSc in IT"
    cv.certifications = ["Pilot"]
    cv.summary = "Developer with 9 years. [add more]"
    notes = " ".join(review(cv, PROFILE))
    for part in ("phone is different", "Kubernetes", "Falconry", "“Senior Engineer”", "“Intern”",
                 "“MSc in IT”", "Pilot", ": 9.", "[add more]", "a senior role"):  # fmt: skip
        assert part in notes
    assert review(cv, None)[-1].startswith("Your profile is not saved")


# Drafts


def test_unsupported_wording_is_refused_and_nothing_is_lost(assisted, ai):
    job_id = add(assisted)
    assert draft(assisted, job_id)["status"] == "completed"
    cv = latest(assisted, job_id)
    assert (cv["origin"], cv["version"], cv["notes"]) == ("codex", 1, [])
    content = cv["content"]
    assert content["experience"][0]["description"].split("\n") == [
        "Tuned SQL queries for 40 hotels",
        "Built booking APIs with Python",  # Their own words, instead of the invented award.
        "Wrote to nimal@example.com every day",  # Codex left it out.
    ]
    assert content["skills"] == ["SQL", "Python", "Harbour planning"]
    assert content["summary"] == "Developer who builds booking APIs with Python."
    assert cv["changes"] == {
        "reworded": [
            {"place": "Summary", "before": "Backend developer.", "after": content["summary"]}
        ],
        "refused": 1,
    }
    same = ("full_name", "email", "phone", "location", "links", "education", "certifications")
    assert all(content[key] == PROFILE.model_dump(mode="json")[key] for key in same)


@pytest.mark.parametrize(
    "texts",
    [
        ["Tuned SQL queries for hotels"],  # The number is gone.
        ["Tuned queries for 40 hotels"],  # The skill is gone.
        ["Delighted customers worldwide through visionary SQL thinking across 40 hotels"],
        ["Tuned SQL queries for 40 hotels", "Saved them 30 percent"],
    ],
)
def test_a_changed_line_stays_as_it_was(texts):
    points = [{"line": 2, "text": text} for text in texts]
    answer = CV_DRAFT | {"experience": [{"job": 1, "points": points}, {"job": 9, "points": points}]}
    result = _cv(1, PROFILE, CvDraft.model_validate(answer))
    lines = result.content.experience[0].description.split("\n")
    assert sorted(lines) == [
        "Built booking APIs with Python",
        "Tuned SQL queries for 40 hotels",
        "Wrote to nimal@example.com every day",
    ]
    assert result.changes["refused"] == 1


def test_a_line_can_be_reworded_or_split():
    points = [{"line": 1, "text": "Developed Python APIs for booking"}]
    points += [
        {"line": 2, "text": "Tuned SQL queries"},
        {"line": 2, "text": "Worked for 40 hotels"},
    ]
    answer = CV_DRAFT | {"experience": [{"job": 1, "points": points}]}
    result = _cv(1, PROFILE, CvDraft.model_validate(answer))
    assert result.changes["refused"] == 0
    assert result.content.experience[0].description.startswith(
        "Developed Python APIs for booking\nTuned SQL queries\nWorked for 40 hotels\n"
    )
    assert PROFILE.experience[0].description.startswith("• Built")  # The profile is untouched.


def test_a_useless_draft_is_a_failure(assisted, ai):
    answer = copy.deepcopy(CV_DRAFT) | {"summary": "An expert with 15 years in Kubernetes."}
    ai.replies = [answer, {"paragraphs": ["  "]}]
    job_id = add(assisted)
    for kind in ("cv", "cover_letter"):
        assert draft(assisted, job_id, kind)["error_code"] == "malformed"
    assert assisted.get("/api/v1/documents").json() == []


def test_a_letter_draft_is_checked(assisted, ai):
    job_id = add(assisted, "Backend Developer", "Example Harbour")
    assert draft(assisted, job_id, "cover_letter")["status"] == "completed"
    document = latest(assisted, job_id, "cover_letter")
    content = document["content"]
    assert content["full_name"] == "Nimal Testperson"  # Added here, not by Codex.
    assert (content["recipient"], content["subject"]) == (
        "Example Harbour",
        "Application for Backend Developer",
    )
    assert "\n\n[why this company interests you]\n\n" in content["body"]
    notes = " ".join(document["notes"])
    assert "[why this company interests you]" in notes
    assert "Kubernetes" in notes
    assert ": 10." in notes


def test_contact_details_are_not_sent(assisted, ai):
    job_id = add(assisted)
    for kind in ("cv", "cover_letter"):
        draft(assisted, job_id, kind)
        prompt = ai.prompts[-1].casefold()
        for private in ("nimal", "testperson", "@example.com", "123 4567", "synthetic road"):
            assert private not in prompt
    assert sent(ai)["candidate"]["experience"][0]["lines"][1] == {
        "line": 2,
        "text": "Tuned SQL queries for 40 hotels",
    }


def test_a_profile_saved_while_codex_works_does_not_mix_in(assisted, ai):
    job_id = add(assisted)
    ai.hold.clear()
    path = f"/api/v1/jobs/{job_id}/documents/draft"
    task = assisted.post(path, json={"kind": "cv"}).json()
    assert ai.started.wait(5)
    changed = copy.deepcopy(PERSON)
    changed["experience"].insert(0, {"title": "Gardener", "description": "Grew roses"})
    body = {"version": 1, "profile": changed}
    assert assisted.put("/api/v1/profile", json=body).status_code == 200
    ai.hold.set()
    assert finished(assisted, task["id"])["status"] == "completed"
    assert len(latest(assisted, job_id)["content"]["experience"]) == 2


def test_a_cancelled_draft_leaves_no_document(assisted, ai):
    job_id = add(assisted)
    ai.hold.clear()
    path = f"/api/v1/jobs/{job_id}/documents/draft"
    task = assisted.post(path, json={"kind": "cv"}).json()
    assert ai.started.wait(5)
    assisted.post(f"/api/v1/tasks/{task['id']}/cancel")
    assert finished(assisted, task["id"])["status"] == "cancelled"
    assert assisted.get("/api/v1/documents").json() == []


# Versions


def test_documents_work_without_codex_and_keep_every_version(ready, ai):
    job_id = add(ready)
    first = start(ready, job_id)
    assert (first["version"], first["origin"], first["notes"]) == (1, "profile", [])
    path = f"/api/v1/documents/{first['id']}"
    edited = first["content"] | {"summary": "Edited."}
    second = ready.patch(path, json={"content": edited}).json()
    assert (second["version"], second["origin"]) == (2, "edited")
    assert ready.patch(path, json={"content": edited}).json()["id"] == second["id"]  # No change.
    third = ready.patch(path, json={"content": first["content"]}).json()  # An old one is back.
    assert [version["version"] for version in third["versions"]] == [3, 2, 1]
    assert ready.get(path).json()["content"] == first["content"]
    start(ready, job_id, "cover_letter")
    rows = ready.get("/api/v1/documents").json()
    assert [(row["kind"], row["version"]) for row in rows] == [("cover_letter", 1), ("cv", 3)]
    assert rows[0]["company"] == "Example Ltd"
    # The profile itself never changes.
    assert ready.get("/api/v1/profile").json()["profile"]["summary"] == "Backend developer."
    assert ai.prompts == []


def test_invalid_edits_name_the_field(ready):
    document = start(ready, add(ready))
    content = copy.deepcopy(document["content"])
    content["experience"][1]["end"] = "soon"
    response = ready.patch(f"/api/v1/documents/{document['id']}", json={"content": content})
    assert response.status_code == 422
    fields = [detail["field"] for detail in response.json()["details"]]
    assert fields == [["body", "content", "experience", 1, "end"]]


def test_downloads_and_preview(ready):
    document = start(ready, add(ready))
    path = f"/api/v1/documents/{document['id']}"
    for name in ("pdf", "docx"):
        response = ready.get(f"{path}/download", params={"format": name})
        assert response.status_code == 200
        assert (
            f"''Nimal_Testperson_CV_Example_Ltd.{name}" in response.headers["content-disposition"]
        )
        assert "Tuned SQL queries for 40 hotels" in words(extract_text(response.content).text)
    assert ready.get(f"{path}/download?format=exe").status_code == 422
    shown = ready.get(f"{path}/preview").json()
    assert shown["total"] == 1
    assert shown["pages"][0].startswith("data:image/png;base64,")


def test_what_is_missing_is_explained(client, ai):
    job_id = add(client, text=None)
    path = f"/api/v1/jobs/{job_id}/documents"
    state = client.get(path).json()
    assert state["unavailable"] == "Save your profile first."
    assert client.post(path, json={"kind": "cv"}).status_code == 409
    body = {"version": 0, "profile": PERSON}
    assert client.put("/api/v1/profile", json=body).status_code == 200
    state = client.get(path).json()
    assert (state["enabled"], state["unavailable"]) == (False, None)
    assert "no description" in state["draft_unavailable"]
    assert client.post(f"{path}/draft", json={"kind": "cv"}).json()["code"] == "ai_off"
    assert client.post("/api/v1/jobs/999/documents", json={"kind": "cv"}).status_code == 404
    assert client.get("/api/v1/jobs/999/documents").status_code == 404
    for suffix in ("", "/preview", "/download?format=pdf"):
        assert client.get(f"/api/v1/documents/999{suffix}").status_code == 404
    assert ai.prompts == []
