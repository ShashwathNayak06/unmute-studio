import type {
  LocalisedDraft,
  ScriptSegment,
} from "@/features/multilingual/types";
import type {
  DiscoverFixtureManifest,
  IdeaItem,
  InterviewTurn,
} from "./types";

export const DISCOVER_FIXTURE_MANIFEST: DiscoverFixtureManifest = {
  label: "DEV FIXTURE",
  source: "Synthetic creator interview authored for offline UI verification",
  language: "en-IN, hi-IN, kn-IN",
  expected_outcome:
    "One contextual follow-up, grounded vs ungrounded flags, Idea Bank CRUD and multi-language preview without live network calls.",
};

export const FIXTURE_PROJECT_ID = "11111111-1111-4111-8111-111111111111";
export const FIXTURE_EXPRESS_PROJECT_ID = "22222222-2222-4222-8222-222222222222";
export const FIXTURE_REVISION_ID = "33333333-3333-4333-8333-333333333333";

export const FIXTURE_INTERVIEW_TURNS: readonly InterviewTurn[] = [
  {
    id: "turn-1",
    role: "assistant",
    text: "Tell me about something small you taught someone recently or tried for the first time.",
    language: "en-IN",
  },
  {
    id: "turn-2",
    role: "user",
    text: "My name is Asha and I baked 12 cakes today for my neighbours. It was my first time sharing them outside family.",
    language: "en-IN",
    via_voice: true,
  },
  {
    id: "turn-3",
    role: "assistant",
    text: "What surprised you most when your neighbours tasted the cakes?",
    language: "en-IN",
    suggestions: [
      {
        id: "sug-1",
        title: "Baking 12 cakes for neighbours",
        story:
          "My name is Asha and I baked 12 cakes today — my first time sharing bakes outside family.",
        language: "en-IN",
        source_quotes: ["baked 12 cakes today", "first time sharing them outside family"],
        grounded: true,
      },
      {
        id: "sug-2",
        title: "Launching a neighbourhood bakery chain",
        story: "Turn this into a story about opening three commercial bakery shops.",
        language: "en-IN",
        source_quotes: ["three commercial bakery shops"],
        grounded: false,
      },
    ],
    flags: [
      {
        kind: "unsupported_claim",
        field: "idea_suggestions",
        excerpt: "Launching a neighbourhood bakery chain",
        suggestion: "Verify this suggestion against what you actually shared.",
      },
    ],
  },
] as const;

export const FIXTURE_IDEAS: readonly IdeaItem[] = [
  {
    id: "44444444-4444-4444-8444-444444444444",
    project_id: FIXTURE_PROJECT_ID,
    title: "Baking 12 cakes for neighbours",
    story:
      "My name is Asha and I baked 12 cakes today for my neighbours. It was my first time sharing them outside family.",
    language: "en-IN",
    version: 1,
    created_at: "2026-12-26T04:00:00Z",
    updated_at: "2026-12-26T04:00:00Z",
  },
] as const;

export const FIXTURE_SOURCE_SEGMENTS: readonly ScriptSegment[] = [
  { segment_id: "seg-1", text: "My name is Asha and I baked 12 cakes today." },
  { segment_id: "seg-2", text: "This is my first story on Unmute Studio." },
] as const;

export const FIXTURE_TRANSLATIONS: Record<string, readonly ScriptSegment[]> = {
  "hi-IN": [
    { segment_id: "seg-1", text: "मेरा नाम आशा है और मैंने आज 12 केक बनाए।" },
    { segment_id: "seg-2", text: "अनम्यूट स्टूडियो पर यह मेरी पहली कहानी है।" },
  ],
  "kn-IN": [
    { segment_id: "seg-1", text: "ನನ್ನ ಹೆಸರು ಆಶಾ ಮತ್ತು ನಾನು ಇಂದು 12 ಕೇಕ್‌ಗಳನ್ನು ಬೇಯಿಸಿದೆ." },
    { segment_id: "seg-2", text: "ಇದು ಅನ್‌ಮ್ಯೂಟ್ ಸ್ಟುಡಿಯೋದಲ್ಲಿ ನನ್ನ ಮೊದಲ ಕಥೆ." },
  ],
};

export function buildFixtureLocalisedDraft(targetLanguage: string): LocalisedDraft {
  const mapped =
    FIXTURE_TRANSLATIONS[targetLanguage] ??
    FIXTURE_SOURCE_SEGMENTS.map((segment) => ({
      segment_id: segment.segment_id,
      text: `[DEV FIXTURE · ${targetLanguage}] ${segment.text}`,
    }));
  return {
    base_revision_id: FIXTURE_REVISION_ID,
    source_language: "en-IN",
    target_language: targetLanguage,
    segments: mapped,
    requires_approval: true,
    approved: false,
  };
}
