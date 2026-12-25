# Product specification

> We are not helping creators create more. We are helping more people become creators.

Unmute Studio aims to make a first publishable draft possible without editing expertise, fluent writing in a target language, a rehearsed topic or willingness to appear on camera. The creator decides what leaves the studio.

## Audience and P0 journeys

| Creator | Starting point | Required outcome |
| --- | --- | --- |
| Regional-language storyteller | A spoken thought or text in Express | Review transcript, answer a relevant follow-up if needed, edit a personalised post and reuse it for slides or a narrated faceless reel |
| Singer recording at home | One video or separately recorded sound and picture in Perform | Inspect media, choose aspect ratio, align tracks, improve clarity, trim safely, review captions and compare original to edited MP4 |
| New creator without a topic | Native-language voice conversation in Discover | Receive one personalised question at a time, identify a story, save it to a durable Idea Bank and reopen it as an Express draft |

## Functional requirements

1. **Creative Director** infers intent, proposes a structured sequence and revises content through conversation. Validate each operation and ask for clarification on ambiguity. Retain revision history.
2. **Personality DNA** starts with explicit tone, vocabulary, storytelling and language preferences. Require opt-in before learning from content and review before saving inferred traits. Support inspection, correction, withdrawal and deletion. A new draft must respect the current profile.
3. **Identity Shield** defaults to private drafts. Flag potential personal details for user-approved redaction, strip unnecessary metadata from exports, offer faceless visuals and synthetic narration or preserve original sound. Require approval of the exact final output. No automatic publication.
4. **Content Studio** previews editable text, ordered Instagram carousel PNGs, narrated reels and performance MP4s. Offer multilingual captions and subtitles, preview rendering progress and allow approved downloads.
5. **Reliability** retain source files through retries. Show failures and recovery choices. Persist projects, ideas and edits across sessions. P0 acceptance requires live Sarvam paths and the [demo checks](DEMO.md).

## Priorities and limits

P0 includes all three journeys, real STT, LLM, translation and TTS, basic style and privacy controls, audible enhancement, synchronisation, automatic basic cuts, carousels, faceless video and downloadable results. Start with a tested language pair and one usable template per visual format.

P1 expands editing, personality memory, templates, smart cropping, optional face blur, source separation and more advanced noise or echo suppression. Evaluate Demucs, DeepFilterNet and MediaPipe only if quality and runtime justify them.

P2 candidates include explicit user-directed publishing, voice cloning subject to separate consent review, advanced mastering, analytics, billing and desktop apps. These are outside hackathon acceptance.

Transcription, redaction and translation may miss context. Users must review sensitive details and claims. Use noise or echo reduction only where reliable. Low-confidence alignment needs manual confirmation. Faceless output cannot guarantee anonymity. Provider coverage, file limits and track eligibility remain to be confirmed.
