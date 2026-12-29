export type UUID = string;
export type Language = string; // BCP 47
export type Mode = "express" | "perform" | "discover";
export interface Identity {
  id: UUID;
  email: string | null;
}
export interface Project {
  head_revision_id: UUID | null;
  id: UUID;
  title: string;
  mode: Mode;
  language: Language;
  created_at: string;
  archived_at: string | null;
  status: "draft" | "processing" | "failed" | "archived";
  job_status: Job["status"] | null;
}
export type ProjectUpdate =
  | { title: string; language?: Language }
  | { title?: string; language: Language };
export interface Asset {
  id: UUID;
  project_id: UUID;
  kind: "original" | "derived";
  state: "pending" | "ready" | "rejected";
  mime: string;
  size_bytes: number;
}
export interface Failure {
  error: {
    code: string;
    message: string;
    request_id: UUID;
    retryable: boolean;
  };
}
export interface JobResult {
  transcript?: string | null;
  performance?: Record<string, unknown> | null;
  revision_id?: UUID | null;
  message_ids?: UUID[] | null;
  asset_ids?: UUID[] | null;
  idea_suggestions?:
    | (
        | string
        | {
            id: string;
            title: string;
            story: string;
            language: string;
            grounded: boolean;
            source_quotes: string[];
          }
      )[]
    | null;
  flags?:
    | {
        kind: "personal_detail" | "unsupported_claim";
        field: string;
        excerpt: string;
        suggestion?: string | null;
      }[]
    | null;
  warnings?: string[];
}
export interface Job {
  created_at?: string;
  id: UUID;
  project_id: UUID;
  operation:
    | "transcribe"
    | "inspect"
    | "express"
    | "performance"
    | "ping"
    | "render"
    | "director_plan"
    | "director_execute"
    | "interview"
    | "localise"
    | "narrate";
  progress?: number | null;
  result?: JobResult | null;
  status: "queued" | "running" | "succeeded" | "failed" | "cancelled";
  error?: Failure["error"] | null;
}
export interface RevisionDraft {
  parent_id: UUID | null;
  format: "post" | "carousel" | "faceless" | "performance";
  language: Language;
  body: Record<string, unknown>;
  asset_ids: UUID[];
}
export interface Handoff {
  idea_id: UUID;
  target_project_id: UUID;
  language: Language;
}
export interface Page<T> {
  items: T[];
  next_cursor?: UUID | null;
}

export interface TextDraft {
  format: "post" | "carousel" | "faceless" | "performance";
  language: Language;
  body: { text: string };
  asset_ids: [];
}
export interface RevisionInput {
  parent_id: UUID | null;
  draft: TextDraft;
}
export interface Revision {
  id: UUID;
  project_id: UUID;
  parent_id: UUID | null;
  restored_from_id: UUID | null;
  version: number;
  created_at: string;
  draft: TextDraft | null;
  export_asset_ids: UUID[];
}

type ContentFormat = RevisionDraft["format"];
export type Step =
  | { op: "transcribe"; asset_id: UUID }
  | { op: "draft" | "render"; format: ContentFormat }
  | { op: "translate"; target_language: Language }
  | { op: "narrate"; language: Language };

export interface DirectorMessage {
  channel: "director";
  language: Language;
  id: UUID;
  created_at: string;
  role: "user" | "assistant";
  text: string;
  fixture: boolean;
  job: Job;
  base_revision_id: UUID | null;
  execution_id: UUID | null;
  plan: { steps: Step[] } | null;
  draft: TextDraft | null;
}
export interface Conversation extends Page<DirectorMessage> {
  available: boolean;
  fixture: boolean;
}
