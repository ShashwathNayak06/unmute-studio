"""Deterministic text hints. Never log matches or send text to a provider."""

import re
from typing import Protocol
from uuid import UUID, uuid4

from app.schemas.privacy import Category, Decision, Finding, Preferences


class Detector(Protocol):
    def __call__(self, text: str, revision_id: UUID, prefs: Preferences) -> list[Finding]: ...


# Priority resolves overlaps. Offsets count Unicode code points, end exclusive.
RULES: dict[Category, str] = {
    "url": r"\b(?:https?://|www\.)[^\s<>]+",
    "email": r"(?<![\w.+-])[\w.+-]{1,64}@[\w.-]{1,180}\.[a-z]{2,24}\b",
    "financial": r"\b(?:\d[ -]?){15}\d\b",
    "government_id": r"\b(?:[a-z]{5}\d{4}[a-z]|[2-9]\d{3}[ -]?\d{4}[ -]?\d{4}|\d{3}-\d{2}-\d{4})\b",
    "birth_date": r"\b(?:dob|born on|date of birth)[: ]+(\d{1,4}[-/.]\d{1,2}[-/.]\d{1,4})",
    "phone": r"(?<!\w)\+?(?:\d[ ().-]{0,3}){8,14}\d(?!\w)",
    "handle": r"(?<!\w)@[\w.-]{1,40}\b",
    "address": r"\b\d{1,6}[A-Z]?[ \t]+(?:[\w.-]+[ \t]+){1,6}(?:street|st|road|rd|avenue|lane|drive|nagar|marg|boulevard)\b",
    "name": r"(?:\bmy name is|\bcall me|मेरा नाम|ನನ್ನ ಹೆಸರು|என் பெயர்)[ \t]+([^\s,.;!?।]{1,50}(?:[ \t]+(?-i:[A-Z])[a-z'-]{1,40})?)",
}


def detect(text: str, revision_id: UUID, prefs: Preferences) -> list[Finding]:
    if not prefs.enabled:
        return []
    taken = bytearray(len(text))
    findings = []
    for category, pattern in RULES.items():
        if category not in prefs.categories:
            continue
        for match in re.finditer(pattern, text, re.I):
            start, end = match.span(1 if match.lastindex else 0)
            if any(taken[start:end]):
                continue
            if len(findings) >= 500:
                raise ValueError("review_limit")
            taken[start:end] = b"\1" * (end - start)
            suggestion = (
                "[alias]"
                if category == "name" and prefs.identity == "pseudonymous"
                else "[" + category.replace("_", " ") + "]"
            )
            findings.append(
                Finding(
                    id=uuid4(),
                    revision_id=revision_id,
                    category=category,
                    start=start,
                    end=end,
                    suggestion=suggestion,
                    confidence="high" if category in ("email", "url") else "possible",
                )
            )
    return sorted(findings, key=lambda f: f.start)


def sanitize(text: str, findings: list[Finding], choices: list[Decision], acknowledge: bool) -> str:
    by_id = {item.id: item for item in choices}
    if len(by_id) != len(choices) or set(by_id) != {f.id for f in findings}:
        raise ValueError("invalid_decisions")
    parts = []
    cursor = 0
    for f in findings:
        decision = by_id[f.id]
        value = text[f.start : f.end]
        if decision.choice == "unresolved" and not acknowledge:
            raise ValueError("acknowledgement_required")
        if decision.choice == "custom":
            if (
                not decision.replacement
                or not decision.replacement.strip()
                or decision.replacement == value
            ):
                raise ValueError("invalid_replacement")
            value = decision.replacement
        elif decision.replacement is not None:
            raise ValueError("invalid_replacement")
        elif decision.choice == "accept":
            value = f.suggestion
        parts.extend([text[cursor : f.start], value])
        cursor = f.end
    return "".join([*parts, text[cursor:]])
