import { Exports } from "./exports";
import { Shield } from "@/features/privacy/panel";
import { DirectorPanel } from "@/features/director/panel";
import { useEffect, useState } from "react";
import { History, PenLine, RotateCcw, Save, Trash2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { privateApi } from "@/lib/auth";
import { ApiError } from "@/lib/api";
import type { Page, Project, Revision, RevisionInput } from "@/types/platform";

type HistoryPage = Page<Revision>;
function content(row?: Revision) {
  return row?.draft?.body.text ?? "";
}

export function RevisionEditor({ project }: { project: Project }) {
  const path = "/projects/" + project.id + "/revisions";
  const [history, setHistory] = useState<HistoryPage>();
  const [text, setText] = useState("");
  const [preview, setPreview] = useState<Revision>();
  const [conflict, setConflict] = useState<HistoryPage>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [attempt, retry] = useState(0);
  const head = history?.items[0];
  const dirty = text !== content(head);
  const count = Array.from(text).length;
  const valid = !!text.trim() && count <= 20000 && !text.includes("\0");

  useEffect(() => {
    const controller = new AbortController();
    privateApi<HistoryPage>(path, {
      signal: AbortSignal.any([controller.signal, AbortSignal.timeout(12000)]),
    })
      .then((page) => {
        if (controller.signal.aborted) return;
        setHistory(page);
        setText(content(page.items[0]));
      })
      .catch(() => {
        if (!controller.signal.aborted)
          setError("Could not load your revisions.");
      });
    return () => controller.abort();
  }, [path, attempt]);

  useEffect(() => {
    if (!dirty && !busy) return;
    function warn(e: BeforeUnloadEvent) {
      e.preventDefault();
      e.returnValue = true;
    }
    function leave(e: MouseEvent) {
      const link = e.target instanceof Element && e.target.closest("a[href]");
      if (!link || e.ctrlKey || e.metaKey || e.shiftKey) return;
      if (!window.confirm("Leave this project? Unsaved changes may be lost.")) {
        e.preventDefault();
        e.stopPropagation();
      }
    }
    window.addEventListener("beforeunload", warn);
    document.addEventListener("click", leave, true);
    return () => {
      window.removeEventListener("beforeunload", warn);
      document.removeEventListener("click", leave, true);
    };
  }, [dirty, busy]);

  if (!history)
    return (
      <div className="empty" role="status">
        {error || "Loading revisions…"}
        {error && (
          <Button
            onClick={() => {
              setError("");
              retry((x) => x + 1);
            }}
          >
            Retry history
          </Button>
        )}
      </div>
    );

  async function older() {
    if (!history?.next_cursor) return;
    setBusy(true);
    setError("");
    try {
      const more = await privateApi<HistoryPage>(
        path + "?cursor=" + history.next_cursor,
      );
      setHistory({ ...more, items: [...history.items, ...more.items] });
    } catch {
      setError("Could not load older versions. Try again.");
    } finally {
      setBusy(false);
    }
  }

  async function write(action: "save" | "restore" | "delete") {
    if (!history || busy || conflict) return;
    if (
      action === "delete" &&
      !window.confirm(
        "Clear the current draft? Saved versions will remain in history.",
      )
    )
      return;
    const parent_id = head?.id ?? null;
    const input: RevisionInput = {
      parent_id,
      draft: {
        format:
          head?.draft?.format === "performance"
            ? "post"
            : (head?.draft?.format ?? "post"),
        language: head?.draft?.language ?? project.language,
        body: { text },
        asset_ids: [],
      },
    };
    setBusy(true);
    setError("");
    try {
      const row = await privateApi<Revision>(
        action === "delete"
          ? path + "/" + parent_id
          : action === "restore"
            ? path + "/" + preview?.id + "/restore"
            : path,
        action === "delete"
          ? { method: "DELETE" }
          : {
              method: "POST",
              body: JSON.stringify(action === "save" ? input : { parent_id }),
            },
      );
      setHistory({ ...history, items: [row, ...history.items] });
      setText(content(row));
      setPreview(undefined);
    } catch (e) {
      if (e instanceof ApiError && e.detail?.code === "stale_revision") {
        try {
          const latest = await privateApi<HistoryPage>(path);
          setConflict(latest);
          setPreview(undefined);
        } catch {
          setError(
            "A newer version exists. Retry to compare it with your text.",
          );
        }
      } else
        setError(
          "Could not confirm this change. Your text is still here. Check your connection and retry.",
        );
    } finally {
      setBusy(false);
    }
  }

  function resolve(keep: boolean) {
    if (!conflict) return;
    setHistory(conflict);
    if (!keep) setText(content(conflict.items[0]));
    setConflict(undefined);
    setError("");
  }

  const canSave = valid && dirty && !busy && !conflict;
  const latest = conflict?.items[0];
  return (
    <section
      aria-label="Content Studio"
      className="grid min-w-0 gap-4 lg:grid-cols-[minmax(0,1fr)_17rem]"
    >
      <div className="min-w-0 overflow-hidden rounded-2xl border border-edge bg-panel">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-edge p-5">
          <h2 className="flex items-center gap-2 text-lg">
            <PenLine size={18} className="text-accent" />
            Text draft
          </h2>
          <span role="status" className="text-sm text-accent">
            {busy
              ? "Working…"
              : dirty
                ? "Unsaved changes"
                : head
                  ? "Saved · v" + head.version
                  : "New draft"}
          </span>
        </div>
        {error && (
          <p role="alert" className="p-4 text-sm text-orange-200">
            {error}
          </p>
        )}
        {conflict && (
          <div className="border-b border-edge bg-violet-400/10 p-5 text-sm">
            <h3 role="alert">A newer version was saved</h3>
            <p className="muted mt-2">
              Compare version {latest?.version} with your editor below. Keeping
              your text requires another save.
            </p>
            <p
              dir="auto"
              className="my-4 max-h-52 overflow-auto whitespace-pre-wrap rounded-xl bg-canvas p-4 wrap-anywhere"
            >
              {content(latest) || "Draft cleared"}
            </p>
            <div className="flex flex-wrap gap-2">
              <Button onClick={() => resolve(true)}>Keep my text</Button>
              <Button className="secondary" onClick={() => resolve(false)}>
                Use latest
              </Button>
            </div>
          </div>
        )}
        <textarea
          id="studio-text"
          aria-label="Draft text"
          dir="auto"
          value={text}
          readOnly={busy}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => {
            if ((e.metaKey || e.ctrlKey) && e.key === "s") {
              e.preventDefault();
              if (canSave) void write("save");
            }
          }}
          placeholder="Write your first line here…"
          className="block min-h-80 w-full resize-y bg-transparent p-6 text-lg leading-8 outline-offset-[-4px] placeholder:text-mist sm:p-8"
        />
        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-edge p-4">
          <div className="text-xs text-mist">
            {head?.draft?.language ?? project.language} ·{" "}
            {count.toLocaleString()} / 20,000
            {dirty && !valid && (
              <p role="alert" className="mt-1 text-orange-200">
                Enter 1–20,000 characters with visible text.
              </p>
            )}
          </div>
          <div className="flex flex-wrap gap-2">
            {dirty && !conflict && (
              <Button
                className="secondary"
                disabled={busy}
                onClick={() => {
                  setText(content(head));
                  setError("");
                }}
              >
                Discard edits
              </Button>
            )}
            {!dirty && head?.draft && !conflict && (
              <Button
                className="secondary"
                disabled={busy}
                aria-label="Clear draft"
                title="Clear draft"
                onClick={() => write("delete")}
              >
                <Trash2 size={16} />
              </Button>
            )}
            <Button disabled={!canSave} onClick={() => write("save")}>
              <Save size={16} />
              Save revision
            </Button>
          </div>
        </div>
      </div>
      <aside
        className="min-w-0 rounded-2xl border border-edge bg-panel p-4"
        aria-label="Version history"
      >
        <h2 className="mb-4 flex items-center gap-2 text-base">
          <History size={17} className="text-accent" />
          Revision history
        </h2>
        {!head && (
          <p className="text-sm leading-6 text-mist">
            Save your first revision to start a history.
          </p>
        )}
        {preview && (
          <div className="mb-4 rounded-xl bg-canvas p-3 text-sm">
            <div className="flex items-center justify-between text-accent">
              <span>Preview v{preview.version}</span>
              <button onClick={() => setPreview(undefined)}>Close</button>
            </div>
            <p
              dir="auto"
              className="my-3 max-h-60 overflow-auto whitespace-pre-wrap wrap-anywhere"
            >
              {content(preview) || "Draft cleared"}
            </p>
            {preview.draft && preview.id !== head?.id && (
              <>
                {dirty && (
                  <p className="mb-2 text-mist">
                    Save or discard your edits before restoring.
                  </p>
                )}
                <Button
                  disabled={dirty || busy || !!conflict}
                  onClick={() => write("restore")}
                >
                  <RotateCcw size={15} />
                  Restore as new
                </Button>
              </>
            )}
          </div>
        )}
        <div className="max-h-96 space-y-1 overflow-auto">
          {history.items.map((row) => (
            <button
              key={row.id}
              aria-label={"Preview version " + row.version}
              aria-pressed={preview?.id === row.id}
              disabled={busy || !!conflict}
              onClick={() => setPreview(row)}
              className="block w-full min-w-0 rounded-xl p-3 text-left text-sm hover:bg-white/5 aria-pressed:bg-violet-400/15"
            >
              <span className="flex justify-between font-medium">
                Version {row.version}
                <span className="text-xs text-accent">
                  {row.id === head?.id
                    ? "Current"
                    : row.restored_from_id
                      ? "Restored"
                      : ""}
                </span>
              </span>
              <span className="my-1 block truncate text-mist">
                {content(row) || "Draft cleared"}
              </span>
              <time className="text-xs text-mist" dateTime={row.created_at}>
                {new Date(row.created_at).toLocaleString(undefined, {
                  dateStyle: "medium",
                  timeStyle: "short",
                })}
              </time>
            </button>
          ))}
          {history.next_cursor && (
            <Button
              className="secondary"
              disabled={busy || !!conflict}
              onClick={older}
            >
              Older versions
            </Button>
          )}
        </div>
      </aside>
      <div className="min-w-0 lg:col-span-2">
        <Shield
          key={project.id + ":" + head?.id}
          project={project.id}
          head={head}
          blocked={busy || dirty || !!conflict}
          lock={setBusy}
          apply={(row) => {
            setHistory({ ...history, items: [row, ...history.items] });
            setText(content(row));
            setPreview(undefined);
          }}
        />
      </div>
      <div className="min-w-0 lg:col-span-2">
        <Exports
          key={project.id + ":" + head?.id}
          project={project.id}
          head={head}
          blocked={busy || dirty || !!conflict}
        />
      </div>
      <div className="min-w-0 lg:col-span-2">
        <DirectorPanel
          project={project}
          base={head?.id ?? null}
          language={head?.draft?.language ?? project.language}
          blocked={busy || dirty || !!conflict}
          insert={(value) => {
            if (busy || dirty || conflict) return;
            setPreview(undefined);
            setText(value);
            document.getElementById("studio-text")?.focus();
          }}
        />
      </div>
    </section>
  );
}
