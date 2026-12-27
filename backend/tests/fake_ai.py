"""A stand-in for Codex. It answers at once, or waits when a test asks it to."""

import json
import threading

from careerpilot.ai.provider import AIError, Answer, Cancelled, Health

JOB_REPORT = {
    "summary": "An invented summary.",
    "requirements": [
        {
            "requirement": "Python",
            "importance": "required",
            "status": "met",
            "advert_quote": "Python",
            "profile_quote": "Python",
            "explanation": "You list Python as a skill.",
        },
        {
            "requirement": "SQL",
            "importance": "advantage",
            "status": "not_shown",
            "advert_quote": "SQL",
            "profile_quote": None,
            "explanation": "Your profile does not mention SQL.",
        },
        {
            "requirement": "Ten years of juggling",
            "importance": "required",
            "status": "met",
            "advert_quote": "must juggle",  # Not in any advert.
            "profile_quote": None,
            "explanation": "Invented.",
        },
    ],
    "conditions": [],
    "keywords": ["Python", "SQL", "Juggling"],
    "unknowns": ["The salary is not stated."],
    "recommendation": "consider",
    "reasons": ["You have one of the two skills."],
}
COMPANY_REPORT = {
    "summary": "An invented employer.",
    "facts": [
        {"topic": "technology", "statement": "It uses Python.", "advert_number": 1,
         "quote": "Python"},
        {"topic": "size", "statement": "It has 900 staff.", "advert_number": 1,
         "quote": "900 employees"},
    ],
    "concerns": [],
    "not_found": ["The size of the company."],
    "questions": ["How large is the team?"],
}  # fmt: skip

CV_DRAFT = {
    "summary": "Developer who builds booking APIs with Python.",
    "skills": ["SQL", "Juggling", "Python"],
    "experience": [
        {
            "job": 1,
            "points": [
                {"line": 2, "text": "Tuned SQL queries for 40 hotels"},
                {"line": 1, "text": "Built award-winning booking APIs with Kubernetes"},
            ],
        }
    ],
}
LETTER_DRAFT = {
    "paragraphs": [
        "I am applying for this position. I build booking APIs with Python.",
        "[why this company interests you]",
        "I have ten years of Kubernetes experience.",
    ]
}


def usual_answer(schema):
    fields = schema["properties"]
    if "paragraphs" in fields:
        return LETTER_DRAFT
    if "experience" in fields:
        return CV_DRAFT
    if "requirements" in fields:
        return JOB_REPORT
    return COMPANY_REPORT if "facts" in fields else {"skills": ["Python", "SQL"]}


class FakeAI:
    model = "fake"

    def __init__(self):
        self.prompts = []
        self.schemas = []
        self.replies = []  # Answers, or problem codes as AIError. Empty: the usual answer.
        self.health_report = Health("0.0.0")
        self.hold = threading.Event()  # Clear it to keep requests running.
        self.hold.set()
        self.started = threading.Event()

    def health(self):
        return self.health_report

    def ask(self, prompt, schema, cancel):
        self.prompts.append(prompt)
        self.schemas.append(schema)
        self.started.set()
        while not self.hold.wait(0.01):
            if cancel.is_set():
                raise Cancelled
        reply = self.replies.pop(0) if self.replies else usual_answer(schema)
        if isinstance(reply, AIError):
            raise reply
        return Answer(reply if isinstance(reply, str) else json.dumps(reply), 100, 10)
