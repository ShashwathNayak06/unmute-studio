# Media engine lane

## Objective and ownership

Produce validated derivatives while preserving source bytes and the performer’s voice. Own apps/api/app/media and media subdirectories under apps/api/tests/{unit,integration}. Coordinate binary dependencies and worker images with Backend. AI supplies language assets. Frontend owns playback and editing controls.

## Internal design and interfaces

Accept [MediaRequest](../INTEGRATION.md) and scoped streams. Inspect → analyse → propose alignment → apply approved edits → render → validate → return MediaResult with staged artifacts. Keep process execution behind a fixed argument builder. Work in job-specific scratch space with cleanup on success, timeout or failure. Backend persists outputs.

## Implementation and progress

- [ ] G1 inspect streams, duration, rotation, time bases and dimensions via FFprobe. Reject invalid, unsupported and over-limit inputs before decoding.
- [ ] G1 measure peaks, clipping, silence and noise using NumPy, SciPy and Librosa. Establish reference metrics on authorised fixtures.
- [ ] G2 design conservative Pedalboard EQ, compression and normalisation. Compare to bypass, avoid clipping and skip unreliable noise or echo reduction.
- [ ] G2 correlate shared audio to estimate separate-track offsets. Check drift at both ends. Return low-confidence warnings for manual offset review when reference sound is absent.
- [ ] G3 implement Perform trims, aspect ratio fitting and FFmpeg muxing. Retain original singing, align reviewed cues and preview a before-and-after pair.
- [ ] G3 validate multilingual cue order, wrap lines safely and render subtitles with verified fonts. Assemble faceless visuals to narration duration.
- [ ] G3 render ordered carousel PNGs via isolated Playwright templates. Escape text, disable remote loads and detect overflow.
- [ ] G4 strip unnecessary metadata, validate output streams, decode files and use OpenCV frame checks. Measure peak disk, memory and wall time for deployment.

## Independent testing and dependencies

Use labelled synthetic impulses, an authorised singing clip, silence, corrupt video, multilingual captions and local narration fixtures. Provide an in-memory implementation of Backend’s reader and writer ports in tests. Compare known offsets and original checksums. Coordinate target aspect ratios with Web and cue availability with AI. Request worker limits from Backend after benchmarks.

## Acceptance

Meet the [sync and quality checks](../TESTING.md), retain source hashes and return actionable warnings on uncertain sync. Produce playable performance and faceless MP4s and ordered legible PNGs. Interrupted work leaves no exposed partial output. P1 separation, smart cropping and advanced suppression remain optional.
