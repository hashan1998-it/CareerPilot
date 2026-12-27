"""Questions that need no AI: common ones, and some about the skills in the match."""

from typing import Any, Literal

from pydantic import BaseModel

QuestionKind = Literal["experience", "technical", "behavioural", "company", "practical"]


class Question(BaseModel):
    question: str
    kind: QuestionKind
    tip: str


STAR = "Tell one real story: the situation, your task, what you did yourself, and how it ended."
COMMON = [
    Question(
        question="Tell me about yourself.",
        kind="experience",
        tip="Two minutes: what you do now, what led you here, and why this job is the next step.",
    ),
    Question(
        question="Why do you want to work for us?",
        kind="company",
        tip="Name something real about the employer or the job, and how it fits what you want.",
    ),
    Question(
        question="Tell me about a difficult problem that you solved.", kind="behavioural", tip=STAR
    ),
    Question(
        question="Tell me about a disagreement at work and how you handled it.",
        kind="behavioural",
        tip=STAR,
    ),
    Question(
        question="Tell me about a mistake you made and what you learned.",
        kind="behavioural",
        tip=STAR,
    ),
    Question(
        question="When could you start, and what salary do you expect?",
        kind="practical",
        tip="Know your notice period and decide on a range before the interview.",
    ),
]


def basic_questions(explanation: dict[str, Any] | None) -> list[Question]:
    found = explanation or {}
    has = [skill["name"] for skill in found.get("matched_skills", [])][:2]
    lacks = [skill["name"] for skill in found.get("missing_skills", [])][:1]
    about = [
        Question(question=f"How have you used {name} in your work?", kind="technical", tip=STAR)
        for name in has
    ] + [
        Question(
            question=f"The advert asks for {name}. What is your experience with it?",
            kind="technical",
            tip="Your profile does not mention it. Say so if you have not used it, then name the "
            "closest thing you know and how you learn.",
        )
        for name in lacks
    ]
    return [COMMON[0], *about, *COMMON[1:]]
