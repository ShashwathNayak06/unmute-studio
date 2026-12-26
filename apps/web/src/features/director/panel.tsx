import { useEffect, useRef, useState } from "react";
import { ArrowUp, Clapperboard, RefreshCw } from "lucide-react";
import { Button } from "@/components/ui/button";
import { privateApi } from "@/lib/auth";
import { ApiError } from "@/lib/api";
import type { Conversation, Job, Project, Step } from "@/types/platform";

function label(step: Step) {
  switch (step.op) {
    case "draft":
      return "Write a " + step.format;
    case "transcribe":
      return "Transcribe attached recording";
    case "translate":
      return "Translate to " + step.target_language;
    case "narrate":
      return "Narrate in " + step.language;
    case "render":
      return "Render " + step.format;
  }
}

function problem(code?: string) {
  switch (code) {
    case "stale_revision":
      return "The saved version changed. Review your edits and reopen the project before requesting another plan.";
    case "unsupported_language":
      return "This language is unavailable for Director requests.";
    case "review_required":
      return "Review this draft in Identity Shield before continuing.";
    case "stale_review":
      return "Privacy or consent changed. Check Identity Shield and start a new turn.";
    case "approval_required":
      return "Check the current content approval in Identity Shield. Export needs separate permission.";
    case "already_confirmed":
      return "This plan was already confirmed.";
    case "planner_unavailable":
      return "The live planner is not connected.";
    case "provider_unavailable":
      return "The provider is unavailable. Try a new request later.";
    case "invalid_plan":
      return "The plan did not pass safety checks.";
    case "timeout":
      return "The request timed out.";
    default:
      return "Could not complete the request. Refresh the conversation to check its status.";
  }
}

export function DirectorPanel({
  project,
  base,
  language,
  blocked,
  insert,
}: {
  project: Project;
  base: string | null;
  language: string;
  blocked: boolean;
  insert: (text: string) => void;
}) {
  const path = "/projects/" + project.id + "/messages";
  const [data, setData] = useState<Conversation>();
  const [prompt, setPrompt] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [refresh, setRefresh] = useState(0);
  const [pages, setPages] = useState(1);
  const retry = useRef<{ body: string; url: string; key: string } | null>(null);
  const log = useRef<HTMLDivElement>(null);
  const scroll = useRef(true);
  useEffect(() => {
    function refreshJobs() {
      setRefresh((x) => x + 1);
    }
    window.addEventListener("studio-rendered", refreshJobs);
    return () => window.removeEventListener("studio-rendered", refreshJobs);
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout>;
    let delay = 600;
    async function load() {
      try {
        const read = (url: string) =>
          privateApi<Conversation>(url, {
            signal: AbortSignal.any([
              controller.signal,
              AbortSignal.timeout(10000),
            ]),
          });
        const page = await read(path);
        for (let n = 1; n < pages && page.next_cursor; n++) {
          const older = await read(path + "?cursor=" + page.next_cursor);
          page.items.push(...older.items);
          page.next_cursor = older.next_cursor;
        }
        if (controller.signal.aborted) return;
        setData(page);
        const active = page.items.some((m) =>
          ["queued", "running"].includes(m.job.status),
        );
        if (active) {
          timer = setTimeout(load, delay);
          delay = Math.min(4000, delay * 1.5);
        }
      } catch {
        if (!controller.signal.aborted)
          setError("Could not load the conversation. Refresh to try again.");
      }
    }
    void load();
    return () => {
      controller.abort();
      clearTimeout(timer);
    };
  }, [path, refresh, pages]);

  useEffect(() => {
    if (scroll.current && log.current)
      log.current.scrollTop = log.current.scrollHeight;
  }, [data]);

  async function submit(proposal?: string) {
    const url = proposal ? path + "/" + proposal + "/execute" : path;
    const body = JSON.stringify(
      proposal
        ? { confirm: true }
        : { text: prompt.trim(), language, base_revision_id: base },
    );
    if (
      !retry.current ||
      retry.current.body !== body ||
      retry.current.url !== url
    )
      retry.current = { url, body, key: crypto.randomUUID() };
    setBusy(true);
    setError("");
    try {
      await privateApi<Job>(url, {
        method: "POST",
        headers: { "Idempotency-Key": retry.current.key },
        body,
      });
      window.dispatchEvent(new Event("studio-jobs"));
      retry.current = null;
      if (!proposal) setPrompt("");
      scroll.current = true;
    } catch (e) {
      setError(problem(e instanceof ApiError ? e.detail?.code : undefined));
    } finally {
      setRefresh((n) => n + 1);
      setBusy(false);
    }
  }

  async function cancel(id: string) {
    setBusy(true);
    setError("");
    try {
      await privateApi<Job>("/jobs/" + id + "/cancel", { method: "POST" });
    } catch {
      setError("Could not cancel. Check the latest job status.");
    } finally {
      setBusy(false);
      setRefresh((n) => n + 1);
    }
  }
  const enabled = data?.available && !busy && !blocked;
  return (
    <section
      className="mt-5 min-w-0 rounded-2xl border border-edge bg-panel p-4 sm:p-6"
      aria-label="Creative Director"
    >
      <div className="flex flex-wrap items-center gap-3">
        <Clapperboard className="text-accent" size={21} />
        <h2 className="text-xl">Creative Director</h2>
        {data?.fixture && (
          <span className="rounded-full bg-amber-300/10 px-3 py-1 text-xs font-semibold text-amber-200">
            DEV FIXTURE · No live AI
          </span>
        )}
        <button
          className="ml-auto p-2 text-mist"
          aria-label="Refresh conversation"
          onClick={() => {
            setError("");
            setRefresh((n) => n + 1);
          }}
        >
          <RefreshCw size={16} />
        </button>
      </div>
      {!data && !error && <p role="status">Loading conversation…</p>}
      {data && !data.available && (
        <p className="mt-3 text-sm text-mist">
          Live planning is unavailable. You can still edit text and review past
          conversations.
        </p>
      )}
      <div
        className="mt-4 max-h-96 space-y-4 overflow-auto pr-2"
        role="log"
        aria-label="Project conversation"
        ref={log}
        onScroll={(e) => {
          const el = e.currentTarget;
          scroll.current =
            el.scrollHeight - el.scrollTop - el.clientHeight < 40;
        }}
      >
        {data?.next_cursor && (
          <button
            className="text-sm text-accent"
            onClick={() => {
              scroll.current = false;
              setPages((n) => n + 1);
            }}
          >
            Earlier messages
          </button>
        )}
        {data?.available && !data.items.length && (
          <p className="text-sm text-mist">
            Describe your idea. Review the plan before running it.
          </p>
        )}
        {data?.items
          .slice()
          .reverse()
          .map((m) => {
            const active = ["running", "queued"].includes(m.job.status);
            const stale = base !== m.base_revision_id;
            return (
              <article
                key={m.id}
                className={
                  "w-fit max-w-full space-y-2 rounded-2xl px-4 py-3 text-sm sm:max-w-[85%] " +
                  (m.role === "user" ? "ml-auto bg-violet-400/15" : "bg-canvas")
                }
              >
                <div className="flex flex-wrap items-center gap-2 text-xs text-mist">
                  <strong className="text-accent">
                    {m.role === "user" ? "You" : "Director"}
                  </strong>
                  {m.fixture && (
                    <span className="text-amber-200">DEV FIXTURE</span>
                  )}
                  <time dateTime={m.created_at}>
                    {new Date(m.created_at).toLocaleTimeString(undefined, {
                      hour: "2-digit",
                      minute: "2-digit",
                    })}
                  </time>
                </div>
                <p dir="auto" className="whitespace-pre-wrap wrap-anywhere">
                  {m.text}
                </p>
                {m.role === "user" && (
                  <>
                    {active && (
                      <div className="flex flex-wrap items-center gap-3">
                        <span role="status">
                          {m.job.status} · {m.job.progress ?? 0}%
                        </span>
                        <button
                          className="text-accent"
                          disabled={busy}
                          onClick={() => cancel(m.job.id)}
                        >
                          Cancel job
                        </button>
                      </div>
                    )}
                    {m.job.status === "failed" && (
                      <p className="text-orange-200">
                        {problem(m.job.error?.code)}
                      </p>
                    )}
                    {m.job.status === "cancelled" && <p>Cancelled</p>}
                  </>
                )}
                {m.plan && (
                  <>
                    <ol className="list-inside list-decimal space-y-1 text-accent">
                      {m.plan.steps.map((s) => (
                        <li key={s.op}>{label(s)}</li>
                      ))}
                    </ol>
                    {m.execution_id ? (
                      <p className="text-xs text-mist">Plan confirmed</p>
                    ) : stale ? (
                      <p>Earlier version · request a new plan</p>
                    ) : m.plan.steps[0]?.op === "render" ? (
                      <Button
                        disabled={!enabled || m.fixture !== data.fixture}
                        onClick={() =>
                          window.dispatchEvent(
                            new CustomEvent("studio-render", {
                              detail: {
                                id: m.id,
                                format:
                                  m.plan?.steps[0]?.op === "render"
                                    ? m.plan.steps[0].format
                                    : "",
                              },
                            }),
                          )
                        }
                      >
                        Review output settings
                      </Button>
                    ) : (
                      <Button
                        disabled={!enabled || m.fixture !== data.fixture}
                        onClick={() => submit(m.id)}
                      >
                        Confirm and run
                      </Button>
                    )}
                  </>
                )}
                {m.draft && (
                  <>
                    <p
                      className="whitespace-pre-wrap rounded-xl border border-edge p-3 wrap-anywhere"
                      dir="auto"
                    >
                      {m.draft.body.text}
                    </p>
                    {stale ? (
                      <p>Earlier version · preview only</p>
                    ) : (
                      <Button
                        disabled={blocked || busy}
                        onClick={() => insert(m.draft!.body.text)}
                      >
                        Review in editor
                      </Button>
                    )}
                  </>
                )}
              </article>
            );
          })}
      </div>
      {error && (
        <p role="alert" className="my-3 text-sm text-orange-200">
          {error}
        </p>
      )}
      <form
        className="mt-4 flex items-end gap-2 rounded-xl border border-edge bg-canvas p-2"
        onSubmit={(e) => {
          e.preventDefault();
          if (enabled && prompt.trim()) void submit();
        }}
      >
        <textarea
          aria-label="Message Director"
          disabled={!data?.available || busy}
          className="min-w-0 flex-1 resize-y p-2 text-sm"
          rows={2}
          maxLength={4000}
          placeholder="What would you like to create?"
          value={prompt}
          onChange={(e) => setPrompt(e.target.value)}
        />
        <Button aria-label="Send message" disabled={!enabled || !prompt.trim()}>
          <ArrowUp size={17} />
        </Button>
      </form>
      <p className="mt-2 text-xs text-mist">
        {blocked
          ? "Save or discard edits before using a plan or suggestion."
          : "Suggestions stay separate until you review and save them."}
      </p>
    </section>
  );
}
