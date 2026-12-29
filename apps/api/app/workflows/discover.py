"""Discover Mode AI interview workflow.

Owner: Sachit (Discover & Multilingual Content).
Reuses Shreya's shared SpeechToText and LanguageModel protocols and optional Bulbul Narration
for spoken interview replies. Suggestions are never auto-saved to the Idea Bank.
"""

from dataclasses import dataclass
from typing import BinaryIO, Literal

from app.providers.sarvam.client import LanguageModel, Narration, ProviderError, SpeechToText


class DiscoverWorkflowError(Exception):
    """Domain error using stable API error codes."""

    def __init__(self, code: str, message: str) -> None:
        self.code = code
        self.message = message
        super().__init__(message)


@dataclass(frozen=True)
class InterviewMessage:
    role: Literal["user", "assistant"]
    text: str
    language: str


@dataclass(frozen=True)
class DiscoverTurnInput:
    language: str
    text: str | None = None
    speech: BinaryIO | None = None
    speech_mime: str | None = None
    history: tuple[InterviewMessage, ...] = ()
    approved_profile: dict | None = None
    speak_reply: bool = False
    voice: str | None = None


@dataclass(frozen=True)
class StorySuggestion:
    title: str
    story: str
    source_quotes: tuple[str, ...]
    grounded: bool


@dataclass(frozen=True)
class DiscoverTurnResult:
    transcript: str | None
    user_text: str
    assistant_question: str
    idea_suggestions: tuple[StorySuggestion, ...]
    flags: tuple[dict[str, str], ...]
    narration: dict | None
    warnings: tuple[str, ...]


def _normalise_question(text: str) -> str:
    return " ".join(text.lower().strip().rstrip("?!.").split())


def _parse_suggestions(
    raw_suggestions: object,
    user_corpus: str,
) -> tuple[tuple[StorySuggestion, ...], list[dict[str, str]]]:
    if not isinstance(raw_suggestions, list):
        return (), []
    corpus_lower = user_corpus.lower()
    suggestions: list[StorySuggestion] = []
    flags: list[dict[str, str]] = []
    for item in raw_suggestions:
        if not isinstance(item, dict):
            continue
        title = item.get("title")
        story = item.get("story")
        if not isinstance(title, str) or not title.strip():
            continue
        if not isinstance(story, str) or not story.strip():
            continue
        raw_quotes = item.get("source_quotes")
        quotes: list[str] = []
        if isinstance(raw_quotes, list):
            quotes = [q.strip() for q in raw_quotes if isinstance(q, str) and q.strip()]
        grounded = bool(quotes) and all(q.lower() in corpus_lower for q in quotes)
        if not grounded:
            flags.append(
                {
                    "kind": "unsupported_claim",
                    "field": "idea_suggestions",
                    "excerpt": title.strip()[:120],
                    "suggestion": "Verify this suggestion against what you actually shared.",
                }
            )
        suggestions.append(
            StorySuggestion(
                title=title.strip(),
                story=story.strip(),
                source_quotes=tuple(quotes),
                grounded=grounded,
            )
        )
    return tuple(suggestions), flags


class DiscoverWorkflow:
    """Runs one conversational interview turn returning one follow-up and grounded ideas."""

    def __init__(
        self,
        stt: SpeechToText,
        llm: LanguageModel,
        narrator: Narration | None = None,
    ) -> None:
        self.stt = stt
        self.llm = llm
        self.narrator = narrator

    def run_turn(self, turn: DiscoverTurnInput) -> DiscoverTurnResult:
        language = turn.language.strip() if isinstance(turn.language, str) else ""
        if not language:
            raise DiscoverWorkflowError("invalid_request", "Language is required.")

        has_text = isinstance(turn.text, str) and bool(turn.text.strip())
        has_speech = turn.speech is not None
        if not has_text and not has_speech:
            raise DiscoverWorkflowError("invalid_request", "Provide text or speech input.")

        transcript: str | None = None
        warnings: list[str] = []
        if has_speech:
            if not turn.speech_mime or not turn.speech_mime.strip():
                raise DiscoverWorkflowError("unsupported_media", "Speech media type is required.")
            stt_result = self.stt.transcribe(turn.speech, turn.speech_mime.strip(), language)
            raw_transcript = stt_result.get("transcript") if isinstance(stt_result, dict) else None
            if not isinstance(raw_transcript, str) or not raw_transcript.strip():
                raise DiscoverWorkflowError("empty_speech", "No speech was detected.")
            transcript = raw_transcript.strip()
            detected_lang = stt_result.get("language") if isinstance(stt_result, dict) else None
            if isinstance(detected_lang, str) and detected_lang.strip():
                if detected_lang.strip().split("-")[0].lower() != language.split("-")[0].lower():
                    warnings.append("language_mismatch")

        user_text = turn.text.strip() if has_text else (transcript or "")
        prior_questions = [
            msg.text for msg in turn.history if msg.role == "assistant" and msg.text.strip()
        ]
        prior_norm = {_normalise_question(q) for q in prior_questions}

        context: dict[str, object] = {
            "language": language,
            "user_text": user_text,
            "history": [
                {"role": m.role, "text": m.text, "language": m.language} for m in turn.history
            ],
            "avoid_questions": prior_questions,
            "single_question_only": True,
        }
        if turn.approved_profile is not None:
            context["approved_profile"] = turn.approved_profile

        # Share the two-call budget with duplicate-question recovery. Never replay STT.
        retried = False
        try:
            reply = self.llm.compose("discover", context)
        except ProviderError as exc:
            if exc.code != "invalid_provider_response":
                raise
            retried = True
            reply = self.llm.compose("discover", context)
        question = self._extract_question(reply)
        if not retried and _normalise_question(question) in prior_norm:
            context["avoid_questions"] = [*prior_questions, question]
            reply = self.llm.compose("discover", context)
            question = self._extract_question(reply)
        if _normalise_question(question) in prior_norm:
            warnings.append("repeated_question")

        user_corpus = " ".join([*(m.text for m in turn.history if m.role == "user"), user_text])
        suggestions, flags = _parse_suggestions(reply.get("idea_suggestions"), user_corpus)

        narration: dict | None = None
        if turn.speak_reply:
            if self.narrator is None or not turn.voice or not turn.voice.strip():
                warnings.append("narration_unavailable")
            else:
                try:
                    narration = self.narrator.narrate(question, language, turn.voice.strip())
                except ProviderError:
                    warnings.append("narration_unavailable")

        return DiscoverTurnResult(
            transcript=transcript,
            user_text=user_text,
            assistant_question=question,
            idea_suggestions=suggestions,
            flags=tuple(flags),
            narration=narration,
            warnings=tuple(warnings),
        )

    @staticmethod
    def _extract_question(reply: object) -> str:
        if not isinstance(reply, dict):
            raise DiscoverWorkflowError(
                "invalid_provider_response", "Interview model returned invalid output."
            )
        raw = reply.get("assistant_text")
        if not isinstance(raw, str) or not raw.strip():
            raise DiscoverWorkflowError(
                "invalid_provider_response", "Interview follow-up question was empty."
            )
        return raw.strip()
