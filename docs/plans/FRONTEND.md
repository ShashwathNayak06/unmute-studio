# Frontend lane

## Objective and ownership

Guide a first-time creator from a private input to a reviewed download. Own apps/web including manifests, public assets and src, plus tests/e2e. Coordinate public environment fields and HTTP examples with Backend. Keep provider keys and execution decisions server-side.

## Internal design and interfaces

Next.js App Router composes layouts and routes. Feature components manage mode interactions. Shared shadcn/ui controls, Tailwind CSS and Lucide Icons provide consistent navigation. Use strict TypeScript, a typed lib HTTP client for [REST v1](../API.md), session and polling hooks, and transient stores for unsaved UI state. Resolve assets via authenticated streams. Release preview object URLs on navigation.

## Implementation and progress

- [ ] G1 initialise the agreed stack after approval. Build keyboard-accessible shell, login, onboarding, dashboard at projects and mode chooser at create.
- [ ] G1 connect Supabase session handling and refresh. Clear private state on sign-out. Distinguish empty, loading, unauthorised and retryable failures.
- [ ] G2 implement Express microphone and text entry, recording permission fallback, language selection, transcript review and Director follow-ups.
- [ ] G2 compose projects/[id]/studio with editable revisions, stale edit recovery, progress polling, private preview and approval-gated text download.
- [ ] G3 implement Perform single or separate uploads, offset correction, ratio selection, captions and synchronised comparison.
- [ ] G3 build Discover voice turns, story review, Idea Bank persistence and conversion. Add ordered carousel previews and multilingual faceless playback.
- [ ] G3 add profile and settings controls for consent, preference inspection, edit and deletion, sensitive detail review and redaction. Reset approval UI after edits.
- [ ] G4 test mobile layouts, keyboard interaction, multilingual fonts, interrupted sessions and all download types against staging.

## Dependencies and independent testing

Backend supplies JWT expectations, allowed redirects, upload limits and job contracts. AI supplies questions, content flags and language options. Media supplies preview formats and alignment warnings. Replay labelled DEV FIXTURE HTTP examples in development only. Test denied microphone access, slow jobs, failed renders, reload, stale revisions and forbidden downloads before connecting real services.

## Acceptance

Each journey is usable without a mouse. A creator can resume a project, correct content, review privacy and download the selected files. No stale approval enables export. Verify that release builds contain no fixture transport or private credentials. Record browser evidence for the [demo](../DEMO.md).
