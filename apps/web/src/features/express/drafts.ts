import type { Job, Project } from "../../types/platform";

export type Warning = { excerpt: string; suggestion: string };
export type Format = "post" | "carousel" | "faceless";
export type ReviewedIdea = {
  id: string;
  version: number;
  story: string;
  language: string;
  title: string;
};
export type Revision = {
  format: Format;
  slides?: string[];
  id: string;
  parent: string | null;
  text: string;
  language: string;
  flags: Warning[];
};
type Request = <T>(path: string, options?: RequestInit) => Promise<T>;
type DraftJob = Omit<Job, "operation"> & {
  operation: "express";
  result?: { revision_id: string; flags?: unknown[] };
};
type RemoteRevision = {
  id: string;
  project_id: string;
  parent_id: string | null;
  draft: {
    format: string;
    language: string;
    body: Record<string, unknown>;
    asset_ids: string[];
  };
};
type Delay = (ms: number, signal: AbortSignal) => Promise<void>;

function check(value: unknown): asserts value {
  if (!value) throw new Error("invalid_response");
}
function id(value: unknown): value is string {
  return (
    typeof value === "string" &&
    /^[a-f\d]{8}-(?:[a-f\d]{4}-){3}[a-f\d]{12}$/i.test(value)
  );
}
const fields = {
  post: "text",
  carousel: "slides",
  faceless: "script",
} as const;

export function parseBody(format: Format, body: Record<string, unknown>) {
  check(body && typeof body === "object" && Object.keys(body).length === 1);
  const content = body[fields[format]];
  function valid(value: unknown, max: number): value is string {
    return (
      typeof value === "string" &&
      !!value.trim() &&
      value.length <= max &&
      !value.includes("\0")
    );
  }
  if (format === "carousel") {
    check(
      Array.isArray(content) &&
        content.length >= 2 &&
        content.length <= 10 &&
        content.every((item) => valid(item, 600)) &&
        new Set(content.map((s) => s.trim())).size === content.length,
    );
    return { text: content.join("\n\n"), slides: content as string[] };
  }
  check(valid(content, format === "post" ? 12000 : 4000));
  return { text: content };
}

export function parseIdeas(data: unknown, tags: string[]) {
  check(data && typeof data === "object");
  const page = data as { items?: unknown[]; next_cursor?: unknown };
  check(Array.isArray(page.items) && page.items.length <= 100);
  const seen = new Set<string>();
  const items = page.items.map((item): ReviewedIdea => {
    check(item && typeof item === "object");
    const value = item as Partial<ReviewedIdea>;
    check(typeof value.language === "string");
    const language = value.language.includes("-")
      ? value.language
      : value.language + "-IN";
    check(
      id(value.id) &&
        !seen.has(value.id) &&
        typeof value.version === "number" &&
        Number.isSafeInteger(value.version) &&
        value.version > 0 &&
        typeof value.title === "string" &&
        value.title.trim() &&
        value.title.length <= 160 &&
        typeof value.story === "string" &&
        value.story.trim() &&
        value.story.length <= 5000 &&
        !value.story.includes("\0") &&
        tags.includes(language),
    );
    seen.add(value.id);
    return {
      id: value.id,
      title: value.title,
      story: value.story,
      version: value.version,
      language,
    };
  });
  check(page.next_cursor == null || id(page.next_cursor));
  return { items, next: page.next_cursor ?? null };
}

function parseFlag(value: unknown, format: Format): Warning {
  check(value && typeof value === "object");
  const flag = value as Record<string, unknown>;
  check(
    flag.kind === "unsupported_claim" &&
      flag.field === "body." + fields[format] &&
      typeof flag.excerpt === "string" &&
      flag.excerpt.length > 0 &&
      flag.excerpt.length <= 160,
  );
  return {
    excerpt: flag.excerpt,
    suggestion: "Check this detail against your words.",
  };
}

export function draftSession(
  api: Request,
  wait: Delay,
  format: Format = "post",
) {
  let project: string | undefined;
  let pending: { body: string; key: string; jobId?: string } | undefined;
  const post = (data: unknown) => ({
    method: "POST",
    body: JSON.stringify(data),
  });
  function revision(value: RemoteRevision, parent?: string | null): Revision {
    check(
      id(value.id) &&
        value.project_id === project &&
        (value.parent_id === null || id(value.parent_id)),
    );
    if (parent !== undefined && value.parent_id !== parent)
      throw new Error("stale_revision");
    const draft = value.draft;
    check(
      draft.format === format &&
        Array.isArray(draft.asset_ids) &&
        !draft.asset_ids.length &&
        typeof draft.language === "string" &&
        /^[a-z]{2,3}-IN$/.test(draft.language),
    );
    return {
      id: value.id,
      parent: value.parent_id,
      language: draft.language,
      format,
      ...parseBody(
        format,
        typeof draft.body.text === "string" && format !== "post"
          ? format === "carousel"
            ? { slides: draft.body.text.split("\n\n") }
            : { script: draft.body.text }
          : draft.body,
      ),
      flags: [],
    };
  }

  async function current() {
    check(project);
    const head = revision(
      await api<RemoteRevision>("/projects/" + project + "/drafts/current"),
    );
    pending = undefined;
    return head;
  }

  async function save(base: Revision, text: string, slides?: string[]) {
    check(
      project &&
        id(base.id) &&
        text.trim() &&
        text.length <= 12000 &&
        !text.includes("\0"),
    );
    const body = { [fields[format]]: format === "carousel" ? slides : text };
    check(base.format === format && parseBody(format, body).text === text);
    const draft = {
      format,
      language: base.language,
      body: { text },
      asset_ids: [],
    };
    const result = revision(
      await api<RemoteRevision>(
        "/projects/" + project + "/revisions",
        post({ parent_id: base.id, draft }),
      ),
      base.id,
    );
    check(
      result.language === base.language &&
        result.text === text &&
        (format !== "carousel" ||
          JSON.stringify(result.slides) === JSON.stringify(slides)),
    );
    pending = undefined;
    return result;
  }

  async function generate(
    source: string,
    language: string,
    parent: string | null,
    signal: AbortSignal,
    progress: (message: string) => void,
    sourceProject?: string,
    idea?: ReviewedIdea,
  ) {
    if (idea)
      check(
        id(idea.id) &&
          Number.isSafeInteger(idea.version) &&
          idea.version > 0 &&
          source === idea.story &&
          language === idea.language &&
          !sourceProject &&
          !parent,
      );
    check(
      source.trim() &&
        source.length <= (idea ? 5000 : 4000) &&
        !source.includes("\0") &&
        (parent === null || id(parent)),
    );
    signal.throwIfAborted();
    // Start in the voice project's scope. Further edits stay bound to the post's own head.
    if (!project && sourceProject) {
      check(id(sourceProject));
      project = sourceProject;
    }
    if (!project) {
      progress("Creating a private project…");
      const created = await api<Project>(
        "/projects",
        post({ mode: "express", title: "Express draft", language }),
      );
      check(id(created.id) && created.mode === "express");
      project = created.id;
    }
    signal.throwIfAborted();
    const path = "/projects/" + project;
    const suffix = idea ? "?expected_version=" + idea.version : "";
    const body = JSON.stringify(
      idea
        ? { idea_id: idea.id, format, language }
        : {
            turn: { text: source, language, base_revision_id: parent },
            format,
            language,
          },
    );
    if (!pending || pending.body !== body + suffix)
      pending = { body: body + suffix, key: crypto.randomUUID() };
    const attempt = pending;
    let delay = 400;
    while (true) {
      const job: DraftJob = attempt.jobId
        ? await api<DraftJob>("/jobs/" + attempt.jobId)
        : await api<DraftJob>(path + "/drafts" + suffix, {
            method: "POST",
            body,
            headers: { "Idempotency-Key": attempt.key },
          });
      check(
        id(job.id) &&
          job.project_id === project &&
          job.operation === "express" &&
          (!attempt.jobId || attempt.jobId === job.id),
      );
      attempt.jobId = job.id;
      if (job.status === "failed" || job.status === "cancelled") {
        pending = undefined;
        throw new Error(
          job.status === "cancelled"
            ? "cancelled"
            : (job.error?.code ?? "failed"),
        );
      }
      if (job.status === "succeeded") {
        if (signal.aborted) throw new Error("stale_revision");
        const result = job.result;
        check(
          result &&
            id(result.revision_id) &&
            Array.isArray(result.flags ?? []) &&
            (result.flags?.length ?? 0) <= 40,
        );
        const row = await api<RemoteRevision>(
          path + "/revisions/" + result.revision_id,
        );
        const next = revision(row, parent);
        check(next.id === result.revision_id && next.language === language);
        if (signal.aborted) throw new Error("stale_revision");
        pending = undefined;
        return {
          ...next,
          flags: (result.flags ?? []).map((value) => parseFlag(value, format)),
        };
      }
      check(job.status === "queued" || job.status === "running");
      progress(
        job.status === "queued"
          ? "Waiting for the writer…"
          : format === "carousel"
            ? "Drafting slides…"
            : format === "faceless"
              ? "Drafting narration…"
              : "Drafting your post…",
      );
      try {
        await wait(delay, signal);
        signal.throwIfAborted();
      } catch (reason) {
        if (!signal.aborted) throw reason;
        const end = await api<DraftJob>("/jobs/" + job.id + "/cancel", {
          method: "POST",
        });
        check(
          end.id === job.id &&
            end.project_id === project &&
            end.operation === "express" &&
            end.status === "cancelled",
        );
        pending = undefined;
        throw new Error("cancelled");
      }
      delay = Math.min(3000, delay * 1.5);
    }
  }
  return { generate, current, save, projectId: () => project };
}
