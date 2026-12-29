import { ApiError } from "@/lib/api";
import { privateApi } from "@/lib/auth";
import type { Asset, Job, Page, Project } from "@/types/platform";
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
    const asset = await privateApi<Asset>(
      `/projects/${encodeURIComponent(project.id)}/assets`,
      { method: "POST", body: form, signal },
    );
    if (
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
