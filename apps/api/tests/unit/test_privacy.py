from uuid import uuid4

import pytest
from app.schemas.privacy import Decision, Preferences
from app.services.privacy import detect, sanitize


@pytest.mark.parametrize(
    "text,kind",
    [
        ("🪶 मेरा नाम अनीता है", "name"),
        ("ನನ್ನ ಹೆಸರು ಅನಿತಾ", "name"),
        ("My name is Alex Smith", "name"),
        ("ಎಲ್ಲಾ dev@example.invalid", "email"),
        ("https://example.invalid/users/123", "url"),
        ("@tester", "handle"),
        ("42 Example Road", "address"),
        ("123-45-6789", "government_id"),
        ("ABCDE1234F", "government_id"),
        ("DOB: 02/04/1990", "birth_date"),
        ("+1 202 555 0199", "phone"),
        ("1234 5678 9012 3456", "financial"),
    ],
)
def test_detection(text, kind):
    r = uuid4()
    (f,) = detect(text, r, Preferences())
    assert f.category == kind and f.revision_id == r
    assert text[f.start : f.end] not in f.model_dump_json()
    assert not detect(text, r, Preferences(enabled=False))
    assert sanitize(text, [f], [Decision(id=f.id, choice="reject")], False) == text


def test_decisions():
    r = uuid4()
    text = "🪶 hello @tester"
    (f,) = detect(text, r, Preferences())
    choice = Decision(id=f.id, choice="unresolved")
    with pytest.raises(ValueError, match="acknowledgement"):
        sanitize(text, [f], [choice], False)
    assert sanitize(text, [f], [choice], True) == text
    with pytest.raises(ValueError):
        sanitize(text, [f], [], True)
    assert sanitize(text, [f], [Decision(id=f.id, choice="accept")], False) == "🪶 hello [handle]"
