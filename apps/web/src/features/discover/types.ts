export type DiscoverTab = "interview" | "ideas" | "multilingual";

export interface StorySuggestionWire {
  id: string;
  title: string;
  story: string;
  language: string;
  source_quotes: readonly string[];
  grounded: boolean;
}

export interface FlagWire {
  kind: "personal_detail" | "unsupported_claim";
  field: string;
  excerpt: string;
  suggestion?: string;
}

export interface InterviewTurn {
  id: string;
  role: "user" | "assistant";
  text: string;
  language: string;
  via_voice?: boolean;
  suggestions?: readonly StorySuggestionWire[];
  flags?: readonly FlagWire[];
  warnings?: readonly string[];
}

export interface IdeaItem {
  id: string;
  project_id: string;
  title: string;
  story: string;
  language: string;
  version: number;
  created_at: string;
  updated_at: string;
}

export interface DiscoverFixtureManifest {
  label: "DEV FIXTURE";
  source: string;
  language: string;
  expected_outcome: string;
}
