# Unmute Studio delivery plan

[Team setup](README.md) · [Product scope](docs/PROJECT_SPECIFICATION.md) · [Integration and handoff](docs/INTEGRATION.md#current-integration-branch-handoff)

The [foundation](docs/PHASE_1.md) and [Core Studio](docs/plans/CORE_STUDIO.md) already provide authentication, projects, revision history, Director orchestration, privacy, approvals and verified exports. Keep existing P0 scope and privacy gates. Optional P1 and P2 features stay outside submission requirements.

## Combined integration and unfinished feature completion

Shashwath coordinated the combined work on integration/phase-3.

- [x] Integrate the published Core, [Express](docs/plans/EXPRESS.md), [Perform](docs/plans/PERFORM.md) and [Discover](docs/plans/DISCOVER.md) slices. Publish authenticated Discover platform wiring.
- [x] Connect Express recording, shared speech and language model clients, consented profiles, Studio revision review and ordered PNG downloads.
- [x] Connect Perform roles, private uploads, preview processing, timed captions, review and separately authorized MP4 export.
- [x] Shashwath verified two hosted accounts and live synthetic journeys. See [Testing](docs/TESTING.md#hosted-browser-verification).

## Final project completion

- [x] Shashwath — Verify live Personality DNA and merge the accepted local build.

Shashwath integrated Sachit’s e4ea5a0 on integration/phase-3. Voice inspection, narration after Studio review, cross-project script selection and bounded interview recovery are connected. See [validation](docs/TESTING.md#release-validation) and the [Core plan](docs/plans/CORE_STUDIO.md).

- [x] Run local combined tests and the live synthetic Sarvam workflow. Build API and web images and prepare [Linux deployment](docs/DEVELOPMENT.md#linux-production).
- [ ] Deployment deferred. Rehearse with consented recordings and a fluent reviewer.
- [x] Owner authorized integration into develop followed by main after technical acceptance. No deployment is included.
