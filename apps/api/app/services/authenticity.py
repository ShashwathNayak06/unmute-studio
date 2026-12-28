"""Conservative review cues, never proof that a post is true."""

import re
import unicodedata

from app.schemas.express_drafts import Flag

_MONTH = r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:tember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?|जनवरी|फ़रवरी|फरवरी|मार्च|अप्रैल|मई|जून|जुलाई|अगस्त|सितंबर|अक्टूबर|नवंबर|दिसंबर)"
_DATE = re.compile(
    rf"(?<!\w)(?:\d{{1,4}}[-/.]\d{{1,2}}[-/.]\d{{1,4}}|"
    rf"(?:{_MONTH}\s+\d{{1,2}}|\d{{1,2}}\s+{_MONTH})(?:,?\s+\d{{4}})?|{_MONTH}\s+\d{{4}})(?!\w)",
    re.I,
)
_NUMBER = re.compile(r"[-+−]?\d+(?:[.,]\d+)*(?:%|[kKmM])?")
_NAME = re.compile(r"(?<!\w)[A-Z][a-zA-Z'’\-]+\b")
_COMMON = set(
    "A An And As At But By For From He Her Here How In It My On Our She So That The Then They This Today We What When Why With Yesterday You".split()
)
_PERSON = re.compile(
    r"(?<!\w)(?:I|my|we|our|मैं|मैंने|मेरी|मेरा|हम|हमने|ನಾನು|ನನ್ನ|ನಾವು|நான்|என்|నేను|আমি|ഞാൻ|मी|મને|ਮੈਂ|میں)(?!\w)",
    re.I,
)
_NATIVE_NAME = re.compile(r"(?:नाम|ಹೆಸರು|பெயர்|పేరు|নাম)\s+([^\s,।.!?]+)")
_NUMBER_WORDS = re.compile(
    r"\b(?:one|two|three|four|five|six|seven|eight|nine|ten|hundred|thousand|million|lakh|crore)\b",
    re.I,
)


def _normal(text: str) -> str:
    return "".join(
        str(unicodedata.decimal(c)) if c.isdecimal() else c
        for c in unicodedata.normalize("NFC", text)
    ).casefold()


def scripts(text: str) -> set[str]:
    return {unicodedata.name(c, "").split(" ")[0] for c in text if c.isalpha()}


def check_authenticity(source: str, post: str) -> list[Flag]:
    flags: list[Flag] = []
    seen: set[tuple[str, str]] = set()

    def add(category: str, value: str) -> None:
        key = (category, value)
        if key not in seen and len(flags) < 40:
            flags.append(
                Flag(excerpt=value[:160], suggestion=f"Check this {category} against your words.")
            )
            seen.add(key)

    for pattern, category in (
        (_DATE, "date"),
        (_NUMBER, "number"),
        (_NUMBER_WORDS, "number"),
        (_NAME, "name"),
        (_NATIVE_NAME, "name"),
    ):
        known = {_normal(value) for value in pattern.findall(source)}
        for value in pattern.findall(post):
            if category == "name" and value in _COMMON:
                continue
            if _normal(value) not in known:
                add(category, value)
    # Compare complete sentences so dropping a qualifier ("I won nothing" → "I won")
    # cannot pass as a supported claim simply because it is a substring.
    original = {" ".join(_normal(s).split()) for s in re.split(r"[.!?।\n]+", source)}
    for sentence in re.split(r"[.!?।\n]+", post):
        sentence = sentence.strip()
        if _PERSON.search(sentence) and " ".join(_normal(sentence).split()) not in original:
            add("first-person claim", sentence)
    return flags
