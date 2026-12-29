import { useEffect, useRef, useState } from "react";
import { Download, Film, FileText, RefreshCw } from "lucide-react";
import { Button } from "@/components/ui/button";
import { privateApi } from "@/lib/auth";
import { ApiError } from "@/lib/api";
import type { Job, Page, Revision } from "@/types/platform";

type Output = {
  id: string;
  job_id: string;
  asset_id: string;
  revision_id: string;
  format: "text" | "faceless" | "performance" | "carousel";
  slide_index?: number;
  sha256: string;
  consent_id: string | null;
  size_bytes: number;
  fixture: boolean;
  duration_ms: number | null;
  ratio: string | null;
  template_id: string | null;
};
type Voice = {
  asset_id: string | null;
  fixture: string | null;
  synthetic: boolean;
  language: string;
  captions: { start_ms: number; end_ms: number; text: string }[];
};
type Workspace = {
  revision_id: string | null;
  approval_id: string | null;
  outputs: Output[];
  narrations: Voice[];
};
const panel =
  "min-w-0 rounded-2xl border border-edge bg-panel p-4 sm:p-6 space-y-4";
const select = "block w-full rounded-xl bg-panel border border-edge p-3 mt-1";
const active = (job: Job) =>
  job.status === "queued" || job.status === "running";
function Preview({ path, video = false }: { path: string; video?: boolean }) {
  const [src, set] = useState("");
  const [failed, fail] = useState(false);
  useEffect(() => {
    const c = new AbortController();
    let url = "";
    privateApi<Blob>(
      path,
      { signal: AbortSignal.any([c.signal, AbortSignal.timeout(30000)]) },
      true,
    )
      .then((blob) => {
        if (!c.signal.aborted) {
          url = URL.createObjectURL(blob);
          set(url);
        }
      })
      .catch(() => {
        if (!c.signal.aborted) fail(true);
      });
    return () => {
      c.abort();
      if (url) URL.revokeObjectURL(url);
    };
  }, [path]);
  if (failed)
    return (
      <p role="alert">Preview unavailable. Refresh outputs to try again.</p>
    );
  if (!src) return <p role="status">Loading private preview…</p>;
  return video ? (
    <video
      aria-label="Watermarked preview"
      className="max-h-96 w-full rounded-xl bg-black"
      controls
      playsInline
      src={src}
      onError={() => fail(true)}
    />
  ) : (
    <audio
      aria-label="Narration preview"
      className="max-w-full"
      controls
      src={src}
      onError={() => fail(true)}
    />
  );
}
export function Exports({
  project,
  head,
  blocked,
}: {
  project: string;
  head?: Revision;
  blocked: boolean;
}) {
  const path = "/projects/" + project;
  const [state, set] = useState<Workspace>();
  const [jobs, history] = useState<Job[]>([]);
  const [version, refresh] = useState(0);
  const [video, format] = useState(false);
  const [ratio, aspect] = useState("9:16");
  const [template, style] = useState("minimal");
  const [index, voice] = useState(0);
  const [reviewKey, check] = useState("");
  const [proposal, plan] = useState("");
  const [error, fail] = useState("");
  const [busy, wait] = useState(false);
  const [shown, show] = useState("");
  const [count, more] = useState(5);
  const retry = useRef({ hash: "", id: "" });
  useEffect(() => {
    function update() {
      refresh((i) => i + 1);
    }
    function request(event: Event) {
      const { id, format: f } = (event as CustomEvent).detail;
      plan(id);
      format(f === "faceless");
      check("");
      update();
      document.getElementById("exports")?.focus();
    }
    window.addEventListener("studio-jobs", update);
    window.addEventListener("studio-render", request);
    return () => {
      window.removeEventListener("studio-jobs", update);
      window.removeEventListener("studio-render", request);
    };
  }, []);
  useEffect(() => {
    const c = new AbortController();
    let timer: ReturnType<typeof setTimeout>;
    async function load() {
      try {
        const get = <T,>(url: string) =>
          privateApi<T>(url, {
            signal: AbortSignal.any([c.signal, AbortSignal.timeout(12000)]),
          });
        const rows: Job[] = [];
        let next: string | null = null;
        do {
          const page: Page<Job> = await get(
            path + "/jobs?limit=100" + (next ? "&cursor=" + next : ""),
          );
          rows.push(...page.items);
          next = page.next_cursor ?? null;
        } while (next);
        const ws = await get<Workspace>(path + "/outputs");
        if (c.signal.aborted) return;
        history(
          rows.sort(
            (a, b) =>
              Number(active(b)) - Number(active(a)) ||
              (b.created_at ?? "").localeCompare(a.created_at ?? ""),
          ),
        );
        set(ws);
        if (rows.some(active)) timer = setTimeout(load, 1400);
      } catch {
        if (!c.signal.aborted)
          fail("Could not refresh job history. Retry to check current access.");
      }
    }
    void load();
    return () => {
      c.abort();
      clearTimeout(timer);
    };
  }, [path, version]);
  const voiceRef = state?.narrations[index];
  const voiceKey = JSON.stringify([state?.approval_id, voiceRef]);
  const reviewed = !!voiceRef && reviewKey === voiceKey;
  const canUse =
    !!state?.approval_id && state.revision_id === head?.id && !blocked;
  async function act(task: () => Promise<unknown>) {
    if (busy) return;
    wait(true);
    fail("");
    try {
      await task();
    } catch (e) {
      fail(
        e instanceof ApiError && [403, 409].includes(e.status)
          ? "Access or content changed. Recheck approval and refresh Studio."
          : "The request failed. Refresh to check its status before retrying.",
      );
    } finally {
      wait(false);
      refresh((x) => x + 1);
    }
  }
  function submit(special?: "performance" | "carousel") {
    const data = {
      operation: "render",
      format: special ?? (video ? "faceless" : "text"),
      revision_id: head?.id,
      approval_id: state?.approval_id,
      ...(special
        ? special === "carousel"
          ? { aspect_ratio: "1:1" }
          : {}
        : video
          ? {
              aspect_ratio: ratio,
              template_id: template,
              narration_asset_id: voiceRef?.asset_id,
              fixture: voiceRef?.fixture,
              captions_reviewed: reviewed,
            }
          : {}),
    };
    const body = JSON.stringify(
      proposal ? { confirm: true, render: data } : data,
    );
    if (retry.current.hash !== proposal + body)
      retry.current = { hash: proposal + body, id: crypto.randomUUID() };
    void act(async () => {
      await privateApi(
        path + (proposal ? "/messages/" + proposal + "/execute" : "/jobs"),
        {
          method: "POST",
          body,
          headers: { "Idempotency-Key": retry.current.id },
        },
      );
      retry.current.hash = "";
      plan("");
      check("");
      window.dispatchEvent(new Event("studio-rendered"));
    });
  }
  function consent(o: Output) {
    return act(() =>
      privateApi("/revisions/" + o.revision_id + "/approve-export", {
        method: "POST",
        body: JSON.stringify({
          output_id: o.id,
          asset_ids: [o.asset_id],
          sha256: o.sha256,
          confirm: !o.consent_id,
          consent_id: o.consent_id,
        }),
      }),
    );
  }
  function download(o: Output) {
    return act(async () => {
      const file = await privateApi<Blob>(
        "/assets/" + o.asset_id + "/download?revision_id=" + o.revision_id,
        { signal: AbortSignal.timeout(45000) },
        true,
      );
      const a = document.createElement("a");
      a.href = URL.createObjectURL(file);
      a.download =
        "unmute-" +
        o.revision_id +
        "-" +
        o.asset_id +
        (o.format === "text"
          ? ".txt"
          : o.format === "carousel"
            ? ".png"
            : ".mp4");
      a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 1000);
    });
  }
  return (
    <section id="exports" aria-label="Exports" tabIndex={-1} className={panel}>
      <header className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-lg font-semibold">Export studio</h2>
        <Button
          className="secondary"
          disabled={busy}
          onClick={() => {
            fail("");
            refresh((x) => x + 1);
            show("");
          }}
        >
          <RefreshCw size={16} />
          Refresh outputs
        </Button>
      </header>
      {error && (
        <p role="alert" className="text-orange-200">
          {error}
        </p>
      )}
      {!state ? (
        <p role="status">Loading outputs…</p>
      ) : !canUse ? (
        <p className="text-mist">
          Save and approve the current revision in Identity Shield to prepare an
          output.
        </p>
      ) : (
        <>
          <fieldset disabled={busy} className="space-y-4 min-w-0">
            <legend className="mb-3 text-sm text-mist">
              Approved content · v{head?.version} · {head?.draft?.language}
            </legend>
            {proposal ? (
              <div>
                Director proposal · {video ? "Faceless reel" : "Text"}{" "}
                <Button className="secondary" onClick={() => plan("")}>
                  Dismiss proposal
                </Button>
              </div>
            ) : (
              <div className="flex flex-wrap gap-2">
                <Button
                  aria-pressed={!video}
                  className={video ? "secondary" : ""}
                  onClick={() => format(false)}
                >
                  <FileText size={16} />
                  Plain text
                </Button>
                <Button
                  aria-pressed={video}
                  className={!video ? "secondary" : ""}
                  onClick={() => format(true)}
                >
                  <Film size={16} />
                  Faceless reel
                </Button>
              </div>
            )}
            {video && (
              <>
                <div className="grid gap-3 sm:grid-cols-3">
                  <label>
                    Aspect ratio
                    <select
                      className={select}
                      value={ratio}
                      onChange={(e) => aspect(e.target.value)}
                    >
                      {["9:16", "1:1", "16:9"].map((x) => (
                        <option key={x}>{x}</option>
                      ))}
                    </select>
                  </label>
                  <label>
                    Template
                    <select
                      className={select}
                      value={template}
                      onChange={(e) => style(e.target.value)}
                    >
                      <option value="minimal">Minimal typography</option>
                      <option value="story">Storytelling</option>
                      <option value="lesson">Educational</option>
                    </select>
                  </label>
                  <label>
                    Narration
                    <select
                      className={select}
                      disabled={!state.narrations.length}
                      value={index}
                      onChange={(e) => {
                        voice(Number(e.target.value));
                        check("");
                      }}
                    >
                      {state.narrations.map((n, i) => (
                        <option key={i} value={i}>
                          {n.fixture || n.synthetic
                            ? "DEV FIXTURE"
                            : "Voice " + (i + 1)}{" "}
                          · {n.language}
                        </option>
                      ))}
                    </select>
                  </label>
                </div>
                {!voiceRef ? (
                  <p>
                    No matching approved narration. Live narration is
                    unavailable.
                  </p>
                ) : (
                  <>
                    {(voiceRef.fixture || voiceRef.synthetic) && (
                      <p className="text-amber-200">
                        DEV FIXTURE · Synthetic speech, no live Sarvam audio
                      </p>
                    )}
                    <Preview
                      key={voiceKey}
                      path={
                        path +
                        "/outputs/audio/" +
                        (voiceRef.fixture ?? voiceRef.asset_id)
                      }
                    />
                    <ol className="max-h-56 overflow-auto space-y-2">
                      {voiceRef.captions.map((c) => (
                        <li key={c.start_ms}>
                          <span className="mr-3 text-sm text-mist">
                            {c.start_ms}–{c.end_ms} ms
                          </span>
                          {c.text}
                        </li>
                      ))}
                    </ol>
                    <label className="block">
                      <input
                        type="checkbox"
                        checked={reviewed}
                        onChange={(e) =>
                          check(e.target.checked ? voiceKey : "")
                        }
                      />{" "}
                      I reviewed this narration and caption timing
                    </label>
                  </>
                )}
              </>
            )}
            <Button
              disabled={video && (!reviewed || !voiceRef)}
              onClick={() => submit()}
            >
              {proposal
                ? "Confirm and render"
                : video
                  ? "Render MP4"
                  : "Prepare UTF-8 text"}
            </Button>
            {!proposal && head?.draft?.format === "performance" && (
              <Button
                disabled={!canUse || busy}
                onClick={() => submit("performance")}
              >
                Render performance MP4
              </Button>
            )}
            {!proposal && head?.draft?.format === "carousel" && (
              <Button
                disabled={!canUse || busy}
                onClick={() => submit("carousel")}
              >
                Render carousel PNGs
              </Button>
            )}
          </fieldset>
          <p className="text-sm text-mist">
            Review the verified output before authorizing its download. Removing
            approval prevents future downloads.
          </p>
          {state.outputs.map((o) => (
            <article key={o.id} className={panel}>
              <h3 className="font-medium">
                Verified{" "}
                {o.format === "text"
                  ? "text"
                  : o.format === "carousel"
                    ? "Slide " + o.slide_index + " · PNG"
                    : "MP4 · " + o.ratio + " · " + o.template_id}{" "}
                · {(o.size_bytes / 1024).toFixed(1)} KB
              </h3>
              {o.fixture && (
                <p className="text-amber-200">
                  DEV FIXTURE · Synthetic narration
                </p>
              )}
              <details>
                <summary className="cursor-pointer text-sm text-mist">
                  Output integrity
                </summary>
                <p className="break-all">SHA-256 · {o.sha256}</p>
              </details>
              {o.format === "carousel" ? (
                <p>
                  {
                    head?.draft?.body.text.split("\n\n")[
                      (o.slide_index ?? 1) - 1
                    ]
                  }
                </p>
              ) : o.format === "text" ? (
                <p
                  className="max-h-36 overflow-auto whitespace-pre-wrap break-words"
                  dir="auto"
                >
                  {head?.draft?.body.text}
                </p>
              ) : shown === o.id ? (
                <Preview
                  key={o.id}
                  video
                  path={"/assets/" + o.asset_id + "/preview"}
                />
              ) : (
                <Button className="secondary" onClick={() => show(o.id)}>
                  Preview video
                </Button>
              )}
              <div className="flex flex-wrap gap-2">
                <Button
                  disabled={busy}
                  className={o.consent_id ? "secondary" : ""}
                  onClick={() => consent(o)}
                >
                  {o.consent_id
                    ? "Revoke export approval"
                    : "Approve this export"}
                </Button>
                {o.consent_id && (
                  <Button disabled={busy} onClick={() => download(o)}>
                    <Download size={16} />
                    Download{" "}
                    {o.format === "text"
                      ? "TXT"
                      : o.format === "carousel"
                        ? "PNG"
                        : "MP4"}
                  </Button>
                )}
              </div>
            </article>
          ))}
        </>
      )}
      <h3 className="font-semibold">Project jobs</h3>
      {state && !jobs.length && (
        <p className="text-sm text-mist">No jobs yet.</p>
      )}
      <ul className="space-y-3">
        {jobs.slice(0, count).map((j) => (
          <li
            key={j.id}
            className="flex flex-wrap items-center justify-between gap-2 border-t border-edge pt-3"
          >
            <div>
              <span className="capitalize">
                {j.operation.replace("_", " ")}
              </span>{" "}
              · {j.status}{" "}
              <span className="text-xs text-mist">
                {j.created_at && new Date(j.created_at).toLocaleString()}
              </span>
              {active(j) && (
                <progress
                  className="block max-w-full accent-violet-400"
                  aria-label="Job progress"
                  max={100}
                  value={j.progress ?? undefined}
                />
              )}
              {j.error && (
                <p className="text-orange-200">
                  {j.error.code === "approval_changed"
                    ? "Approval changed. Review the latest version."
                    : "Job failed. Check inputs before retrying."}
                </p>
              )}
            </div>
            {active(j) ? (
              <Button
                disabled={busy}
                className="secondary"
                onClick={() =>
                  act(() =>
                    privateApi("/jobs/" + j.id + "/cancel", { method: "POST" }),
                  )
                }
              >
                Cancel task
              </Button>
            ) : (
              j.operation === "render" &&
              ["failed", "cancelled"].includes(j.status) && (
                <Button
                  className="secondary"
                  disabled={busy || !canUse}
                  onClick={() =>
                    act(() =>
                      privateApi("/jobs/" + j.id + "/retry", {
                        method: "POST",
                      }),
                    )
                  }
                >
                  Retry render
                </Button>
              )
            )}
          </li>
        ))}
      </ul>
      {jobs.length > count && (
        <Button className="secondary" onClick={() => more((n) => n + 10)}>
          More jobs
        </Button>
      )}
    </section>
  );
}
