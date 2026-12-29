"""Multilingual localisation and narration orchestration service.

Owner: Sachit (Discover & Multilingual Content).
Consumed by Discover, Studio (faceless video narration) and Perform (localised cues).
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from uuid import UUID

from app.providers.sarvam.client import Narration, Translation


class MultilingualError(Exception):
    """Domain error using stable API error codes."""

    def __init__(self, code: str, message: str) -> None:
        self.code = code
        self.message = message
        super().__init__(message)


@dataclass(frozen=True)
class Segment:
    segment_id: str
    text: str


@dataclass(frozen=True)
class ApprovedRevision:
    revision_id: UUID
    project_id: UUID
    owner_id: UUID
    language: str
    segments: tuple[Segment, ...]
    content_approved_at: datetime | None


@dataclass(frozen=True)
class LocalisedRevisionDraft:
    base_revision_id: UUID
    project_id: UUID
    source_language: str
    target_language: str
    segments: tuple[Segment, ...]
    requires_approval: bool = True


@dataclass(frozen=True)
class StagedArtifact:
    staging_handle: str
    mime: str
    size_bytes: int
    sha256: str
    duration_ms: int | None = None


class StagedArtifactRef(Protocol):
    """Opaque Core-issued staging handle accepted by Core's promotion callback."""

    staging_handle: str
    mime: str
    size_bytes: int
    sha256: str
    duration_ms: int | None


@dataclass(frozen=True)
class NarrationOutcome:
    revision_id: UUID
    language: str
    voice: str
    model: str
    artifact: StagedArtifactRef
    request_id: str | None
    warnings: tuple[str, ...]


class ArtifactWriter(Protocol):
    """Scoped temporary writer supplied by Core Studio."""

    def stage(
        self,
        *,
        project_id: UUID,
        data: bytes,
        mime: str,
        filename_hint: str,
    ) -> StagedArtifactRef: ...


def _require_approved_owner(
    revision: ApprovedRevision,
    actor_id: UUID,
    expected_revision_id: UUID | None = None,
) -> None:
    if revision.owner_id != actor_id:
        raise MultilingualError("forbidden", "Revision is not accessible.")
    if expected_revision_id is not None and revision.revision_id != expected_revision_id:
        raise MultilingualError("stale_revision", "Revision changed; refresh before proceeding.")
    if revision.content_approved_at is None:
        raise MultilingualError("unapproved_revision", "Approve the content revision first.")
    if not revision.segments:
        raise MultilingualError("invalid_request", "Revision contains no text segments.")


class MultilingualService:
    """Enforces approval, segment-ID preservation and scoped narration staging."""

    def __init__(self, translator: Translation, narrator: Narration | None = None) -> None:
        self.translator = translator
        self.narrator = narrator

    def localise_revision(
        self,
        revision: ApprovedRevision,
        *,
        actor_id: UUID,
        target_language: str,
    ) -> LocalisedRevisionDraft:
        """Translate an approved revision while retaining internal segment IDs."""
        _require_approved_owner(revision, actor_id)
        target = target_language.strip() if isinstance(target_language, str) else ""
        if not target:
            raise MultilingualError("invalid_request", "Target language is required.")

        source_texts = [seg.text for seg in revision.segments]
        translated_texts = self.translator.localise(source_texts, revision.language, target)
        if len(translated_texts) != len(revision.segments):
            raise MultilingualError(
                "invalid_provider_response",
                "Translation segment count did not match source.",
            )

        localised_segments = tuple(
            Segment(segment_id=orig.segment_id, text=text)
            for orig, text in zip(revision.segments, translated_texts)
        )
        # Translated drafts always require renewed creator approval before narration/export.
        return LocalisedRevisionDraft(
            base_revision_id=revision.revision_id,
            project_id=revision.project_id,
            source_language=revision.language,
            target_language=target,
            segments=localised_segments,
            requires_approval=True,
        )

    def localise_multi(
        self,
        revision: ApprovedRevision,
        *,
        actor_id: UUID,
        target_languages: list[str],
    ) -> list[LocalisedRevisionDraft]:
        """Translate one approved revision into multiple unique target languages."""
        if not target_languages:
            raise MultilingualError("invalid_request", "Provide at least one target language.")
        seen: set[str] = set()
        results: list[LocalisedRevisionDraft] = []
        for tag in target_languages:
            cleaned = tag.strip() if isinstance(tag, str) else ""
            if not cleaned:
                raise MultilingualError("invalid_request", "Target language cannot be empty.")
            key = cleaned.lower()
            if key in seen:
                continue
            seen.add(key)
            results.append(
                self.localise_revision(revision, actor_id=actor_id, target_language=cleaned)
            )
        return results

    def narrate_revision(
        self,
        revision: ApprovedRevision,
        *,
        actor_id: UUID,
        voice: str,
        writer: ArtifactWriter,
        expected_revision_id: UUID | None = None,
    ) -> NarrationOutcome:
        """Synthesise narration for an approved revision and stage it via Core's writer.

        TTS speaks already-translated text; it does not replace the translation step.
        """
        _require_approved_owner(revision, actor_id, expected_revision_id)
        if self.narrator is None:
            raise MultilingualError("unavailable", "Narration is unavailable.")
        if not isinstance(voice, str) or not voice.strip():
            raise MultilingualError("invalid_request", "Voice selection is required.")

        script = " ".join(seg.text.strip() for seg in revision.segments if seg.text.strip())
        if not script:
            raise MultilingualError("invalid_request", "Revision contains no speakable text.")

        synthesised = self.narrator.narrate(script, revision.language, voice.strip())
        audio_bytes = synthesised.get("audio_bytes")
        mime = synthesised.get("mime")
        if not isinstance(audio_bytes, (bytes, bytearray)) or not audio_bytes:
            raise MultilingualError("invalid_provider_response", "Narration audio was empty.")
        if not isinstance(mime, str) or not mime.strip():
            raise MultilingualError("invalid_provider_response", "Narration media type missing.")

        ext = mime.split("/")[-1].replace("mpeg", "mp3")
        filename_hint = f"narration-{revision.revision_id}.{ext}"
        staged = writer.stage(
            project_id=revision.project_id,
            data=bytes(audio_bytes),
            mime=mime,
            filename_hint=filename_hint,
        )

        duration_ms = synthesised.get("duration_ms")
        raw_warnings = synthesised.get("warnings") or ()
        warnings: list[str] = [w for w in raw_warnings if isinstance(w, str)]
        if duration_ms is None and "duration_unavailable" not in warnings:
            warnings.append("duration_unavailable")

        return NarrationOutcome(
            revision_id=revision.revision_id,
            language=str(synthesised.get("language") or revision.language),
            voice=str(synthesised.get("voice") or voice.strip()),
            model=str(synthesised.get("model") or "unknown"),
            artifact=staged,
            request_id=(
                synthesised.get("request_id")
                if isinstance(synthesised.get("request_id"), str)
                else None
            ),
            warnings=tuple(warnings),
        )


def build_cue_texts(localised: LocalisedRevisionDraft) -> list[dict[str, str]]:
    """Expose segment-aligned localised text for merging with Perform/Studio timed cues."""
    return [
        {
            "segment_id": segment.segment_id,
            "language": localised.target_language,
            "text": segment.text,
        }
        for segment in localised.segments
    ]
