"""Documents with invented people and employers. The AI is a stand-in."""

import base64
import copy
import io
import zipfile

import cvs
import docx
import pymupdf
import pytest
from docx.oxml.ns import qn
from fake_ai import CV_DRAFT
from sqlalchemy import select
from sqlalchemy.orm import Session
from test_ai_tasks import finished, on  # noqa: F401
from test_reports import add, sent

from careerpilot.ai.drafts import CvDraft, _cv, after_edit
from careerpilot.documents.content import Letter, letter, parse
from careerpilot.documents.facts import Evidence, numbers, review
from careerpilot.documents.files import file_name, preview, room, rows, to_docx, to_pdf
from careerpilot.models import AITask, Company, Document, Job
from careerpilot.profile.extract import extract_text
from careerpilot.profile.markup import plain
from careerpilot.profile.photo import round_photo
from careerpilot.profile.schema import ProfileData

PERSON = {
    "full_name": "Nimal Testperson",
    "headline": "Backend Engineer (Python, SQL)",
    "email": "nimal@example.com",
    "phone": "+94 77 123 4567",
    "location": "Kandy, Sri Lanka",
    "links": ["https://github.com/nimal-example"],
    "summary": "Backend developer who builds **booking software** for hotels and ferries in many "
    "different places, and who fixes difficult notification traffic.",
    "skills": [
        "Python",
        "SQL",
        "Harbour planning (docks, ferries)",
        "Playwright",
        "Teamwork",
        "Clear writing",
    ],
    "skill_groups": [
        {"name": "Languages & Data", "skills": ["Python", "SQL"]},
        {"name": "Work", "skills": ["Harbour planning (docks, ferries)", "Playwright"]},
        {"name": "Soft skills", "skills": ["Teamwork", "Clear writing"]},
    ],
    "experience": [
        {
            "title": "Software Engineer",
            "company": "Example Hotels",
            "location": "Sri Lanka",
            "start": "2021-03",
            "current": True,
            "description": "• Built **booking APIs** with Python\n"
            "• Tuned SQL queries for 40 hotels\n• Wrote to nimal@example.com every day",
        },
        {
            "title": "Intern Developer",
            "company": "Example Ferries (Pvt) Ltd",
            "location": "Sri Lanka",
            "start": "2019",
            "end": "2020",
        },
    ],
    "education": [
        {
            "qualification": "BSc (Hons) in Computing",
            "institution": "University of Examples",
            "grade": "Second Class Upper Division",
            "score": "GPA: 3.5/4.0",
            "start": "2016-10",
            "end": "2020-04",
        }
    ],
    "projects": [
        {
            "name": "Ferry Finder - Timetable",
            "technologies": "Python 3, SQL",
            "links": ["https://ferry.example.com/", "https://github.com/nimal-example/ferry"],
            "description": "• Built an end-to-end **timetable** for certificate offices",
        }
    ],
    "certifications": ["Example Cloud Certificate"],
    "languages": ["Sinhala", "English"],
    "achievements": [{"text": "**Dean's List** for an invented year", "date": "2018-06"}],
    "references": [
        {
            "name": "Dr. Kamala Sample",
            "role": "Senior Lecturer",
            "organisation": "University of Examples",
            "email": "kamala@example.com",
            "phone": "+94 77 111 1111",
        },
        {
            "name": "Mr. Ruwan Sample",
            "role": "Lead Engineer",
            "organisation": "Example Ltd",
            "email": "ruwan@example.com",
            "phone": "+94 77 222 2222",
        },
    ],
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


def printed(pdf):
    """The text as other programs read it, with joined letters if there were any."""
    with pymupdf.open(stream=pdf, filetype="pdf") as document:
        return words(" ".join(page.get_text() for page in document))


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
    photo = round_photo(cvs.photo())
    pdf, word = to_pdf(content, "Synthetic", photo), to_docx(content, "Synthetic", photo)
    spans = [span.text for row in rows(content) for span in (*row.left, *row.right)]
    expected = "".join(words(" ".join(spans)).split())
    assert printed(pdf).replace(" ", "") == expected
    assert words(extract_text(word).text).replace(" ", "") == expected
    assert printed(pdf) == words(extract_text(word).text)
    with pymupdf.open(stream=pdf, filetype="pdf") as opened:
        assert opened.metadata["title"] == "Synthetic"
        assert opened.page_count == 1
        assert len(opened[0].get_images()) == (1 if kind == "cv" else 0)
    opened = docx.Document(io.BytesIO(word))
    assert opened.core_properties.author == "Nimal Testperson"
    assert len(opened.element.body.findall(f".//{qn('wp:anchor')}")) == (1 if kind == "cv" else 0)


def test_a_cv_can_be_imported_again_without_losing_a_fact(client):
    """Every section, bold words, links behind words, columns and the photo."""
    pdf = to_pdf(PROFILE, "x", round_photo(cvs.photo()))
    draft = client.post("/api/v1/profile/import", files={"file": ("cv.pdf", pdf)}).json()
    expected = PROFILE.model_dump(
        mode="json",
        exclude={
            "show_photo",
            "first_section",
            "cv_theme",
            "section_order",
            "hidden_sections",
            "academic_awards",
        },
    )
    assert draft["profile"] == expected | {"references": []}  # They are not on the CV.
    assert (draft["unplaced"], draft["warnings"]) == ("", [])
    assert base64.b64decode(draft["photo"]).startswith(b"\x89PNG")


def test_navy_theme_reaches_preview_and_both_exports():
    cv = PROFILE.model_copy(update={"cv_theme": "navy"})
    with pymupdf.open(stream=to_pdf(cv, "CV"), filetype="pdf") as pdf:
        spans = [
            span
            for block in pdf[0].get_text("dict")["blocks"]
            for line in block.get("lines", [])
            for span in line["spans"]
        ]
        assert any(
            span["color"] == 0x17365D and cv.full_name.upper() == span["text"] for span in spans
        )

    word = docx.Document(io.BytesIO(to_docx(cv, "CV")))
    assert str(word.paragraphs[0].runs[0].font.color.rgb) == "17365D"
    assert preview(cv)[1] != preview(PROFILE)[1]


def test_links_work_in_the_pdf():
    with pymupdf.open(stream=to_pdf(PROFILE, "x"), filetype="pdf") as opened:
        links = {link["uri"]: link["from"] for link in opened[0].get_links()}
    assert len(links) == 4
    assert links["https://ferry.example.com/"].width > 40  # All of "Live demo".


def test_profile_portfolio_link_keeps_its_url_in_both_exports():
    url = "https://designer.example.com/work"
    cv = PROFILE.model_copy(update={"links": [*PROFILE.links, url]})
    with pymupdf.open(stream=to_pdf(cv, "CV"), filetype="pdf") as pdf:
        # MuPDF may extract the rendered tf ligature under its glyph name.
        assert "Portfolio" in pdf[0].get_text().replace("\u019e", "tf")
        assert url not in pdf[0].get_text()
        assert any(link.get("uri") == url for link in pdf[0].get_links())

    word = docx.Document(io.BytesIO(to_docx(cv, "CV")))
    assert any(
        link.text == "Portfolio" and link.url == url
        for paragraph in word.paragraphs
        for link in paragraph.hyperlinks
    )


def test_the_photo_can_be_left_out():
    content = PROFILE.model_copy(update={"show_photo": False})
    photo = round_photo(cvs.photo())
    with pymupdf.open(stream=to_pdf(content, "x", photo), filetype="pdf") as opened:
        assert opened[0].get_images() == []
    assert b"wp:anchor" not in zipfile.ZipFile(io.BytesIO(to_docx(content, "x", photo))).read(
        "word/document.xml"
    )


def test_fonts_never_shrink_and_spare_height_is_spread():
    def look(count):
        content = PROFILE.model_copy(deep=True)
        content.experience[0].description = "\n".join(f"Line {n} of many" for n in range(count))
        with pymupdf.open(stream=to_pdf(content, "x"), filetype="pdf") as opened:
            spans = [
                span
                for page in opened
                for block in page.get_text("dict")["blocks"]
                for line in block.get("lines", [])
                for span in line["spans"]
            ]
            assert {round(span["size"], 1) for span in spans} == {10, 11, 11.5, 13.5, 21}
            heading = next(s for s in spans if s["text"] == "WORK EXPERIENCE")
            return opened.page_count, heading["origin"][1], spans[-1]["bbox"][3]

    short, full, long = (look(count) for count in (6, 21, 40))
    assert (short[0], full[0], long[0]) == (1, 1, 2)
    assert 0 < short[1] - full[1] < 5  # Wider gaps where there is room for them.
    assert 815 < full[2] < 830  # The text reaches the end of the page.


def test_soft_skills_have_their_own_section():
    found = rows(PROFILE)
    titles = [row.left[0].text for row in found if row.style == "heading"]
    assert titles[2:5] == ["TECHNICAL SKILLS", "SOFT SKILLS", "EDUCATION"]
    only = PROFILE.model_copy(update={"skills": ["Teamwork"], "skill_groups": [
        PROFILE.skill_groups[-1].model_copy(update={"skills": ["Teamwork"]})
    ]})  # fmt: skip
    text = [span.text for row in rows(only) for span in row.left]
    assert "SOFT SKILLS" in text
    assert "SKILLS" not in text


# Photo


def test_a_photo_is_kept_apart_from_the_profile(client):
    path = "/api/v1/profile/photo"
    assert client.get(path).status_code == 404
    saved = client.put(path, files={"file": ("me.png", cvs.photo())}).json()
    assert (saved["has_photo"], saved["version"], saved["profile"]) == (True, 0, None)
    body = {"version": 0, "profile": PERSON}
    assert client.put("/api/v1/profile", json=body).json()["has_photo"] is True
    shown = client.get(path)
    assert shown.headers["content-type"] == "image/png"
    round_one = pymupdf.Pixmap(shown.content)
    assert (round_one.width, round_one.height) == (480, 480)
    assert round_one.pixel(0, 0)[3] == 0  # The corner is transparent.
    assert round_one.pixel(240, 240)[3] == 255
    assert client.delete(path).json()["has_photo"] is False
    assert client.get(path).status_code == 404


@pytest.mark.parametrize(
    "data",
    [
        b"<svg/>",
        b"\xff\xd8\xff broken",
        b"\x89PNG\r\n\x1a\n",
        b"\x89PNG\r\n\x1a\n\0\0\0\rIHDR" + b"\0\1\0\0" * 2 + b"\x08\x02\0\0\0",  # Huge.
    ],
)
def test_other_files_are_not_photos(client, data):
    response = client.put("/api/v1/profile/photo", files={"file": ("x.png", data)})
    assert (response.status_code, response.json()["code"]) == (422, "unsupported_photo")


def test_difficult_text_is_safe_in_both_files():
    hostile = "<script>x</script> & <img src='file:///c:/secret'> \x00\x0b ]]>"
    long = "W" * 3000
    description = f"{hostile}\n{long}\n" + "\n".join(f"Line {n} of many" for n in range(150))
    entry = {"title": "නිමල් தமிழ்", "description": description}
    content = PROFILE.model_copy(deep=True)
    content.experience = [type(content.experience[0]).model_validate(entry)]
    pdf, word = to_pdf(content, hostile), to_docx(content, "x")
    assert len(pdf) < 500_000
    for data in (pdf, word):
        text = extract_text(data).text
        assert "<script>x</script> &" in text
        assert "Line 149 of many" in text
    assert "නිමල්" in extract_text(word).text
    total, pictures = preview(content)
    assert total == len(pictures) > 1
    assert pictures[0].startswith(b"\x89PNG")


def test_letters_are_not_joined_in_the_pdf():
    body = "Certificate, office, flow, affluent, end-to-end, tuition attic"
    content = everything("letter").model_copy(update={"body": body})
    assert body in printed(to_pdf(content, "x"))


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
    for part in ("phone is different", "Kubernetes", "Falconry", "“Senior Engineer”",
                 "“Intern Developer”",
                 "“MSc in IT”", "Pilot", ": 9.", "[add more]", "a senior role"):  # fmt: skip
        assert part in notes
    assert review(cv, None)[-1].startswith("Your profile is not saved")


# Drafts


def test_only_cv_drafts_use_the_chosen_model(assisted, ai):
    job_id = add(assisted)
    draft(assisted, job_id)
    draft(assisted, job_id, "cover_letter")
    assert ai.models[-2:] == [("gpt-6.2-sol", "medium"), (None, "low")]


def test_unsupported_wording_is_refused_and_nothing_is_lost(assisted, ai):
    job_id = add(assisted)
    assert draft(assisted, job_id)["status"] == "completed"
    cv = latest(assisted, job_id)
    assert (cv["origin"], cv["version"], cv["notes"]) == ("codex", 1, [])
    content = cv["content"]
    assert content["experience"][0]["description"].split("\n") == [
        "Tuned SQL queries for 40 hotels",
        "Built **booking APIs** with Python",  # Their own words, instead of the invented award.
        "Wrote to nimal@example.com every day",  # Codex left it out.
    ]
    assert content["skills"][:3] == ["SQL", "Python", "Harbour planning (docks, ferries)"]
    assert len(content["skills"]) == 6
    assert content["summary"] == "Developer who builds booking APIs with Python."
    assert cv["changes"] == {
        "reworded": [
            {"place": "Summary", "before": plain(PERSON["summary"]), "after": content["summary"]}
        ],
        "refused": 1,
        "terms": [
            {"term": "SQL", "in_cv": True, "proof": "SQL"},
            {"term": "Python", "in_cv": True, "proof": None},
        ],
        "questions": [
            {
                "place": "Software Engineer, Example Hotels",
                "line": "Built booking APIs with Python",
                "question": "How many bookings did the APIs handle?",
            }
        ],
        "left_out": [],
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
        ["Tuned SQL queries for 40 hotels, improving performance"],
        ["Tuned robust SQL queries for 40 hotels"],
    ],
)
def test_a_changed_line_stays_as_it_was(texts):
    points = [{"line": 2, "text": text} for text in texts]
    answer = CV_DRAFT | {
        "experience": [
            {"job": 1, "points": points, "leave_out": []},
            {"job": 9, "points": points, "leave_out": []},
        ]
    }
    result = _cv(1, PROFILE, CvDraft.model_validate(answer))
    lines = result.content.experience[0].description.split("\n")
    assert sorted(lines) == [
        "Built **booking APIs** with Python",
        "Tuned SQL queries for 40 hotels",
        "Wrote to nimal@example.com every day",
    ]
    assert result.changes["refused"] == 1


def test_a_line_can_be_reworded_or_split():
    points = [{"line": 1, "text": "Developed booking APIs in Python"}]
    points += [
        {"line": 2, "text": "Tuned SQL queries"},
        {"line": 2, "text": "Worked for 40 hotels"},
    ]
    answer = CV_DRAFT | {"experience": [{"job": 1, "points": points, "leave_out": []}]}
    result = _cv(1, PROFILE, CvDraft.model_validate(answer))
    assert result.changes["refused"] == 0
    assert result.content.experience[0].description.startswith(
        "Developed **booking APIs** in Python\nTuned SQL queries\nWorked for 40 hotels\n"
    )
    assert PROFILE.experience[0].description.startswith("• Built")  # The profile is untouched.


def tailored(**answer):
    return _cv(1, PROFILE, CvDraft.model_validate(CV_DRAFT | {"experience": []} | answer))


@pytest.mark.parametrize(
    ("title", "focus", "headline"),
    [
        ("Backend Engineer", ["SQL", "Python", "Juggling"], "Backend Engineer | SQL, Python"),
        ("Backend Engineer (Python, SQL)", ["SQL"], "Backend Engineer | SQL"),  # Not twice.
        ("software engineer", ["Playwright"], "Software Engineer | Playwright"),
        (
            "Backend Engineer",
            ["Harbour planning (docks, ferries)", "SQL"],
            "Backend Engineer | Harbour planning, SQL",
        ),
        ("Senior Architect", ["SQL"], PERSON["headline"]),  # Never held.
        ("Backend Engineer", ["Kubernetes"], PERSON["headline"]),
    ],
)
def test_a_headline_has_only_own_titles_and_skills(title, focus, headline):
    assert tailored(title=title, focus=focus).content.headline == headline


def test_a_headline_fits_on_one_line():
    long = ["Distributed message processing", "Relational database administration"]
    person = PROFILE.model_copy(update={"skills": [*PROFILE.skills, *long]})
    answer = CvDraft.model_validate(
        CV_DRAFT | {"experience": [], "title": "Backend Engineer", "focus": ["SQL", *long]}
    )
    headline = _cv(1, person, answer).content.headline
    assert headline == "Backend Engineer | SQL, Distributed message processing"


@pytest.mark.parametrize(
    ("line", "text", "used"),
    [
        ("Contributed to a booking API", "Built a booking API", False),
        ("Contributed to a booking API", "Contributed to building a booking API", True),
        ("Contributed to a booking API", "Contributed to the release of a booking API", False),
        ("Implemented a booking API", "Deployed a booking API", False),
        ("Deployed a booking API", "Released a booking API", False),
        ("Worked on a booking API", "Owned a booking API", False),
    ],
)
def test_a_contribution_does_not_become_more(line, text, used):
    job = PROFILE.experience[0].model_copy(update={"description": f"{line}\nWrote the user guide"})
    person = PROFILE.model_copy(update={"experience": [job]})
    points = [{"line": 1, "text": text}, {"line": 2, "text": "Wrote the guide for users"}]
    entry = {"job": 1, "points": points, "leave_out": []}
    answer = CvDraft.model_validate(CV_DRAFT | {"experience": [entry]})
    first = _cv(1, person, answer).content.experience[0].description.split("\n")[0]
    assert first == (text if used else line)


def test_a_new_line_ends_like_the_old_one():
    job = PROFILE.experience[0].model_copy(update={"description": "Built a booking API in Python."})
    person = PROFILE.model_copy(update={"experience": [job]})
    points = [{"line": 1, "text": "Developed a booking API in Python"}]
    entry = {"job": 1, "points": points, "leave_out": []}
    cv = _cv(1, person, CvDraft.model_validate(CV_DRAFT | {"experience": [entry]})).content
    assert cv.experience[0].description == "Developed a booking API in Python."


def test_a_skill_shown_in_a_job_stays_in_the_list():
    more = ["Pottery", "Rowing", "Sewing"]
    job = PROFILE.experience[0].model_copy(update={"description": "Taught pottery to guests"})
    person = PROFILE.model_copy(update={"skills": [*PROFILE.skills, *more], "experience": [job]})
    answer = CvDraft.model_validate(CV_DRAFT | {"experience": [], "leave_out_skills": more})
    skills = _cv(1, person, answer).content.skills
    assert "Pottery" in skills
    assert "Rowing" not in skills


def test_what_does_not_help_is_left_out_and_listed():
    entry = {"job": 1, "points": [], "leave_out": [3, 7]}
    result = tailored(experience=[entry], leave_out_skills=["Playwright"], leave_out_projects=[1])
    cv = result.content
    assert cv.experience[0].description == (
        "Built **booking APIs** with Python\nTuned SQL queries for 40 hotels"
    )
    assert len(cv.projects) == 1  # The only one stays.
    assert len(cv.skills) == len(PROFILE.skills)  # A short list stays whole.
    assert result.changes["left_out"] == [
        {
            "place": "Software Engineer, Example Hotels",
            "text": "Wrote to nimal@example.com every day",
        }
    ]
    assert len(PROFILE.experience[0].description.split("\n")) == 3


def test_most_of_a_job_is_never_left_out():
    entry = {"job": 1, "points": [], "leave_out": [1, 2, 3]}
    result = tailored(experience=[entry])
    assert result.content.experience[0].description == PROFILE.experience[0].description
    assert result.changes["left_out"] == []


def test_projects_and_skills_can_be_left_out():
    more = ["Pottery", "Rowing", "Sewing"]
    person = PERSON | {
        "skills": [*PERSON["skills"], *more],
        "skill_groups": [{"name": "Hobbies", "skills": more}, *PERSON["skill_groups"]],
        "projects": [*PERSON["projects"], {"name": "Lamp", "description": "Made a lamp"}],
    }
    question = {"section": "projects", "number": 2, "line": 1, "question": "How bright is it?"}
    answer = CV_DRAFT | {
        "leave_out_projects": [2],
        "leave_out_skills": [*more, "Python"],  # The advert asks for Python.
        "questions": [question],
    }
    profile = ProfileData.model_validate(person)
    lamp = profile.projects[1].model_dump(mode="json")
    result = _cv(1, profile, CvDraft.model_validate(answer))
    cv = result.content
    assert [project.name for project in cv.projects] == ["Ferry Finder - Timetable"]
    assert set(cv.skills) == set(PERSON["skills"])
    assert cv.skill_groups[0].name == "Languages & Data"  # The most relevant group is first.
    assert "Hobbies" not in [group.name for group in cv.skill_groups]
    assert result.changes["left_out"] == [
        {
            "place": "Skills",
            "text": "Pottery, Rowing, Sewing",
            "skills": more,
            "skill_groups": [{"name": "Hobbies", "skills": more}],
        },
        {"place": "Projects", "text": "Lamp", "project": lamp},
    ]
    assert result.changes["questions"] == []

    # What the user adds back is no longer listed. The rest stays, also after an edit.
    cv.projects.append(profile.projects[1])
    left = after_edit(result.changes, cv)["left_out"]
    assert [item["place"] for item in left] == ["Skills"]
    assert after_edit(result.changes, profile)["left_out"] == []


def test_references_are_never_on_a_cv(ready):
    """Also not on CVs that were saved while there was a choice to show them."""
    job_id = add(ready)
    started = start(ready, job_id)
    assert started["content"]["references"] == []
    old = PERSON | {"show_references": True}
    with Session(ready.app.state.engine) as session:
        session.get(Document, started["id"]).content_json = old
        session.commit()
    path = f"/api/v1/documents/{started['id']}"
    assert ready.get(path).json()["content"]["references"] == []
    edited = ready.patch(path, json={"content": old | {"headline": "Engineer"}})
    assert edited.json()["content"]["references"] == []
    for content in (parse("cv", old), PROFILE):
        pdf, word = to_pdf(content, "Synthetic"), to_docx(content, "Synthetic")
        for text in (printed(pdf), words(extract_text(word).text)):
            assert "Kamala" not in text
            assert "references" not in text.casefold()
    # The user's own notes about them are not deleted.
    assert len(ready.get("/api/v1/profile").json()["profile"]["references"]) == 2


def headings(content):
    return [row.left[0].text for row in rows(content) if row.style == "heading"]


@pytest.mark.parametrize(
    ("first", "expected"),
    [
        ("auto", ["WORK EXPERIENCE", "PROJECTS", "TECHNICAL SKILLS"]),
        ("projects", ["PROJECTS", "WORK EXPERIENCE", "TECHNICAL SKILLS"]),
        ("education", ["EDUCATION", "CERTIFICATIONS", "WORK EXPERIENCE"]),
    ],
)
def test_the_first_section_can_be_chosen(first, expected):
    content = PROFILE.model_copy(update={"first_section": first})
    assert headings(content)[:3] == expected
    assert sorted(headings(content)) == sorted(headings(PROFILE))
    for text in (printed(to_pdf(content, "x")), words(extract_text(to_docx(content, "x")).text)):
        places = [text.index(heading) for heading in expected]
        assert places == sorted(places)


def test_custom_layout_and_hidden_sections_reach_both_exports():
    cv = PROFILE.model_copy(
        update={
            "cv_theme": "minimal",
            "section_order": ["skills", "education", "projects"],
            "hidden_sections": ["experience"],
            "academic_awards": True,
        }
    )
    assert headings(cv)[:4] == ["TECHNICAL SKILLS", "SOFT SKILLS", "EDUCATION", "PROJECTS"]
    assert "ACHIEVEMENTS" not in headings(cv)
    for export in (to_pdf, to_docx):
        text = words(extract_text(export(cv, "CV")).text)
        assert "WORK EXPERIENCE" not in text
        assert text.index("TECHNICAL SKILLS") < text.index("EDUCATION")
    assert cv.experience


def test_skill_categories_cannot_add_or_duplicate_skills():
    result = tailored(
        categories=[
            {"name": "Languages", "skills": ["Python", "Python", "MadeUpLanguage"]},
            {"name": "Backend", "skills": ["Python"]},
        ],
        terms=[{"term": "Python", "profile_quote": "Python", "priority": "required"}],
    )
    all_skills = [skill for group in result.content.skill_groups for skill in group.skills]
    assert all_skills.count("Python") == 1
    assert "MadeUpLanguage" not in all_skills
    assert after_edit(result.changes, result.content)["terms"][0]["priority"] == "required"


def test_empty_sections_disappear():
    empty = {
        "full_name": "Synthetic Person With A Very Long Invented Family Name",
        "first_section": "education",
    }
    groups = [{"name": "Testing", "skills": []}, {"name": "Soft skills", "skills": []}]
    content = ProfileData.model_validate(empty | {"skill_groups": groups})
    assert headings(content) == []
    assert printed(to_pdf(content, "x")) == content.full_name.upper()
    assert words(extract_text(to_docx(content, "x")).text) == content.full_name.upper()


def test_a_long_cv_keeps_headings_with_their_text_and_nothing_is_cut():
    """At every length, so that each heading comes near the end of a page once."""
    jobs = [
        PROFILE.experience[0].model_copy(
            update={
                "title": f"Engineer {n}",
                "description": "Built APIs\nWrote tests\n" + "W" * 300,
            }
        )
        for n in range(9)
    ]
    for extra in range(0, 40, 3):
        long = "\n".join(f"Line {n} with some more words" for n in range(extra))
        first = jobs[0].model_copy(update={"description": long})
        content = PROFILE.model_copy(update={"experience": [first, *jobs]})
        with pymupdf.open(stream=to_pdf(content, "x"), filetype="pdf") as opened:
            assert opened.page_count > 1
            for page in opened:
                spans = [
                    span
                    for block in page.get_text("dict")["blocks"]
                    for line in block.get("lines", [])
                    for span in line["spans"]
                ]
                assert max(span["bbox"][2] for span in spans) <= page.rect.x1 - 20
                assert max(span["bbox"][3] for span in spans) <= page.rect.y1
                last = max(spans, key=lambda span: span["origin"][1])
                assert round(last["size"], 1) < 11  # Neither a heading nor a job title.


def test_codex_picks_the_first_section_unless_the_user_did():
    assert tailored().content.first_section == "experience"
    result = tailored(first_section="education")
    assert result.content.first_section == "education"
    assert result.changes["reworded"][-1]["place"] == "First section"
    person = PROFILE.model_copy(update={"first_section": "projects"})
    answer = CvDraft.model_validate(CV_DRAFT | {"first_section": "education"})
    assert _cv(1, person, answer).content.first_section == "projects"
    nothing = PROFILE.model_copy(update={"projects": []})
    answer = CvDraft.model_validate(CV_DRAFT | {"first_section": "projects"})
    assert _cv(1, nothing, answer).content.first_section == "auto"


def test_a_new_draft_keeps_how_the_user_made_the_cv_look(assisted, ai):
    job_id = add(assisted)
    draft(assisted, job_id)
    cv = latest(assisted, job_id)
    look = {"show_photo": False, "first_section": "projects", "cv_theme": "navy"}
    path = f"/api/v1/documents/{cv['id']}"
    assert assisted.patch(path, json={"content": cv["content"] | look}).status_code == 200
    for _ in range(2):  # Also in the draft after the next one.
        draft(assisted, job_id)
        content = latest(assisted, job_id)["content"]
        assert {key: content[key] for key in look} == look
    start(assisted, job_id)  # Starting again from the profile.
    draft(assisted, job_id)
    content = latest(assisted, job_id)["content"]
    assert (content["show_photo"], content["first_section"]) == (True, "experience")


def test_a_needless_summary_is_left_out_and_can_come_back():
    result = tailored(summary="")
    assert result.content.summary == ""
    (item,) = result.changes["left_out"]
    assert (item["place"], item["marked"]) == ("Summary", PROFILE.summary)
    assert after_edit(result.changes, result.content)["left_out"] == [item]
    assert after_edit(result.changes, PROFILE)["left_out"] == []


def test_the_room_on_a_page_is_real():
    short = PROFILE
    free = room(short)
    job = short.experience[0]

    def pages(extra):
        text = "\n".join([job.description, *["Another short line"] * extra])
        longer = job.model_copy(update={"description": text})
        experience = [longer, *short.experience[1:]]
        return preview(short.model_copy(update={"experience": experience}))[0]

    assert free > 3
    assert (pages(free), pages(free + 2)) == (1, 2)


def test_a_summary_of_stock_phrases_is_refused():
    entry = {
        "job": 1,
        "points": [{"line": 1, "text": "Developed booking APIs in Python"}],
        "leave_out": [],
    }
    summary = "Passionate developer with a proven track record in Python."
    result = tailored(summary=summary, experience=[entry])
    assert result.content.summary == PROFILE.summary
    assert result.changes["refused"] == 1


def test_a_full_stop_is_not_a_change():
    points = [{"line": 1, "text": "Built booking APIs with Python."}]
    result = tailored(experience=[{"job": 1, "points": points, "leave_out": []}])
    assert result.content.experience[0].description == PROFILE.experience[0].description
    assert [change["place"] for change in result.changes["reworded"]] == ["Summary"]


def test_projects_are_reworded_and_ordered():
    person = PERSON | {
        "projects": [*PERSON["projects"], {"name": "Lamp", "description": "Made a lamp"}]
    }
    profile = ProfileData.model_validate(person)
    projects = [
        {
            "project": 2,
            "points": [{"line": 1, "text": "Made a lamp for 3 hotels"}],
            "leave_out": [],
        },
        {
            "project": 1,
            "points": [{"line": 1, "text": "Created an end-to-end timetable, certificate offices"}],
            "leave_out": [],
        },
    ]
    questions = [
        {"section": "projects", "number": 1, "line": 1, "question": "How many offices use it?"},
        {"section": "projects", "number": 2, "line": 1, "question": "Was it 90% brighter?"},
        {"section": "projects", "number": 7, "line": 1, "question": "What?"},
    ]
    answer = CvDraft.model_validate(CV_DRAFT | {"projects": projects, "questions": questions})
    result = _cv(1, profile, answer)
    lamp, ferry = result.content.projects
    assert (lamp.name, lamp.description) == ("Lamp", "Made a lamp")
    assert ferry.description == "Created an end-to-end **timetable**, certificate offices"
    assert ferry.links == profile.projects[0].links
    assert result.changes["questions"] == [
        {
            "place": "Ferry Finder - Timetable",
            "line": "Created an end-to-end timetable, certificate offices",
            "question": "How many offices use it?",
        }
    ]


def test_missing_terms_are_shown_and_an_edit_updates_the_help(assisted, ai):
    named = [("Python", None), ("3+ years", "BSc (Hons)"), ("python", None), ("SQL", "a circus")]
    terms = [{"term": term, "profile_quote": quote} for term, quote in named]
    ai.replies = [CV_DRAFT | {"terms": terms}]
    job_id = add(assisted)
    draft(assisted, job_id)
    cv = latest(assisted, job_id)
    assert cv["changes"]["terms"] == [
        {"term": "Python", "in_cv": True, "proof": None},
        {"term": "3+ years", "in_cv": False, "proof": "BSc (Hons)"},
        {"term": "SQL", "in_cv": True, "proof": None},  # An invented proof does not count.
    ]
    job = cv["content"]["experience"][0]
    job["description"] = job["description"].replace("with Python", "with Python for 3+ years")
    body = {"content": cv["content"]}
    edited = assisted.patch(f"/api/v1/documents/{cv['id']}", json=body).json()
    assert [term["in_cv"] for term in edited["changes"]["terms"]] == [True, True, True]
    assert edited["changes"]["questions"] == []  # The line was changed.
    assert edited["changes"]["reworded"] == []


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
        for private in (
            "nimal",
            "testperson",
            "@example.com",
            "123 4567",
            "kamala",
            "ruwan",
            "111 1111",
        ):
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
    assert ready.get("/api/v1/profile").json()["profile"]["summary"] == PERSON["summary"]
    assert ai.prompts == []


def test_a_version_or_the_whole_document_can_be_deleted(assisted):
    job_id = add(assisted)
    first = start(assisted, job_id)
    draft(assisted, job_id)
    letter_id = start(assisted, job_id, "cover_letter")["id"]
    other = start(assisted, add(assisted, "Baker"))["id"]
    second = latest(assisted, job_id)
    assert second["version"] == 2

    assert assisted.delete(f"/api/v1/documents/{second['id']}").status_code == 204
    left = latest(assisted, job_id)
    assert (left["id"], [version["version"] for version in left["versions"]]) == (first["id"], [1])
    with Session(assisted.app.state.engine) as session:  # Codex's copy of the draft is gone too.
        task = session.scalars(select(AITask)).one()
        assert (task.status, task.result_json) == ("completed", None)
    assert draft(assisted, job_id)["status"] == "completed"  # A new draft can be asked for.

    path = f"/api/v1/documents/{first['id']}?all_versions=true"
    assert assisted.delete(path).status_code == 204
    assert assisted.delete(path).status_code == 404
    rows = assisted.get("/api/v1/documents").json()
    assert {row["id"] for row in rows} == {letter_id, other}
    assert start(assisted, job_id)["version"] == 1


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
    assert shown["room"] >= 0
    assert shown["extracted"].index("WORK EXPERIENCE") < shown["extracted"].index("PROJECTS")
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
