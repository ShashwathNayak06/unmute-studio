# Unmute Studio delivery plan

[Team setup](README.md) · [Product scope](docs/PROJECT_SPECIFICATION.md) · [Integration and handoff](docs/INTEGRATION.md#current-integration-branch-handoff)

The [foundation](docs/PHASE_1.md) and [Core Studio](docs/plans/CORE_STUDIO.md) already provide authentication, projects, revision history, Director orchestration, privacy, approvals and verified exports. Keep existing P0 scope and privacy gates. Optional P1 and P2 features stay outside submission requirements.

## Combined integration and unfinished feature completion

Session 1 belongs to Shashwath on integration/phase-3. Keep main and develop unchanged.

- [x] Integrate the published Core, [Express](docs/plans/EXPRESS.md), [Perform](docs/plans/PERFORM.md) and [Discover](docs/plans/DISCOVER.md) slices. Publish authenticated Discover platform wiring.
- [x] Connect Express recording, shared speech and language model clients, consented profiles, Studio revision review and ordered PNG downloads.
- [x] Connect Perform roles, private uploads, preview processing, timed captions, review and separately authorized MP4 export.
- [ ] Shashwath — Finish hosted account verification and confirm the remaining live and combined acceptance checks in [Testing](docs/TESTING.md).

## Final project completion

Shashwath integrated Sachit’s e4ea5a0 on integration/phase-3. Voice inspection, narration after Studio review, cross-project script selection and bounded interview recovery are connected. See [validation](docs/TESTING.md#release-validation) and the [Core plan](docs/plans/CORE_STUDIO.md).

- [x] Run local combined tests and the live synthetic Sarvam workflow. Build API and web images and prepare [Linux deployment](docs/DEVELOPMENT.md#linux-production).
- [ ] Verify two confirmed hosted accounts, target storage and sandboxed media service. Rehearse with consented recordings and a fluent reviewer.
- [ ] Obtain owner approval before merging into develop or main and before deployment. Verify production, eligibility and [demo](docs/DEMO.md) before submission.
