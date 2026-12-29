# Perform Studio

**Original owner** Vishwas · Integrated by Shashwath on integration/phase-3. The earlier isolated-workspace notes below describe the original feature branch.

## Objective

Convert raw or separately recorded performances into enhanced, downloadable videos while preserving the original voice and files.

## Frontend responsibilities

Build audio and video upload controls for combined and separate tracks, enhancement settings, original versus enhanced listening and video playback. Offer manual offset, editable captions, aspect ratio selection and approved export controls.

## Backend responsibilities

Own FFprobe inspection, audio analysis, enhancement, alignment, trims, speech caption generation and FFmpeg rendering. Coordinate shared cue utilities with Studio and Discover.

## Directory and file ownership

Own `apps/web/src/app/perform/page.tsx` and its route subtree. Compose your feature there after Phase 2 approval. See [shared-file coordination](../INTEGRATION.md#shared-file-coordination).

Within apps/web/src/features own perform. Within apps/api/app own workflows/perform.py and media/{probe,audio,sync,captions,performance}.py. Own matching feature routers, schemas, task handlers, component tests, API unit and integration tests and tests/e2e journeys. Coordinate shared edits using the [ownership matrix](../INTEGRATION.md).

## API and service contracts

POST performance accepts project asset IDs, enhancement choice and optional offset_ms. Return a Job with proposed revision and private preview. Expose inspect, analyse_performance and performance MediaRequest handlers returning MediaResult with warnings, confidence and staged artifacts. See [REST v1](../API.md) for project prefixes, authentication and errors.

## Shared dependencies and integration

Provide probe results early to Core for all uploads. Use Shreya’s shared STT for speech and Sachit’s localisation for translated cues. Use Core storage, job leases, preview streaming and exact-output approval. Integrate each usable interface immediately using labelled DEV FIXTURE examples until the corresponding service is available.

## Implementation checklist and progress

- [ ] Probe streams, rotation, duration, dimensions and time bases before decoding. Reject corrupt and over-limit media.
- [ ] Measure silence, noise, peaks and clipping with Librosa, NumPy and SciPy. Compare Pedalboard EQ, compression and loudness normalisation to bypass. Apply noise, echo and hum reduction only when reliable.
- [ ] Correlate reference audio, check drift at both ends and require manual review for weak matches or missing reference sound. Positive offset delays audio.
- [ ] Suggest safe automatic trims. Align speech cues, allow corrections and validate wrapping, duration and multilingual fonts. Preserve singing.
- [ ] Fit selected ratio, mux using fixed FFmpeg arguments, remove unnecessary metadata, decode fully and inspect frames with OpenCV. Benchmark scratch disk, time and memory. Clean job scratch on all exits.
- [ ] Record PR, checks, blockers and live evidence in the [roadmap](../../devplan.md). See [foundation evidence](../PHASE_1.md). Feature acceptance remains open.

## Testing strategy

Use synthetic sync pulses, silence, corrupt inputs and an authorised singing clip with in-memory storage. Test cancellation, manual alignment, invalid cues and unsupported formats. Compare original hashes, listen for artifacts and check both sync markers. Run [shared checks](../TESTING.md) including foreign-owner denial, cancellation, keyboard and mobile journeys.

## Acceptance criteria

An approved captioned MP4 plays through, matches the chosen ratio and adds no clipping. Controlled sync stays within one output frame at both markers. Low confidence prompts review. Originals remain unchanged after retry.

## Priorities

- P0 — Enhancement, sync, captions, trimming and MP4 export.
- P1 — Smart cropping, advanced suppression and source separation.
- P2 — Advanced mastering.

## Current implementation evidence

- Implemented `media/probe.py` with bounded FFprobe execution, stream/container metadata, rotation, malformed metadata rejection, and size, duration, stream and pixel limits.
- Implemented `media/audio.py` using fixed FFmpeg arguments for PCM analysis, silence/clipping/level estimates, conservative denoising, hum filtering, EQ, compression, loudness normalisation, and independent WAV extraction. It compares processed clipping against the source and removes failed partial outputs.
- Implemented `media/sync.py` with normalized cross-correlation at the start and end, ambiguity/confidence checks, drift warnings and the positive-delay convention. Weak automatic matches require review; manual offsets remain available.
- Implemented caption cue validation, escaped WebVTT/SRT output, and an injected consumer for the shared `SpeechToText` protocol. Untimed transcripts remain drafts and are not assigned invented timing. The repository contains only the protocol, not Shreya's concrete `stt.py` adapter.
- Implemented fixed-argument MP4 rendering for the supported ratios, trim, multiple video clips, audio-only black-background output, external track alignment, metadata removal, full decode and FFprobe output validation.
- Implemented `workflows/perform.py` around explicit ownership, cancellation/lease, progress and private artifact ports. It rejects foreign asset access, checks the job before expensive steps and atomically gates output promotion. The shared app has no Perform endpoint or result/approval contract to bind these ports to yet.
- The route supports authenticated source upload, local original playback and role/settings controls. Upload APIs do not persist role assignments; processing, timed caption editing, A/B playback, export approval and MP4 download remain visibly unavailable in the UI until Core registers and exposes the job/result endpoints.
- Added unit coverage for malformed probes, captions/STT timing, audio analysis/settings/original preservation, known-offset/weak synchronization, render argument safety and workflow ownership/cancellation races. The Playwright local media-selection journey passed. Backend tests and Ruff remain unverified: the only detected Python 3.12 launcher target is access denied, and Python 3.14, FFmpeg, FFprobe and backend services are unavailable here. FastAPI ownership tests and a full browser processing/export journey require the shared route/result contract first.
- No Python or web dependencies were added. Runtime media processing requires installed `ffmpeg` and `ffprobe` binaries. Core Studio review/registration is still needed for `app/main.py`, `app/tasks/worker.py`, shared Job progress/result persistence, staged preview asset references, explicit export approval/download, and the Perform wire contract. Shreya must provide the concrete STT adapter contract before live transcription can be verified.

### Combined checkout

Shashwath connected private asset inspection, track settings, enhancement, sync scoring and manual offset, preview playback, shared STT on the processed clock, manual cues, review, Studio approval, verified render and secure download. See [API](../API.md#integrated-creator-endpoints) and [verification](../TESTING.md#combined-checkout). Only upload synthetic clips to the development emulator.
