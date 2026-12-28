import type { Job, Project } from "../../types/platform";

export type Warning = { excerpt: string; suggestion: string };
export type Revision = {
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
    body: { text: string };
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
function parseFlag(value: unknown): Warning {
  check(value && typeof value === "object");
  const flag = value as Record<string, unknown>;
  check(
    flag.kind === "unsupported_claim" &&
      flag.field === "body.text" &&
      typeof flag.excerpt === "string" &&
      flag.excerpt.length > 0 &&
      flag.excerpt.length <= 160,
  );
  return {
    excerpt: flag.excerpt,
    suggestion: "Check this detail against your words.",
  };
}

export function draftSession(api: Request, wait: Delay) {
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
      draft.format === "post" &&
        Array.isArray(draft.asset_ids) &&
        !draft.asset_ids.length &&
        typeof draft.language === "string" &&
        /^[a-z]{2,3}-IN$/.test(draft.language) &&
        typeof draft.body.text === "string" &&
        draft.body.text.trim() &&
        draft.body.text.length <= 20000 &&
        !draft.body.text.includes("\0"),
    );
    return {
      id: value.id,
      parent: value.parent_id,
      language: draft.language,
      text: draft.body.text,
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

  async function save(base: Revision, text: string) {
    check(
      project &&
        id(base.id) &&
        text.trim() &&
        text.length <= 12000 &&
        !text.includes("\0"),
    );
    const draft = {
      format: "post",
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
    check(result.language === base.language && result.text === text);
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
  ) {
    check(
      source.trim() &&
        source.length <= 4000 &&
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
        post({ mode: "express", title: "Express post", language }),
      );
      check(id(created.id) && created.mode === "express");
      project = created.id;
    }
    signal.throwIfAborted();
    const path = "/projects/" + project;
    const body = JSON.stringify({
      turn: { text: source, language, base_revision_id: parent },
      format: "post",
      language,
    });
    if (!pending || pending.body !== body)
      pending = { body, key: crypto.randomUUID() };
    const attempt = pending;
    let delay = 400;
    while (true) {
      const job: DraftJob = attempt.jobId
        ? await api<DraftJob>("/jobs/" + attempt.jobId)
        : await api<DraftJob>(path + "/drafts", {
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
        return { ...next, flags: (result.flags ?? []).map(parseFlag) };
      }
      check(job.status === "queued" || job.status === "running");
      progress(
        job.status === "queued"
          ? "Waiting for the writer…"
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
  return { generate, current, save };
}
