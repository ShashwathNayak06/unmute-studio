import { ApiError } from "@/lib/api";
import { privateApi } from "@/lib/auth";
import type { Asset, Job, Page, Project, Revision } from "@/types/platform";
import type { IdeaItem, InterviewTurn } from "./types";

interface IdeaPage {
  items: IdeaItem[];
  next_cursor: string | null;
}

interface MessagePage {
  items: Array<{
    id: string;
    role: "user" | "assistant";
    language: string;
    text: string;
    created_at: string;
  }>;
}

interface RevisionPage {
  items: Revision[];
  next_cursor: string | null;
}

interface PrivacyState {
  revision_id: string | null;
  approval_id: string | null;
}

export async function getApprovedDiscoverSource(project: Project, signal?: AbortSignal) {
  if (!project.head_revision_id) return null;
  const [page, privacy] = await Promise.all([
    privateApi<RevisionPage>(`/projects/${encodeURIComponent(project.id)}/revisions`, { signal }),
    privateApi<PrivacyState>(`/projects/${encodeURIComponent(project.id)}/privacy`, { signal }),
  ]);
  const revision = page.items.find((item) => item.id === project.head_revision_id);
  const draft = revision?.draft;
  const text = draft?.body.text;
  if (!revision || !draft || !["post", "faceless"].includes(draft.format) || typeof text !== "string" || !text.trim()) return null;
  return {
    revision,
    text,
    language: draft.language,
    approved: privacy.revision_id === revision.id && !!privacy.approval_id,
  };
}

async function waitForJob(project: Project, job: Job, signal: AbortSignal) {
  let current = job;
  for (let attempt = 0; attempt < 100; attempt += 1) {
    if (current.status === "succeeded") return current;
    if (current.status === "failed" || current.status === "cancelled")
      throw new Error(current.error?.code ?? `job_${current.status}`);
    await wait(1200, signal);
    current = await privateApi<Job>(`/jobs/${encodeURIComponent(current.id)}`, { signal });
  }
  throw new ApiError(408, {
    code: "job_timeout",
    message: "The job is still processing. Check again shortly.",
    request_id: job.id,
    retryable: true,
  });
}

export async function submitLocalisation(
  project: Project,
  revisionId: string,
  sourceLanguage: string,
  targetLanguage: string,
  signal: AbortSignal,
) {
  const job = await privateApi<Job>(`/projects/${encodeURIComponent(project.id)}/localise`, {
    method: "POST",
    headers: { "Idempotency-Key": crypto.randomUUID() },
    body: JSON.stringify({ revision_id: revisionId, target_language: targetLanguage }),
    signal,
  });
  const completed = await waitForJob(project, job, signal);
  const translatedId = completed.result?.revision_id;
  if (!translatedId) throw new Error("translation_revision_missing");
  const page = await privateApi<RevisionPage>(
    `/projects/${encodeURIComponent(project.id)}/revisions`, { signal },
  );
  const revision = page.items.find((item) => item.id === translatedId);
  const text = revision?.draft?.body.text;
  if (!revision || typeof text !== "string") throw new Error("translation_revision_unavailable");
  return {
    base_revision_id: revisionId,
    source_language: sourceLanguage,
    target_language: targetLanguage,
    segments: [{ segment_id: "body.text", text }],
    requires_approval: true,
    approved: false,
    revision_id: translatedId,
  };
}

export async function submitNarration(
  project: Project,
  revisionId: string,
  voice: string,
  signal: AbortSignal,
) {
  const job = await privateApi<Job>(`/projects/${encodeURIComponent(project.id)}/narration`, {
    method: "POST",
    headers: { "Idempotency-Key": crypto.randomUUID() },
    body: JSON.stringify({ revision_id: revisionId, voice }),
    signal,
  });
  const completed = await waitForJob(project, job, signal);
  const assetId = completed.result?.asset_ids?.[0];
  if (!assetId) throw new Error("narration_asset_missing");
  const audio = await privateApi<Blob>(
    `/projects/${encodeURIComponent(project.id)}/outputs/audio/${encodeURIComponent(assetId)}`,
    { signal },
    true,
  );
  return { audioUrl: URL.createObjectURL(audio), warnings: completed.result?.warnings ?? [] };
}

export async function getDiscoverProject(signal?: AbortSignal) {
  const projects = await listProjects(signal);
  return projects.find((project) => project.mode === "discover") ?? null;
}

export async function listProjects(signal?: AbortSignal) {
  const items: Project[] = [];
  let cursor: string | null | undefined;
  do {
    const query = new URLSearchParams({ archived: "false", limit: "100" });
    if (cursor) query.set("cursor", cursor);
    const page: Page<Project> = await privateApi("/projects?" + query, {
      signal,
    });
    items.push(...page.items);
    cursor = page.next_cursor;
  } while (cursor);
  return items;
}

export async function listIdeas(signal?: AbortSignal) {
  const items: IdeaItem[] = [];
  let cursor: string | null | undefined;
  do {
    const query = new URLSearchParams({ limit: "100" });
    if (cursor) query.set("cursor", cursor);
    const page: IdeaPage = await privateApi("/ideas?" + query.toString(), {
      signal,
    });
    items.push(...page.items);
    cursor = page.next_cursor;
  } while (cursor);
  return items;
}

export async function listInterviewTurns(
  projectId: string,
  signal?: AbortSignal,
): Promise<InterviewTurn[]> {
  const page = await privateApi<MessagePage>(
    `/projects/${encodeURIComponent(projectId)}/discover/messages`,
    { signal },
  );
  return page.items.map((message) => ({
    id: message.id,
    role: message.role,
    text: message.text,
    language: message.language,
  }));
}

export function createIdea(
  projectId: string,
  fields: Pick<IdeaItem, "title" | "story" | "language">,
) {
  return privateApi<IdeaItem>("/ideas", {
    method: "POST",
    body: JSON.stringify({ project_id: projectId, ...fields }),
  });
}

export function updateIdea(
  ideaId: string,
  expectedVersion: number,
  fields: Pick<IdeaItem, "title" | "story">,
) {
  return privateApi<IdeaItem>(`/ideas/${encodeURIComponent(ideaId)}`, {
    method: "PATCH",
    body: JSON.stringify({ expected_version: expectedVersion, ...fields }),
  });
}

export function deleteIdea(ideaId: string) {
  return privateApi<void>(`/ideas/${encodeURIComponent(ideaId)}`, {
    method: "DELETE",
  });
}

export function handoffIdea(ideaId: string, targetProjectId: string) {
  return privateApi(`/ideas/${encodeURIComponent(ideaId)}/handoff`, {
    method: "POST",
    body: JSON.stringify({ target_project_id: targetProjectId }),
  });
}

function wait(milliseconds: number, signal: AbortSignal) {
  return new Promise<void>((resolve, reject) => {
    if (signal.aborted) {
      reject(signal.reason ?? new DOMException("Aborted", "AbortError"));
      return;
    }
    const onAbort = () => {
      clearTimeout(timeout);
      reject(signal.reason ?? new DOMException("Aborted", "AbortError"));
    };
    const timeout = setTimeout(() => {
      signal.removeEventListener("abort", onAbort);
      resolve();
    }, milliseconds);
    signal.addEventListener("abort", onAbort, { once: true });
  });
}

export async function submitInterviewTurn(
  project: Project,
  text: string | undefined,
  language: string,
  signal: AbortSignal,
  audio?: Blob,
) {
  let assetId: string | undefined;
  if (audio) {
    const form = new FormData();
    const extension = audio.type.includes("mp4")
      ? "m4a"
      : audio.type.includes("ogg")
        ? "ogg"
        : "webm";
    form.append("file", audio, `discover-voice.${extension}`);
    let asset = await privateApi<Asset>(
      `/projects/${encodeURIComponent(project.id)}/assets`,
      { method: "POST", body: form, signal },
    );
    const uploadedId = asset.id;
    if (asset.state === "pending" && asset.project_id === project.id &&
        asset.kind === "original" && asset.mime.startsWith("audio/")) {
      const inspection = await privateApi<Job>(`/projects/${encodeURIComponent(project.id)}/jobs`, {
        method: "POST",
        headers: { "Idempotency-Key": crypto.randomUUID() },
        body: JSON.stringify({ operation: "inspect", asset_id: uploadedId }),
        signal,
      });
      await waitForJob(project, inspection, signal);
      asset = await privateApi<Asset>(`/assets/${encodeURIComponent(uploadedId)}`, { signal });
    }
    if (
      asset.id !== uploadedId ||
      asset.project_id !== project.id ||
      asset.kind !== "original" ||
      asset.state !== "ready" ||
      !asset.mime.startsWith("audio/")
    ) {
      throw new Error("uploaded_audio_unavailable");
    }
    assetId = asset.id;
  }
  let job = await privateApi<Job>(
    `/projects/${encodeURIComponent(project.id)}/interview`,
    {
      method: "POST",
      headers: { "Idempotency-Key": crypto.randomUUID() },
      body: JSON.stringify({
        ...(text ? { text } : {}),
        ...(assetId ? { asset_id: assetId } : {}),
        language,
        base_revision_id: project.head_revision_id,
        speak_reply: false,
      }),
      signal,
    },
  );

  for (let attempt = 0; attempt < 50; attempt += 1) {
    if (job.status === "succeeded") return job;
    if (job.status === "failed" || job.status === "cancelled")
      throw new Error(job.error?.code ?? `interview_${job.status}`);
    await wait(1200, signal);
    job = await privateApi<Job>(`/jobs/${encodeURIComponent(job.id)}`, {
      signal,
    });
  }
  throw new ApiError(408, {
    code: "job_timeout",
    message: "The interview is still processing. Check the job again shortly.",
    request_id: job.id,
    retryable: true,
  });
}
