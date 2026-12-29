# Unmute Studio delivery plan

[Team setup](README.md) · [Product scope](docs/PROJECT_SPECIFICATION.md) · [Integration and handoff](docs/INTEGRATION.md#current-integration-branch-handoff)

The [foundation](docs/PHASE_1.md) and [Core Studio](docs/plans/CORE_STUDIO.md) already provide authentication, projects, revision history, Director orchestration, privacy, approvals and verified exports. The remaining work fits two sessions. Keep existing P0 scope and privacy gates. Optional P1 and P2 features stay outside submission requirements.

## Combined integration and unfinished feature completion

Session 1 belongs to Shashwath on integration/phase-3. Keep main and develop unchanged.

- [x] Integrate the published Core, [Express](docs/plans/EXPRESS.md), [Perform](docs/plans/PERFORM.md) and [Discover](docs/plans/DISCOVER.md) slices. Publish authenticated Discover platform wiring.
- [x] Connect Express recording, shared speech and language model clients, consented profiles, Studio revision review and ordered PNG downloads.
- [x] Connect Perform roles, private uploads, preview processing, timed captions, review and separately authorized MP4 export.
- [ ] Confirm the remaining live and combined acceptance checks in [Testing](docs/TESTING.md).

## Sachit handoff

Sachit's Discover branch now includes real multilingual job UI, registered Translate and narration workers, Core approval and staging ports, and private audio playback. Focused API tests (36), web typecheck, lint and production build pass. Open items are live provider/fluent-reader review, caption timing review, full Compose and combined acceptance checks. See [Discover progress](docs/plans/DISCOVER.md#implementation-checklist-and-progress). Publish the completed work before session 2.

## Final project completion

Session 2 starts after Sachit publishes. Integrate his work, verify combined journeys and hosted account isolation, review security and private storage configuration, complete deployment and rehearse the [demo](docs/DEMO.md). Confirm track eligibility, prepare the submission and record final evidence here. Keep approval and release decisions explicit.
