"use client";
import { useRouter } from "next/navigation";
import { useState, useEffect, useRef } from "react";
import { privateApi } from "@/lib/auth";
import { Button } from "@/components/ui/button";
import type { Project } from "@/types/platform";

type Cue = { start_ms: number; end_ms: number; text: string; language: string };
type Mix = {
  id: string;
  status: string;
  progress: number;
  error?: { code: string };
  result?: {
    warnings: string[];
    performance: {
      duration_ms: number;
      sync: string;
      offset_ms: number;
      transcript?: { text: string; cues: Cue[] };
    };
  };
};
type Props = {
  project: Project;
  tracks: { asset_id: string; role: string }[];
  aspect_ratio: string;
  enhance: boolean;
  offset_ms: number | null;
  original?: string;
};
const field =
  "rounded-lg border border-neutral-300 bg-white text-neutral-950 p-2 w-full";
export function MixReview({
  project,
  tracks,
  aspect_ratio,
  enhance,
  offset_ms,
  original,
}: Props) {
  const [start, trim] = useState(0),
    [end, cut] = useState(""),
    [language, lang] = useState(project.language),
    [speech, transcribe] = useState(false);
  const [job, set] = useState<Mix>(),
    [url, show] = useState(""),
    [issue, fail] = useState(""),
    [busy, wait] = useState(false);
  const [cues, change] = useState<Cue[]>([]),
    [time, seek] = useState(0),
    [transcript, correct] = useState("");
  const ref = useRef<HTMLVideoElement>(null);
  const [compare, switchTrack] = useState(false);
  const path = "/projects/" + project.id + "/performance";
  const body = JSON.stringify({
    parent_id: project.head_revision_id,
    tracks,
    aspect_ratio,
    enhance,
    offset_ms,
    start_ms: start,
    end_ms: end === "" ? null : Number(end),
    language,
    transcribe: speech,
  });
  const attempt = useRef({ body: "", key: "" });
  const [submitted, remember] = useState("");
  const router = useRouter();
  const running = job?.status === "queued" || job?.status === "running";
  const id = job?.id;
  const result = job?.result?.performance;
  useEffect(() => {
    if (!id) return;
    const c = new AbortController();
    let timer: ReturnType<typeof setTimeout>,
      src = "";
    async function poll() {
      try {
        const row = await privateApi<Mix>("/jobs/" + id, { signal: c.signal });
        if (c.signal.aborted) return;
        set(row);
        if (["queued", "running"].includes(row.status)) {
          timer = setTimeout(poll, 1200);
          return;
        }
        attempt.current.key = "";
        if (row.status !== "succeeded") {
          fail(
            row.error?.code === "manual_offset_required"
              ? "Low sync confidence. Set a manual offset and retry."
              : (row.error?.code ?? row.status),
          );
          return;
        }
        const blob = await privateApi<Blob>(
          path + "/" + id + "/preview",
          { signal: c.signal },
          true,
        );
        if (c.signal.aborted) return;
        src = URL.createObjectURL(blob);
        show(src);
        const draft = row.result?.performance.transcript;
        change(draft?.cues ?? []);
        correct(draft?.text ?? "");
      } catch {
        if (!c.signal.aborted) {
          fail(
            "Unable to refresh the private preview. Check your session and retry.",
          );
          set(undefined);
        }
      }
    }
    void poll();
    return () => {
      c.abort();
      clearTimeout(timer);
      if (src) URL.revokeObjectURL(src);
    };
  }, [id, path]);
  async function submit() {
    remember(body);
    wait(true);
    fail("");
    show("");
    switchTrack(false);
    if (attempt.current.body !== body || !attempt.current.key)
      attempt.current = { body, key: crypto.randomUUID() };
    try {
      set(
        await privateApi<Mix>(path, {
          method: "POST",
          headers: { "Idempotency-Key": attempt.current.key },
          body,
        }),
      );
    } catch {
      fail(
        "Check trim, uploads and the latest project revision before retrying.",
      );
    } finally {
      wait(false);
    }
  }
  const invalid = cues.some(
    (q, i) =>
      !q.text.trim() ||
      q.start_ms < 0 ||
      q.end_ms <= q.start_ms ||
      q.end_ms > (result?.duration_ms ?? 0) ||
      q.start_ms < (cues[i - 1]?.end_ms ?? 0),
  );
  async function save() {
    wait(true);
    try {
      await privateApi(path + "/" + id + "/review", {
        method: "POST",
        body: JSON.stringify({ captions: cues, confirm: true }),
      });
      router.push("/projects/" + project.id + "/studio");
    } catch {
      fail("Check caption timing or reload if another revision was saved.");
      wait(false);
    }
  }
  return (
    <section className="space-y-4 rounded-3xl bg-white p-6 text-neutral-900">
      <h2 className="font-semibold">4. Process and review your mix</h2>
      <div className="grid gap-3 sm:grid-cols-3">
        <label>
          Start (ms)
          <input
            className={field}
            type="number"
            min={0}
            value={start}
            onChange={(e) => trim(+e.target.value)}
          />
        </label>
        <label>
          End (ms)
          <input
            className={field}
            type="number"
            placeholder="Full length"
            value={end}
            onChange={(e) => cut(e.target.value)}
          />
        </label>
        <label>
          Language tag
          <input
            className={field}
            value={language}
            onChange={(e) => lang(e.target.value)}
          />
        </label>
      </div>
      <label className="block">
        <input
          type="checkbox"
          checked={speech}
          onChange={(e) => transcribe(e.target.checked)}
        />{" "}
        Send the processed speech to Sarvam for captions (up to 30 seconds)
      </label>
      <Button disabled={busy || running || !tracks.length} onClick={submit}>
        {issue ? "Retry processing" : "Process preview"}
      </Button>
      {running && (
        <div role="status">
          {job.status} · {job.progress ?? 0}%{" "}
          <Button
            onClick={() =>
              privateApi<Mix>("/jobs/" + id + "/cancel", { method: "POST" })
                .then(set)
                .catch(() => fail("Refresh to check cancellation."))
            }
          >
            Cancel
          </Button>
        </div>
      )}
      {issue && <p role="alert">{issue}</p>}
      {url && result && (
        <>
          <p>
            Sync · {result.sync} · {result.offset_ms} ms · Duration{" "}
            {result.duration_ms} ms
          </p>
          <p>{job?.result?.warnings.join(" · ")}</p>
          {original && (
            <Button onClick={() => switchTrack(!compare)}>
              {compare ? "Listen to processed mix" : "Compare original track"}
            </Button>
          )}
          <video
            ref={ref}
            controls
            playsInline
            className="max-h-96 w-full rounded-xl bg-black"
            src={compare ? original : url}
            onTimeUpdate={(e) =>
              seek(Math.round(e.currentTarget.currentTime * 1000))
            }
          />
          <p className="min-h-10 rounded-xl bg-black p-2 text-center text-white">
            {!compare &&
              cues.find((q) => time >= q.start_ms && time < q.end_ms)?.text}
          </p>
          <h3>Reviewed captions · milliseconds</h3>
          {transcript && (
            <label>
              Correct transcript, then use the cue fields for rendering
              <textarea
                className={field}
                value={transcript}
                onChange={(e) => correct(e.target.value)}
              />
            </label>
          )}
          {cues.map((cue, i) => (
            <div key={i} className="grid gap-2 sm:grid-cols-[1fr_1fr_3fr_auto]">
              {(["start_ms", "end_ms", "text"] as const).map((k) => (
                <label key={k}>
                  {k}
                  <input
                    className={field}
                    type={k === "text" ? "text" : "number"}
                    value={cue[k]}
                    onChange={(e) =>
                      change(
                        cues.map((q, n) =>
                          i === n
                            ? {
                                ...q,
                                [k]:
                                  k === "text"
                                    ? e.target.value
                                    : +e.target.value,
                              }
                            : q,
                        ),
                      )
                    }
                  />
                </label>
              ))}
              <button onClick={() => change(cues.filter((_, n) => n !== i))}>
                Delete cue {i + 1}
              </button>
            </div>
          ))}
          <Button
            onClick={() =>
              change([
                ...cues,
                {
                  start_ms: time,
                  end_ms: time,
                  text: cues.length ? "" : transcript,
                  language,
                },
              ])
            }
          >
            Add cue at playhead
          </Button>
          {invalid && (
            <p role="alert">
              Enter non-empty, ordered, non-overlapping cues within the preview
              duration.
            </p>
          )}
          {submitted !== body && (
            <p>Settings changed. Process a fresh preview.</p>
          )}
          <p>
            Save the reviewed mix and captions. Complete privacy review and
            content approval in Studio, then render and approve the exact MP4
            before downloading.
          </p>
          <Button
            disabled={busy || invalid || compare || submitted !== body}
            onClick={save}
          >
            Save reviewed mix to Studio
          </Button>
        </>
      )}
    </section>
  );
}
