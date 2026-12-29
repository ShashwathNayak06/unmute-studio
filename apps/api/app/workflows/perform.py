"""Perform orchestration behind Core Studio supplied ownership/job/storage ports.

This module intentionally does not register routes or Celery tasks. Core supplies
owner-scoped asset access, a lease-aware cancellation gate, and private staging.
"""

from __future__ import annotations

import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO, Protocol
from uuid import UUID

from app.media.audio import (
    AudioAnalysis,
    AudioError,
    EnhancementResult,
    EnhancementSettings,
    analyze_audio,
    enhance_audio,
    extract_wav,
)
from app.media.captions import CaptionError, Cue, SpeechToText, TranscriptDraft, transcribe_speech
from app.media.performance import RenderError, RenderRequest, RenderResult, render_performance
from app.media.probe import ProbeError, ProbeInfo, probe_file
from app.media.sync import SyncError, SyncResult, align_audio

_MAX_ASSETS = 8
_MAX_ASSET_BYTES = 512 * 1024 * 1024


@dataclass(frozen=True)
class PerformRequest:
    job_id: UUID
    project_id: UUID
    video_asset_ids: tuple[UUID, ...]
    audio_asset_ids: tuple[UUID, ...]
    enhance: bool
    offset_ms: int | None
    aspect_ratio: str
    start_ms: int
    end_ms: int | None
    captions: tuple[Cue, ...] = ()
    transcribe_spoken_audio: bool = False
    speech_language: str | None = None


@dataclass(frozen=True)
class StagedArtifact:
    asset_id: UUID
    media_type: str
    sha256: str
    size_bytes: int


@dataclass(frozen=True)
class PerformResult:
    inspection: tuple[ProbeInfo, ...]
    audio_analysis: tuple[AudioAnalysis, ...]
    enhancements: tuple[EnhancementResult, ...]
    synchronization: SyncResult | None
    transcript_drafts: tuple[TranscriptDraft, ...]
    preview: StagedArtifact | None
    warnings: tuple[str, ...]
    requires_manual_review: bool


class AssetPort(Protocol):
    def read_owned_asset(self, project_id: UUID, asset_id: UUID) -> tuple[str, BinaryIO]:
        """Return MIME and stream only after authenticated project ownership checks."""


class JobPort(Protocol):
    def check_active(self, job_id: UUID, lease_token: UUID) -> bool: ...

    def progress(
        self, job_id: UUID, lease_token: UUID, percent: int, message_code: str
    ) -> None: ...


class ArtifactPort(Protocol):
    def stage_private(
        self, job_id: UUID, project_id: UUID, file_path: Path, media_type: str
    ) -> StagedArtifact: ...

    def promote_if_current(
        self, job_id: UUID, lease_token: UUID, artifact: StagedArtifact
    ) -> bool: ...

    def discard(self, artifact: StagedArtifact) -> None: ...


class PerformError(ValueError):
    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


def _active(jobs: JobPort, job_id: UUID, lease_token: UUID) -> None:
    if not jobs.check_active(job_id, lease_token):
        raise PerformError("job_cancelled_or_stale")


def _copy_asset(assets: AssetPort, project_id: UUID, asset_id: UUID, dest: Path) -> str:
    try:
        mime, source = assets.read_owned_asset(project_id, asset_id)
    except PermissionError:
        raise PerformError("asset_not_found") from None
    size = 0
    try:
        with dest.open("xb") as output:
            while block := source.read(1024 * 1024):
                size += len(block)
                if size > _MAX_ASSET_BYTES:
                    raise PerformError("media_too_large")
                output.write(block)
    finally:
        source.close()
    if size == 0:
        dest.unlink(missing_ok=True)
        raise PerformError("media_empty")
    return mime


def run_performance(
    request: PerformRequest,
    *,
    lease_token: UUID,
    assets: AssetPort,
    jobs: JobPort,
    artifacts: ArtifactPort,
    enhancement: EnhancementSettings = EnhancementSettings(),
    transcriber: SpeechToText | None = None,
) -> PerformResult:
    """Inspect, analyse, optionally enhance, align and render one leased job."""
    if len(request.video_asset_ids) + len(request.audio_asset_ids) == 0:
        raise PerformError("render_source_missing")
    if len(request.video_asset_ids) + len(request.audio_asset_ids) > _MAX_ASSETS:
        raise PerformError("render_input_limit")
    if len(set(request.video_asset_ids + request.audio_asset_ids)) != len(
        request.video_asset_ids
    ) + len(request.audio_asset_ids):
        raise PerformError("asset_role_duplicate")
    _active(jobs, request.job_id, lease_token)
    staged: StagedArtifact | None = None
    try:
        with tempfile.TemporaryDirectory(prefix="unmute-perform-job-") as root:
            scratch = Path(root)
            originals: dict[UUID, Path] = {}
            all_ids = request.video_asset_ids + request.audio_asset_ids
            inspection: list[ProbeInfo] = []
            for index, asset_id in enumerate(all_ids):
                _active(jobs, request.job_id, lease_token)
                path = scratch / f"input-{index}.media"
                _copy_asset(assets, request.project_id, asset_id, path)
                info = probe_file(path)
                is_video = asset_id in request.video_asset_ids
                if is_video and not info.has_video:
                    raise PerformError("video_stream_missing")
                if not is_video and not info.has_audio:
                    raise PerformError("audio_stream_missing")
                originals[asset_id] = path
                inspection.append(info)
                jobs.progress(
                    request.job_id,
                    lease_token,
                    min(10 + 20 * (index + 1) // len(all_ids), 30),
                    "media_inspected",
                )

            audio_paths = [originals[key] for key in request.audio_asset_ids]
            embedded = not audio_paths and bool(request.video_asset_ids) and inspection[0].has_audio
            if embedded and (request.enhance or request.transcribe_spoken_audio):
                audio_paths = [originals[request.video_asset_ids[0]]]
            analysis_rows: list[AudioAnalysis] = []
            for path in audio_paths:
                _active(jobs, request.job_id, lease_token)
                analysis_rows.append(analyze_audio(path))
            analyses = tuple(analysis_rows)
            jobs.progress(request.job_id, lease_token, 40, "audio_analysed")
            transcript_drafts: tuple[TranscriptDraft, ...] = ()
            if request.transcribe_spoken_audio:
                if transcriber is None:
                    raise PerformError("stt_unavailable")
                drafts: list[TranscriptDraft] = []
                for index, asset_id in enumerate(request.audio_asset_ids):
                    _active(jobs, request.job_id, lease_token)
                    speech_path = extract_wav(originals[asset_id], scratch / f"speech-{index}.wav")
                    with speech_path.open("rb") as speech:
                        drafts.append(
                            transcribe_speech(
                                transcriber,
                                speech,
                                "audio/wav",
                                analyses[index].duration_ms,
                                request.speech_language,
                            )
                        )
                transcript_drafts = tuple(drafts)
            synchronization = None
            if not embedded and request.video_asset_ids and audio_paths and inspection[0].has_audio:
                _active(jobs, request.job_id, lease_token)
                reference_path = originals[request.video_asset_ids[0]]
                fps = next(
                    (
                        stream.frame_rate
                        for stream in inspection[0].streams
                        if stream.kind == "video"
                    ),
                    None,
                )
                try:
                    synchronization = align_audio(
                        reference_path,
                        audio_paths[0],
                        manual_offset_ms=request.offset_ms,
                        frame_rate=fps,
                    )
                except SyncError as exc:
                    if request.offset_ms is None:
                        synchronization = SyncResult(
                            None,
                            "low",
                            None,
                            None,
                            None,
                            (exc.code, "manual_review_required"),
                            None,
                            None,
                        )
                    else:
                        raise PerformError(exc.code) from None
            elif not embedded and request.video_asset_ids and audio_paths:
                synchronization = SyncResult(
                    None,
                    "low",
                    None,
                    None,
                    None,
                    ("reference_audio_missing", "manual_review_required")
                    if request.offset_ms is None
                    else ("reference_audio_missing", "manual_offset_applied"),
                    request.offset_ms,
                    request.offset_ms,
                )
            if synchronization and synchronization.applied_offset_ms is None:
                return PerformResult(
                    tuple(inspection),
                    analyses,
                    (),
                    synchronization,
                    transcript_drafts,
                    None,
                    synchronization.warnings,
                    True,
                )

            enhancements: list[EnhancementResult] = []
            render_audio_paths = audio_paths
            if request.enhance:
                enhanced: list[Path] = []
                for index, source_path in enumerate(audio_paths):
                    _active(jobs, request.job_id, lease_token)
                    target = scratch / f"enhanced-{index}.wav"
                    result = enhance_audio(source_path, target, enhancement)
                    enhancements.append(result)
                    enhanced.append(target)
                render_audio_paths = enhanced
            jobs.progress(request.job_id, lease_token, 70, "render_started")
            _active(jobs, request.job_id, lease_token)
            render_path = scratch / "preview.mp4"
            render_result: RenderResult = render_performance(
                RenderRequest(
                    video_paths=tuple(originals[key] for key in request.video_asset_ids),
                    audio_paths=tuple(render_audio_paths),
                    output_path=render_path,
                    aspect_ratio=request.aspect_ratio,
                    start_ms=request.start_ms,
                    end_ms=request.end_ms,
                    offset_ms=synchronization.applied_offset_ms
                    if synchronization
                    else (request.offset_ms or 0),
                    captions=request.captions
                    or next((draft.cues for draft in transcript_drafts if draft.cues), ()),
                ),
                checkpoint=lambda: jobs.progress(request.job_id, lease_token, 75, "encoding"),
                timeout_seconds=120,
            )
            _active(jobs, request.job_id, lease_token)
            staged = artifacts.stage_private(
                request.job_id, request.project_id, render_result.output_path, "video/mp4"
            )
            if not jobs.check_active(
                request.job_id, lease_token
            ) or not artifacts.promote_if_current(request.job_id, lease_token, staged):
                artifacts.discard(staged)
                staged = None
                raise PerformError("job_cancelled_or_stale")
            jobs.progress(request.job_id, lease_token, 100, "render_validated")
            warnings = list(render_result.warnings)
            if synchronization:
                warnings.extend(synchronization.warnings)
            for result in enhancements:
                warnings.extend(result.warnings)
            warnings.extend(warning for draft in transcript_drafts for warning in draft.warnings)
            return PerformResult(
                tuple(inspection),
                analyses,
                tuple(enhancements),
                synchronization,
                transcript_drafts,
                staged,
                tuple(dict.fromkeys(warnings)),
                False,
            )
    except (ProbeError, AudioError, SyncError, RenderError, CaptionError) as exc:
        if staged:
            artifacts.discard(staged)
        raise PerformError(exc.code) from None
    except Exception:
        if staged:
            artifacts.discard(staged)
        raise
