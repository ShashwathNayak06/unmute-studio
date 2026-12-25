# Perform Studio

**Owner** Vishwas · **Branch** `feature/perform` · **Status** Phase 1 foundation available. Feature delivery awaits Phase 2 approval.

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
