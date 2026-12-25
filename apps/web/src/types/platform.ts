export type UUID = string;
export type Language = string; // BCP 47
export type Mode = "express" | "perform" | "discover";
export interface Identity {
  id: UUID;
  email: string | null;
}
export interface Project {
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
export interface Job {
  id: UUID;
  project_id: UUID;
  operation: "ping";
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
