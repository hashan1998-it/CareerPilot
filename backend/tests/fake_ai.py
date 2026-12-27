"""A stand-in for Codex. It answers at once, or waits when a test asks it to."""

import json
import threading

from careerpilot.ai.provider import AIError, Answer, Cancelled, Health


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
        reply = self.replies.pop(0) if self.replies else {"skills": ["Python", "SQL"]}
        if isinstance(reply, AIError):
            raise reply
        return Answer(reply if isinstance(reply, str) else json.dumps(reply), 100, 10)
