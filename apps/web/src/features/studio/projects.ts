import { useEffect, useState } from "react";
import { privateApi } from "@/lib/auth";
import { ApiError } from "@/lib/api";
import type { Project, Page } from "@/types/platform";

export function problem(error: unknown) {
  if (error instanceof ApiError) {
    if (error.status === 409)
      return "A job is running. Wait for it to finish before archiving.";
    if (error.status === 404)
      return "Project unavailable. It may be archived or no longer accessible.";
    if (error.status === 422)
      return "Check the title and language code, for example en-IN.";
  }
  return "Couldn’t reach your workspace. Check your connection and try again.";
}

async function list(archived: boolean, signal: AbortSignal) {
  const result: Project[] = [];
  let cursor: string | null | undefined;
  do {
    const params = new URLSearchParams({
      archived: String(archived),
      limit: "100",
    });
    if (cursor) params.set("cursor", cursor);
    const page: Page<Project> = await privateApi("/projects?" + params, {
      signal,
    });
    result.push(...page.items);
    cursor = page.next_cursor;
  } while (cursor);
  return result.sort(
    (a, b) => Date.parse(b.created_at) - Date.parse(a.created_at),
  );
}

export function useProjects(archived = false, id?: string) {
  const [data, setData] = useState<{
    key: string;
    rows: Project[];
    error?: string;
  }>();
  const [version, setVersion] = useState(0);
  // Retain the mounted editor while refreshing metadata or job status.
  const key = JSON.stringify([archived, id, id ? null : version]);
  useEffect(() => {
    const controller = new AbortController();
    const signal = AbortSignal.any([
      controller.signal,
      AbortSignal.timeout(15000),
    ]);
    async function read() {
      try {
        const rows = id
          ? [
              await privateApi<Project>("/projects/" + encodeURIComponent(id), {
                signal,
              }),
            ]
          : await list(archived, signal);
        if (!controller.signal.aborted) setData({ key, rows });
      } catch (error) {
        if (!controller.signal.aborted)
          setData((old) =>
            id &&
            old?.key === key &&
            old.rows.length &&
            !(
              error instanceof ApiError &&
              [401, 403, 404].includes(error.status)
            )
              ? { ...old, error: problem(error) }
              : { key, rows: [], error: problem(error) },
          );
      }
    }
    void read();
    return () => controller.abort();
  }, [key, id, archived, version]);
  const current = data?.key === key ? data : undefined;
  const processing = current?.rows.some((p) => p.status === "processing");
  useEffect(() => {
    if (!processing) return;
    const id = setTimeout(() => setVersion((x) => x + 1), 8000);
    return () => clearTimeout(id);
  }, [processing, data]);
  return {
    projects: current?.rows,
    error: current?.error,
    reload: () => setVersion((x) => x + 1),
  };
}
