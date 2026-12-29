# Sarvam integration plan

Phase 1 supplies app/providers/sarvam/client.py with HTTPX transport, four operation protocols and ProviderError. The [official REST guide](https://docs.sarvam.ai/api/api-guides-tutorials/text-to-speech/rest-api) confirms the HTTPS API host and api-subscription-key header. Verify each operation before implementing it. Routine onboarding requires no live calls or model choices. Each teammate uses their own credited account and key. Follow [personal Sarvam access](../README.md#personal-sarvam-access) and restart API and worker after changes.

Use one SarvamClient per process and close it on shutdown. Pass adapter-owned relative paths and json, data or files arguments only. The client returns JSON objects, logs status and attempt only, and retries one connection failure before sending. A read timeout is ambiguous and is never automatically replayed. Handle provider_throttled separately within a future workflow budget. Tests inject httpx.MockTransport. The following adapter details remain planned.

Consult the [official Sarvam documentation](https://docs.sarvam.ai/) during integration. These are proposed internal interfaces. Confirm authentication, endpoints, model identifiers, language pairs, voices, formats, payload limits, quotas, pricing and provider data handling before live use. Record verification date and tested combinations. No provider capability or model version is assumed beyond the intended roles below.

| Adapter | Proposed input | Normalised output |
| --- | --- | --- |
| Saaras STT · transcribe | scoped speech stream, media type, optional language hint | transcript text, language if known, optional timed segments when verified |
| Sarvam LLM · compose | task enum, source text, limited turns, approved preferences, output schema | validated question, draft, story suggestions or plan |
| Sarvam Translate · localise | approved text, source and target tags | translated text with internal segment IDs retained by adapter |
| Bulbul TTS · narrate | reviewed target text, verified language and voice choice | staged audio reference and media type, duration measured locally |

## Adapter ownership

Shreya owns stt.py and llm.py, including the typed Director planner. Sachit owns translate.py and tts.py. Shashwath coordinates the proposed shared client.py transport with both owners. Use one transport for authentication, timeouts, usage accounting and safe errors. Discover reuses transcribe and compose. Perform reuses transcribe for speech. Studio consumes localise and narrate through Sachit’s service. Route every call through the named adapter.

## Pipeline

Transcribe native speech, show the transcript and clarify ambiguous details. Compose from corrected text with the LLM. Obtain content approval before translation. Preserve names and numbers during localisation and offer target-text review. Treat manual changes as a new revision. Narrate the chosen version, pass the scoped audio reference to Shashwath’s faceless renderer, preview and request separate export approval. Perform preserves original singing. Never substitute synthetic singing.

## Configuration and reliability

Read SARVAM_API_KEY and operation-specific model settings from server environment only. Map internal language tags explicitly to verified provider values. Hide transport and SDK types inside providers/sarvam. Validate responses even when structured output is requested. Missing timing data requires separate alignment or reviewed manual cues.

Apply a shared concurrency budget and per-user admission checks. Respect documented throttling signals and retry delays. Bound timeouts and attempts, stop on invalid credentials, unsupported language or unsafe output. Surface configuration problems to operators and safe messages to creators. Track operation, request ID, latency, attempts, status and reported usage units when available. Mark unavailable usage unknown. Never log content or keys.

## Verification

Routine tests inject offline adapters. For opt-in staging smoke tests, use a short consented phrase with a known name and number. Compare transcription, grounded draft, translation and audible narration with a fluent reviewer. Verify the staged audio decodes, record redacted timings and usage and clean up test objects. Reject unsupported combinations explicitly. Require live evidence for G4.

## Combined checkout

Use the shared Transport through services.express_runtime.provider. SaarasSTT returns transcript and optional timestamp segments. SarvamLLM validates structured output for Studio and Express. Never recover malformed post JSON by guessing content. SarvamTranslator and SarvamNarrator remain Sachit’s adapters. Live adapter success alone does not establish a working multilingual job. See [test evidence](TESTING.md#combined-checkout).
