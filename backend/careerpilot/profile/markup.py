"""Text the user writes by hand: lines with bullet marks, and **bold** words."""

import re

_BULLET = re.compile(r"^\s*(?:[•●▪◦‣·*–—-])\s+")  # noqa: RUF001
BOLD = re.compile(r"\*\*(\S(?:[^*\n]*\S)?)\*\*")


def plain(text: str) -> str:
    """Without the marks for bold words."""
    return BOLD.sub(r"\1", text)


def is_bullet(text: str) -> bool:
    return bool(_BULLET.match(text))


def lines(text: str) -> list[str]:
    """The lines of a description, without bullet marks and empty lines."""
    found = (_BULLET.sub("", line).strip() for line in text.splitlines())
    return [line for line in found if line]


def with_bold(text: str, words: list[str]) -> str:
    """Marks the first appearance of each of the words, if it is there."""
    for word in sorted({word.strip(" .,;:") for word in words}, key=len, reverse=True):
        if not word or "*" in word:
            continue
        pattern = rf"(?<![\w*]){re.escape(word)}(?![\w*])"
        text = re.sub(pattern, lambda match: f"**{match[0]}**", text, count=1)
    return text.replace("** **", " ")
