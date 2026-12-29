import type { Asset, Job, Page, Project } from "../../types/platform";

type Request = <T>(path: string, options?: RequestInit) => Promise<T>;
type SpeechJob = Omit<Job, "operation"> & {
  operation: "inspect" | "transcribe";
  result?: { message_ids?: string[] };
};
type Message = { id: string; role: "user" | "assistant"; text: string };
const uuid = /^[a-f\d]{8}-(?:[a-f\d]{4}-){3}[a-f\d]{12}$/i;
function check(ok: unknown): asserts ok {
  if (!ok) throw new Error("invalid_response");
}

export const languages = {
  en: "English",
  hi: "हिन्दी",
  kn: "ಕನ್ನಡ",
  ta: "தமிழ்",
  te: "తెలుగు",
  ml: "മലയാളം",
  mr: "मराठी",
  bn: "বাংলা",
  gu: "ગુજરાતી",
  pa: "ਪੰਜਾਬੀ",
  ur: "اردو",
  or: "ଓଡ଼ିଆ",
  as: "অসমীয়া",
  brx: "Bodo",
  doi: "Dogri",
  kok: "Konkani",
  ks: "Kashmiri",
  mai: "Maithili",
  mni: "Manipuri",
  ne: "नेपाली",
  sa: "Sanskrit",
  sat: "Santali",
  sd: "Sindhi",
};

export function wait(ms: number, signal: AbortSignal) {
  return new Promise<void>((resolve, reject) => {
    signal.throwIfAborted();
    const abort = () => {
      clearTimeout(timer);
      reject(signal.reason);
    };
    const timer = setTimeout(() => {
      signal.removeEventListener("abort", abort);
      resolve();
    }, ms);
    signal.addEventListener("abort", abort, { once: true });
  });
}

// Retain only IDs in memory across retries for this recording and language.
export function transcription(api: Request, clip: Blob, language: string) {
  let project: string | undefined,
    asset: string | undefined,
    ready = false;
  let current: SpeechJob | undefined;
  let key = crypto.randomUUID();
  const post = (data: unknown) => ({
    method: "POST",
    body: JSON.stringify(data),
  });
  function validate(job: SpeechJob, operation: SpeechJob["operation"]) {
    check(
      job.project_id === project &&
        job.operation === operation &&
        uuid.test(job.id),
    );
    check(!current || current.id === job.id);
    check(
      ["queued", "running", "failed", "cancelled", "succeeded"].includes(
        job.status,
      ),
    );
    return job;
  }
  async function cancel() {
    if (current && ["queued", "running"].includes(current.status)) {
      const job = validate(
        await api<SpeechJob>("/jobs/" + current.id + "/cancel", {
          method: "POST",
        }),
        current.operation,
      );
      check(job.status === "cancelled");
      current = undefined;
      key = crypto.randomUUID();
    }
  }
  async function processClip(
    signal: AbortSignal,
    progress: (label: string) => void,
  ) {
    const ensureActive = () => signal.throwIfAborted();
    async function job(
      operation: SpeechJob["operation"],
      path: string,
      body: unknown,
    ) {
      ensureActive();
      current = validate(
        await api<SpeechJob>(
          current ? "/jobs/" + current.id : path,
          current
            ? {}
            : {
                ...post(body),
                headers: { "Idempotency-Key": key },
              },
        ),
        operation,
      );
      let delay = 400;
      while (current.status === "queued" || current.status === "running") {
        await wait(delay, signal);
        ensureActive();
        current = validate(
          await api<SpeechJob>("/jobs/" + current.id),
          operation,
        );
        delay = Math.min(3000, delay * 1.5);
      }
      const done = current;
      if (done.status !== "succeeded") {
        current = undefined;
        key = crypto.randomUUID();
        throw new Error(
          done.status === "cancelled"
            ? "cancelled"
            : (done.error?.code ?? "failed"),
        );
      }
      ensureActive();
      return done;
    }
    ensureActive();
    if (!project) {
      progress("Creating a private project…");
      const created = await api<Project>(
        "/projects",
        post({ title: "Voice note", mode: "express", language }),
      );
      check(created.mode === "express" && uuid.test(created.id));
      project = created.id;
    }
    const base = "/projects/" + project;
    ensureActive();
    if (!asset) {
      progress("Uploading recording…");
      const data = new FormData();
      data.append(
        "file",
        clip,
        clip.type === "audio/mp4"
          ? "voice.m4a"
          : clip.type === "audio/ogg"
            ? "voice.ogg"
            : "voice.webm",
      );
      const upload = await api<Asset>(base + "/assets", {
        method: "POST",
        body: data,
      });
      check(
        upload.project_id === project &&
          uuid.test(upload.id) &&
          upload.kind === "original",
      );
      if (upload.state === "rejected") throw new Error("unsupported_media");
      check(upload.state === "ready" || upload.state === "pending");
      ready = upload.state === "ready";
      asset = upload.id;
    }
    if (!ready) {
      progress("Checking audio…");
      await job("inspect", base + "/jobs", {
        operation: "inspect",
        asset_id: asset,
      });
      ready = true;
      current = undefined;
      key = crypto.randomUUID();
    }
    progress("Transcribing…");
    const done = await job("transcribe", base + "/transcripts", {
      asset_id: asset,
      language,
    });
    const transcript = (done.result as { transcript?: string })?.transcript;
    if (transcript?.trim()) return transcript;
    const ids = done.result?.message_ids;
    check(Array.isArray(ids) && ids.length === 1 && uuid.test(ids[0]));
    const page = await api<Page<Message>>(base + "/messages?limit=100");
    ensureActive();
    const match = page.items.find((m) => m.id === ids[0]);
    check(
      match?.role === "user" &&
        typeof match.text === "string" &&
        match.text.trim(),
    );
    return match.text;
  }
  async function run(signal: AbortSignal, progress: (label: string) => void) {
    try {
      return await processClip(signal, progress);
    } catch (error) {
      // A request can return a job ID after Cancel. Wait for it before cancelling.
      if (signal.aborted) {
        try {
          await cancel();
        } catch {
          throw new Error("cancel_failed");
        }
      }
      throw error;
    }
  }
  return { run, projectId: () => project };
}
