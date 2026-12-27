import pytest
from fastapi.testclient import TestClient

from careerpilot.app import create_app
from careerpilot.profile.schema import ProfileData

PROFILE = {
    "full_name": "Nimal Testperson",
    "email": "nimal@example.com",
    "phone": "+94 77 000 0000",
    "location": "Colombo",
    "links": ["https://example.com/nimal"],
    "summary": "Synthetic summary",
    "skills": ["Python", "SQL"],
    "experience": [
        {
            "title": "Engineer",
            "company": "Example Ltd",
            "location": "",
            "start": "2023-01",
            "end": None,
            "current": True,
            "description": "• Built things",
        }
    ],
    "education": [
        {
            "qualification": "BSc",
            "institution": "University of Examples",
            "start": "2018",
            "end": "2022",
            "details": "",
        }
    ],
    "certifications": [],
    "languages": ["English"],
}
PREFERENCES = {
    "roles": ["Backend Engineer"],
    "locations": ["Colombo"],
    "work_modes": ["hybrid", "remote"],
    "salary": {"minimum": 200000, "currency": "LKR", "period": "month"},
    "eligibility": {"countries": ["Sri Lanka"], "willing_to_relocate": False},
}


def put(client, profile, version=0):
    return client.put("/api/v1/profile", json={"version": version, "profile": profile})


def test_nothing_is_saved_at_first(client):
    empty = {"version": 0, "updated_at": None, "profile": None, "has_photo": False}
    assert client.get("/api/v1/profile").json() == empty
    preferences = client.get("/api/v1/preferences").json()
    assert preferences["roles"] == []
    assert preferences["salary"] is None
    assert preferences["eligibility"] == {"countries": [], "willing_to_relocate": None}


def test_profile_and_preferences_survive_a_restart(config):
    with TestClient(create_app(config), base_url=config.url) as client:
        assert put(client, PROFILE).json()["version"] == 1
        assert client.put("/api/v1/preferences", json=PREFERENCES).status_code == 200
    with TestClient(create_app(config), base_url=config.url) as client:
        saved = client.get("/api/v1/profile").json()
        assert saved["profile"] == ProfileData.model_validate(PROFILE).model_dump(mode="json")
        assert saved["updated_at"].endswith("Z")
        assert client.get("/api/v1/preferences").json() == PREFERENCES


def test_version_changes_only_when_facts_change(client):
    assert put(client, PROFILE).json()["version"] == 1
    assert put(client, PROFILE, 1).json()["version"] == 1
    assert put(client, PROFILE | {"location": "Kandy"}, 1).json()["version"] == 2


def test_an_outdated_edit_does_not_overwrite_newer_facts(client):
    put(client, PROFILE)
    response = put(client, PROFILE | {"location": "Galle"}, 0)
    assert response.status_code == 409
    assert response.json()["code"] == "conflict"
    assert client.get("/api/v1/profile").json()["profile"]["location"] == "Colombo"


def test_preferences_can_come_before_the_profile(client):
    client.put("/api/v1/preferences", json=PREFERENCES)
    assert client.get("/api/v1/profile").json()["profile"] is None
    assert put(client, PROFILE).json()["version"] == 1
    assert client.get("/api/v1/preferences").json() == PREFERENCES


JOB = PROFILE["experience"][0]


@pytest.mark.parametrize(
    ("change", "field"),
    [
        ({"full_name": "  "}, ["full_name"]),
        ({"email": "nope"}, ["email"]),
        ({"links": ["javascript:alert(1)"]}, ["links", 0]),
        ({"skills": [""]}, ["skills", 0]),
        ({"experience": [JOB | {"title": ""}]}, ["experience", 0, "title"]),
        ({"experience": [JOB | {"start": "Jan 2023"}]}, ["experience", 0, "start"]),
        ({"experience": [JOB | {"start": "2023-13"}]}, ["experience", 0, "start"]),
        ({"experience": [JOB | {"end": "2024"}]}, ["experience", 0]),
        ({"experience": [JOB | {"current": False, "end": "2022-12"}]}, ["experience", 0]),
        ({"invented": "x"}, ["invented"]),
    ],
)
def test_invalid_profiles_name_the_field(client, change, field):
    response = put(client, PROFILE | change)
    assert response.status_code == 422
    (detail,) = response.json()["details"]
    assert detail["field"] == ["body", "profile", *field]
    assert not detail["problem"].startswith("Value error")
    assert client.get("/api/v1/profile").json()["profile"] is None


def test_problems_are_explained_in_plain_words(client):
    job = JOB | {"title": "", "start": "September 2023", "company": "x" * 201}
    details = put(client, PROFILE | {"experience": [job]}).json()["details"]
    assert {detail["field"][-1]: detail["problem"] for detail in details} == {
        "title": "This is required",
        "start": "Use a year such as 2024, or a year and month such as 2024-06",
        "company": "Use at most 200 characters",
    }


def test_values_are_tidied(client):
    messy = PROFILE | {"full_name": " Nimal ", "skills": ["Python", "python ", "SQL"]}
    saved = put(client, messy).json()["profile"]
    assert (saved["full_name"], saved["skills"]) == ("Nimal", ["Python", "SQL"])


@pytest.mark.parametrize(
    "change",
    [
        {"work_modes": ["moon"]},
        {"salary": {"minimum": 0, "currency": "LKR", "period": "month"}},
        {"salary": {"minimum": 5, "currency": "rupees", "period": "month"}},
    ],
)
def test_invalid_preferences_are_refused(client, change):
    assert client.put("/api/v1/preferences", json=PREFERENCES | change).status_code == 422
