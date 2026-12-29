export interface LanguageOption {
  code: string;
  label: string;
  nativeLabel: string;
  supportsTts: boolean;
}

export interface VoiceOption {
  id: string;
  label: string;
  model: "bulbul:v3" | "bulbul:v4-flash";
  style: string;
  languages: readonly string[];
}

export interface ScriptSegment {
  segment_id: string;
  text: string;
}

export interface LocalisedDraft {
  base_revision_id: string;
  revision_id?: string;
  source_language: string;
  target_language: string;
  segments: readonly ScriptSegment[];
  requires_approval: boolean;
  approved: boolean;
}

export interface NarrationPreview {
  revision_id: string;
  language: string;
  voice: string;
  model: string;
  mime: string;
  duration_ms: number | null;
  audio_url: string | null;
  warnings: readonly string[];
  is_fixture: boolean;
}

/** Verified Bulbul TTS languages (11) matching apps/api/app/providers/sarvam/tts.py. */
export const BULBUL_LANGUAGES: readonly LanguageOption[] = [
  { code: "hi-IN", label: "Hindi", nativeLabel: "हिन्दी", supportsTts: true },
  { code: "kn-IN", label: "Kannada", nativeLabel: "ಕನ್ನಡ", supportsTts: true },
  { code: "en-IN", label: "English (India)", nativeLabel: "English", supportsTts: true },
  { code: "ta-IN", label: "Tamil", nativeLabel: "தமிழ்", supportsTts: true },
  { code: "te-IN", label: "Telugu", nativeLabel: "తెలుగు", supportsTts: true },
  { code: "ml-IN", label: "Malayalam", nativeLabel: "മലയാളം", supportsTts: true },
  { code: "mr-IN", label: "Marathi", nativeLabel: "मराठी", supportsTts: true },
  { code: "bn-IN", label: "Bengali", nativeLabel: "বাংলা", supportsTts: true },
  { code: "gu-IN", label: "Gujarati", nativeLabel: "ગુજરાતી", supportsTts: true },
  { code: "pa-IN", label: "Punjabi", nativeLabel: "ਪੰਜਾਬੀ", supportsTts: true },
  { code: "od-IN", label: "Odia", nativeLabel: "ଓଡ଼ିଆ", supportsTts: true },
] as const;

/** Curated voices verified in sarvamai 0.1.52 matching tts.py allowlists. */
export const BULBUL_VOICES: readonly VoiceOption[] = [
  {
    id: "shubh",
    label: "Shubh",
    model: "bulbul:v3",
    style: "Warm neutral narration",
    languages: BULBUL_LANGUAGES.map((lang) => lang.code),
  },
  {
    id: "ritu",
    label: "Ritu",
    model: "bulbul:v3",
    style: "Clear friendly storytelling",
    languages: BULBUL_LANGUAGES.map((lang) => lang.code),
  },
  {
    id: "aditya",
    label: "Aditya",
    model: "bulbul:v3",
    style: "Calm conversational",
    languages: BULBUL_LANGUAGES.map((lang) => lang.code),
  },
  {
    id: "priya",
    label: "Priya",
    model: "bulbul:v3",
    style: "Bright expressive",
    languages: BULBUL_LANGUAGES.map((lang) => lang.code),
  },
  {
    id: "simran_hi_narration",
    label: "Simran (Hindi Narration)",
    model: "bulbul:v4-flash",
    style: "Persona · Hindi storytelling",
    languages: ["hi-IN"],
  },
  {
    id: "chaitra_kn_narration",
    label: "Chaitra (Kannada Narration)",
    model: "bulbul:v4-flash",
    style: "Persona · Kannada storytelling",
    languages: ["kn-IN"],
  },
  {
    id: "shubh_en_narration",
    label: "Shubh (English Narration)",
    model: "bulbul:v4-flash",
    style: "Persona · English storytelling",
    languages: ["en-IN"],
  },
] as const;
