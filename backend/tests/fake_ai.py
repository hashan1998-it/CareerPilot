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
    "terms": [
        {"term": "SQL", "profile_quote": "SQL"},
        {"term": "Python", "profile_quote": None},
        {"term": "must juggle", "profile_quote": "Python"},  # In no advert.
    ],
    "title": "",
    "focus": ["SQL"],
    "first_section": "experience",
    "projects": [],
    "leave_out_projects": [],
    "leave_out_skills": [],
    "questions": [
        {
            "section": "experience",
            "number": 1,
            "line": 1,
            "question": "How many bookings did the APIs handle?",
        }
    ],
    "summary": "Developer who builds booking APIs with Python.",
    "skills": ["SQL", "Juggling", "Python"],
    "experience": [
        {
            "job": 1,
            "points": [
                {"line": 2, "text": "Tuned SQL queries for 40 hotels"},
                {"line": 1, "text": "Built award-winning booking APIs with Kubernetes"},
            ],
            "leave_out": [],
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

PREP = {
    "questions": [
        {
            "question": f"Invented question {number} about Python?",
            "kind": kind,
            "why": "The advert asks for it.",
            "advert_quote": "Python",
            "profile_quote": "Python",
            "tip": "Talk about your own work.",
        }
        for number, kind in enumerate(
            ["experience", "technical", "technical", "technical", "behavioural", "practical"], 1
        )
    ]
    + [
        {
            "question": "How do you juggle?",
            "kind": "technical",
            "why": "Invented.",
            "advert_quote": "must juggle",  # Not in any advert.
            "profile_quote": None,
            "tip": "Invented.",
        }
    ],
    "stories": [
        {
            "theme": "Your work with Python",
            "profile_quote": "Python",
            "situation": "What was going on?",
            "task": "What did you have to do?",
            "action": "What did you do yourself?",
            "result": "How did it end?",
        },
        {
            "theme": "The juggling prize",
            "profile_quote": "won a juggling prize",
            "situation": "?",
            "task": "?",
            "action": "?",
            "result": "?",
        },
    ],
    "review": ["SQL"],
    "to_ask": ["How large is the team?"],
}


def feedback(number, quote=None):
    return {
        "number": number,
        "rating": "good_start",
        "good": ["You answer the question."],
        "improve": ["Say how it ended."],
        "missing": ["result"],
        "quote": quote,
        "follow_up": "What would you do differently?",
    }


FEEDBACK = {
    "summary": "An invented summary of the interview.",
    "priorities": ["End each story with its result."],
    "answers": [feedback(number, "never said this") for number in range(1, 6)],
}


def usual_answer(schema):
    fields = schema["properties"]
    if "stories" in fields:
        return PREP
    if "priorities" in fields:
        return FEEDBACK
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
        self.models = []
        self.replies = []  # Answers, or problem codes as AIError. Empty: the usual answer.
        self.health_report = Health("0.0.0")
        self.hold = threading.Event()  # Clear it to keep requests running.
        self.hold.set()
        self.started = threading.Event()

    def health(self):
        return self.health_report

    def ask(self, prompt, schema, cancel, model=None, effort="low"):
        self.prompts.append(prompt)
        self.models.append((model, effort))
        self.schemas.append(schema)
        self.started.set()
        while not self.hold.wait(0.01):
            if cancel.is_set():
                raise Cancelled
        reply = self.replies.pop(0) if self.replies else usual_answer(schema)
        if isinstance(reply, AIError):
            raise reply
        return Answer(reply if isinstance(reply, str) else json.dumps(reply), 100, 10)
