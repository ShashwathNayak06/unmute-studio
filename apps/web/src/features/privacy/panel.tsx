import { useState, useEffect } from "react";
import { ShieldCheck } from "lucide-react";
import { Button } from "@/components/ui/button";
import { privateApi } from "@/lib/auth";
import { ApiError } from "@/lib/api";
import type { Revision } from "@/types/platform";

const categories = [
  "name",
  "email",
  "handle",
  "url",
  "phone",
  "address",
  "government_id",
  "financial",
  "birth_date",
];
type Settings = { enabled: boolean; identity: string; categories: string[] };
type Finding = {
  id: string;
  category: string;
  suggestion: string;
  start: number;
  end: number;
  confidence: string;
};
type Choice = {
  choice: "accept" | "reject" | "custom" | "unresolved";
  replacement?: string;
};
type State = {
  revision_id: string | null;
  version: number;
  settings: Settings;
  review_id: string | null;
  findings: Finding[];
  reviewed: boolean;
  approval_id: string | null;
  approved_at: string | null;
  stale: boolean;
  revision: Revision | null;
};
type Props = {
  project: string;
  head?: Revision;
  blocked: boolean;
  lock: (busy: boolean) => void;
  apply: (row: Revision) => void;
};
const box = "rounded-xl border border-edge bg-panel p-4 min-w-0";
const option = "rounded-lg border border-edge bg-panel px-3 py-2 max-w-full";
export function Shield({ project, head, blocked, lock, apply }: Props) {
  const path = "/projects/" + project + "/privacy";
  const [state, setState] = useState<State>();
  const [prefs, setPrefs] = useState<Settings>();
  const [choices, choose] = useState<Record<string, Choice>>({});
  const [ack, acknowledge] = useState(false);
  const [error, fail] = useState("");
  const [busy, wait] = useState(false);
  const [attempt, retry] = useState(0);
  const id = head?.id ?? null;
  useEffect(() => {
    const controller = new AbortController();
    privateApi<State>(path, {
      signal: AbortSignal.any([controller.signal, AbortSignal.timeout(10000)]),
    })
      .then((s) => {
        if (controller.signal.aborted) return;
        setState(s);
        setPrefs(s.settings);
        fail("");
        choose({});
        acknowledge(false);
      })
      .catch(() => {
        if (!controller.signal.aborted)
          fail("Could not load privacy settings.");
      });
    return () => controller.abort();
  }, [path, attempt]);
  if (!state || !prefs)
    return (
      <div role="status">
        {error || "Loading Identity Shield…"}{" "}
        {error && (
          <Button onClick={() => retry((x) => x + 1)}>Retry privacy</Button>
        )}
      </div>
    );
  if (state.revision_id !== id)
    return (
      <p role="alert">
        This review is stale. Keep a copy of any edits and reload Studio to
        review the latest version.
      </p>
    );
  const changed = JSON.stringify(prefs) !== JSON.stringify(state.settings);
  const text = head?.draft?.body.text ?? "";
  const chars = Array.from(text);
  const decisions = state.findings.map((f) => ({
    id: f.id,
    ...(choices[f.id] ?? { choice: "unresolved" }),
  }));
  const unresolved =
    !prefs.enabled ||
    !prefs.categories.length ||
    decisions.some((d) => d.choice === "unresolved");
  let cursor = 0,
    preview = "";
  for (const f of state.findings) {
    const d = choices[f.id];
    preview +=
      chars.slice(cursor, f.start).join("") +
      (d?.choice === "accept"
        ? f.suggestion
        : d?.choice === "custom"
          ? (d.replacement ?? "")
          : chars.slice(f.start, f.end).join(""));
    cursor = f.end;
  }
  preview += chars.slice(cursor).join("");
  async function send(action: string, extra: object = {}) {
    if (!state || busy || blocked) return;
    fail("");
    wait(true);
    lock(true);
    try {
      const s = await privateApi<State>(path, {
        method: "POST",
        body: JSON.stringify({
          action,
          revision_id: id,
          version: state.version,
          ...extra,
        }),
      });
      window.dispatchEvent(new Event("studio-jobs"));
      if (s.revision) apply(s.revision);
      setState(s);
      setPrefs(s.settings);
      choose({});
      acknowledge(false);
    } catch (e) {
      fail(
        e instanceof ApiError && e.status === 409
          ? "Review or approval changed. Refresh privacy before continuing."
          : e instanceof ApiError && e.status === 422
            ? "Check replacement text and draft length. Scans support up to 500 findings."
            : "Could not update privacy. Refresh to verify the saved state.",
      );
    } finally {
      wait(false);
      lock(false);
    }
  }
  const pending = state.review_id && !state.reviewed;
  return (
    <section aria-label="Identity Shield" className={box + " space-y-4 sm:p-6"}>
      <header className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="flex items-center gap-2 text-lg font-semibold">
          <ShieldCheck className="text-violet-300" />
          Identity Shield
        </h2>
        <span
          role="status"
          className="rounded-full bg-violet-400/10 px-3 py-1 text-sm text-violet-200"
        >
          {busy
            ? "Updating…"
            : blocked
              ? "Saved version only"
              : state.approved_at
                ? "Content approved · v" + head?.version
                : state.reviewed
                  ? "Draft · reviewed"
                  : pending
                    ? "Draft · review pending"
                    : "Draft · review required"}
        </span>
      </header>
      <p className="text-sm text-mist">
        Check the saved text for identifying details. Scans can miss information
        and cannot guarantee anonymity. Original recordings stay unchanged.
      </p>
      {state.stale && (
        <p className="text-amber-200">
          An earlier approval is no longer valid.
        </p>
      )}
      {blocked && !busy && (
        <p>Resolve or save your edits before reviewing this version.</p>
      )}
      {error && (
        <p role="alert">
          {error}{" "}
          <Button onClick={() => retry((x) => x + 1)}>Refresh privacy</Button>
        </p>
      )}
      <fieldset disabled={blocked || busy} className="min-w-0 space-y-4">
        <details className={box}>
          <summary className="cursor-pointer">
            Privacy settings · {state.settings.enabled ? "On" : "Off"} ·{" "}
            {state.settings.identity}
          </summary>
          <div className="mt-4 flex flex-wrap items-center gap-5">
            <label>
              <input
                type="checkbox"
                checked={prefs.enabled}
                onChange={(e) =>
                  setPrefs({ ...prefs, enabled: e.target.checked })
                }
              />{" "}
              Enable Identity Shield
            </label>
            <label>
              Identity{" "}
              <select
                className={option}
                value={prefs.identity}
                onChange={(e) =>
                  setPrefs({ ...prefs, identity: e.target.value })
                }
              >
                <option value="anonymous">Anonymous</option>
                <option value="pseudonymous">Pseudonymous</option>
                <option value="personal">Personal</option>
              </select>
            </label>
          </div>
          <fieldset
            className="my-4 grid grid-cols-2 gap-3 sm:grid-cols-3"
            disabled={!prefs.enabled}
          >
            <legend className="mb-2 text-sm text-mist">
              Look for these details
            </legend>
            {categories.map((c) => (
              <label key={c} className="text-sm">
                <input
                  type="checkbox"
                  checked={prefs.categories.includes(c)}
                  onChange={(e) =>
                    setPrefs({
                      ...prefs,
                      categories: e.target.checked
                        ? [...prefs.categories, c]
                        : prefs.categories.filter((x) => x !== c),
                    })
                  }
                />{" "}
                {c.replace("_", " ")}
              </label>
            ))}
          </fieldset>
          <Button
            disabled={!changed}
            onClick={() => send("configure", { settings: prefs })}
          >
            Save privacy settings
          </Button>
        </details>
        {changed ? (
          <p>
            Saving preferences invalidates the current review and approval. Save
            or undo the changes to continue.
          </p>
        ) : !text ? (
          <p>Save a draft to review its privacy.</p>
        ) : state.approval_id ? (
          <Button
            className="secondary"
            onClick={() => send("revoke", { approval_id: state.approval_id })}
          >
            Revoke content approval
          </Button>
        ) : (
          <>
            {!pending && (
              <Button className="secondary" onClick={() => send("scan")}>
                {!prefs.enabled || !prefs.categories.length
                  ? "Start manual review"
                  : state.reviewed
                    ? "Scan again"
                    : "Scan for personal details"}
              </Button>
            )}
            {pending && (
              <>
                <h3>
                  {state.findings.length} potential identifiers · v
                  {head?.version}
                </h3>
                {state.findings.map((f, i) => {
                  const d = decisions[i];
                  return (
                    <div key={f.id} className={box + " space-y-3"}>
                      <h4 className="font-medium">
                        {i + 1}. {f.category.replace("_", " ")} · {f.confidence}{" "}
                        confidence
                      </h4>
                      <p dir="auto" className="whitespace-pre-wrap break-all">
                        {chars
                          .slice(Math.max(0, f.start - 25), f.start)
                          .join("")}
                        <mark className="bg-violet-400/25 text-violet-100">
                          {chars.slice(f.start, f.end).join("")}
                        </mark>
                        {chars.slice(f.end, f.end + 25).join("")}
                      </p>
                      <label className="block">
                        Decision{" "}
                        <select
                          className={option}
                          value={d.choice}
                          onChange={(e) =>
                            choose({
                              ...choices,
                              [f.id]: {
                                choice: e.target.value as Choice["choice"],
                              },
                            })
                          }
                        >
                          <option value="unresolved">Unresolved</option>
                          <option value="accept">
                            Accept · {f.suggestion}
                          </option>
                          <option value="reject">Reject · keep original</option>
                          <option value="custom">Custom replacement</option>
                        </select>
                      </label>
                      {d.choice === "custom" && (
                        <label>
                          Replacement{" "}
                          <input
                            className={option}
                            maxLength={200}
                            value={d.replacement ?? ""}
                            onChange={(e) =>
                              choose({
                                ...choices,
                                [f.id]: {
                                  choice: "custom",
                                  replacement: e.target.value,
                                },
                              })
                            }
                          />
                        </label>
                      )}
                    </div>
                  );
                })}
                <div className="grid gap-3 md:grid-cols-2">
                  {[text, preview].map((value, i) => (
                    <div key={i} className={box}>
                      <h4 className="mb-2 text-mist">
                        {i ? "Redaction preview" : "Saved text"}
                      </h4>
                      <p
                        dir="auto"
                        className="max-h-60 overflow-auto whitespace-pre-wrap break-words"
                      >
                        {value}
                      </p>
                    </div>
                  ))}
                </div>
                {unresolved && (
                  <label className="block">
                    <input
                      type="checkbox"
                      checked={ack}
                      onChange={(e) => acknowledge(e.target.checked)}
                    />{" "}
                    I reviewed the text and accept the risk of any unresolved or
                    unchecked details.
                  </label>
                )}
                <Button
                  disabled={
                    (unresolved && !ack) ||
                    decisions.some(
                      (d) => d.choice === "custom" && !d.replacement?.trim(),
                    )
                  }
                  onClick={() =>
                    send("review", {
                      review_id: state.review_id,
                      decisions,
                      acknowledge: unresolved && ack,
                    })
                  }
                >
                  {text === preview
                    ? "Complete review"
                    : "Save redacted revision"}
                </Button>
              </>
            )}
            {state.reviewed && (
              <Button
                onClick={() =>
                  send("approve", { review_id: state.review_id, confirm: true })
                }
              >
                Approve content · v{head?.version}
              </Button>
            )}
          </>
        )}
      </fieldset>
      <p className="text-sm text-mist">
        Content approval allows use of this revision for translation or
        narration. Each verified output will require separate permission.
      </p>
    </section>
  );
}
