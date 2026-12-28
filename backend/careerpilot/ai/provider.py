"""What the rest of the app knows about the AI. Codex is the only real implementation."""

import threading
from dataclasses import dataclass
from typing import Any, Literal, Protocol

from pydantic import BaseModel

ProblemCode = Literal[
    "not_installed",
    "untested_version",
    "not_logged_in",
    "wrong_login",
    "quota",
    "timeout",
    "malformed",
    "unsafe",
    "too_large",
    "unavailable",
    "interrupted",
    "internal",
]
MESSAGES: dict[ProblemCode, str] = {
    "not_installed": "Codex was not found on this PC. Install the Codex CLI, then try again.",
    "untested_version": "This version of Codex has not been checked for safe use with "
    "CareerPilot yet, so it is not used.",
    "not_logged_in": "Codex is not signed in. Run “codex login” in a terminal and sign in "
    "with ChatGPT.",
    "wrong_login": "Codex is not signed in with ChatGPT. CareerPilot does not use API keys, "
    "because they are billed separately.",
    "quota": "Your Codex usage limit has been reached. Try again after it resets.",
    "timeout": "Codex took too long, so it was stopped.",
    "malformed": "Codex gave an answer that could not be used. You can try again.",
    "unsafe": "Codex tried to use a tool, which CareerPilot does not allow. It was stopped and "
    "its answer was discarded.",
    "too_large": "There is too much text to send to Codex.",
    "unavailable": "Codex could not complete the request. Check your internet connection, "
    "then try again.",
    "interrupted": "CareerPilot was closed while this was running.",
    "internal": "Something went wrong. See the log file.",
}
# Trying the next task straight away would fail in the same way.
AFFECTS_ALL: frozenset[ProblemCode] = frozenset(
    {"not_installed", "untested_version", "not_logged_in", "wrong_login", "quota"}
)


class AIError(Exception):
    def __init__(self, code: ProblemCode) -> None:
        super().__init__(MESSAGES[code])
        self.code = code


class Cancelled(Exception):
    """The user stopped the task, or the app is closing."""


@dataclass(frozen=True)
class Health:
    version: str | None = None
    problem: ProblemCode | None = None


@dataclass(frozen=True)
class Answer:
    text: str
    input_tokens: int | None = None
    output_tokens: int | None = None


class Provider(Protocol):
    model: str  # Part of the cache key.

    def health(self) -> Health: ...

    def ask(
        self,
        prompt: str,
        schema: dict[str, Any],
        cancel: threading.Event,
        model: str | None = None,
        effort: str = "low",
    ) -> Answer:
        """Without a model it is the usual one. Raises AIError or Cancelled."""
        ...


def strict_schema(output: type[BaseModel]) -> dict[str, Any]:
    """The JSON schema in the form that structured output accepts.

    Every field must be required and unknown fields forbidden. Length limits are left out here,
    because they are not accepted everywhere; Pydantic still checks them in the answer.
    """
    unsupported = {"title", "default", "minLength", "maxLength", "minItems", "maxItems"}

    def clean(node: Any, names: bool = False) -> Any:
        if isinstance(node, list):
            return [clean(item) for item in node]
        if not isinstance(node, dict):
            return node
        # Below "properties" and "$defs" the keys are names, not schema keywords.
        kept = {
            key: clean(value, names=not names and key in ("properties", "$defs"))
            for key, value in node.items()
            if names or key not in unsupported
        }
        if not names and "properties" in kept:
            kept["required"] = list(kept["properties"])
            kept["additionalProperties"] = False
        return kept

    return dict(clean(output.model_json_schema()))
