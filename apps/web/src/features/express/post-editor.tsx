"use client";
import { useEffect, useId, useRef, useState } from "react";
import {
  AlertTriangle,
  FilePenLine,
  LoaderCircle,
  RefreshCw,
  Save,
  Sparkles,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { privateApi } from "@/lib/auth";
import { ApiError } from "@/lib/api";
import {
  preview as profileFixture,
  type profileClient,
} from "../personality/client";
import {
  draftSession,
  type Revision,
  type Format,
  type ReviewedIdea,
} from "./drafts";
import { warnings } from "./authenticity";
import { wait } from "./transcription";
import { CarouselPreview } from "./carousel-preview";
import { ExportPanel } from "./export-panel";

const fixture =
  process.env.NODE_ENV === "development" &&
  process.env.NEXT_PUBLIC_EXPRESS_FIXTURES !== "off";
const secondary =
  "bg-white text-violet-900 ring-1 ring-violet-200 hover:bg-violet-50";
type Props = {
  format: Format;
  idea?: ReviewedIdea;
  sourceProject?: string;
  source: string;
  language: string;
  reviewed: boolean;
  sample: boolean;
  profiles: ReturnType<typeof profileClient>;
};
type Action = "generate" | "save" | "reload";
function failure(error: unknown) {
  if (error instanceof ApiError) {
    if (error.status === 401)
      return "Sign in before drafting. Keep this tab open to preserve your words.";
    if (error.status === 403 || error.status === 404)
      return "The project or draft service is unavailable.";
    if (error.status === 429)
      return "Please wait before requesting another draft.";
  }
  if (error instanceof Error) {
    switch (error.message) {
      case "provider_timeout":
        return "The writer timed out. Check your latest revision before retrying.";
      case "language_mismatch":
        return "The draft lost part of your original language mix. Your source is unchanged.";
      case "consent_conflict":
        return "Your preferences changed. Review your settings and generate again.";
      case "invalid_response":
      case "invalid_provider_response":
        return "This draft could not be validated. Your previous version is unchanged.";
    }
  }
  return "Couldn’t finish. Your words and edits are still here. Check your connection and retry.";
}

export function PostEditor({
  format,
  idea,
  sourceProject,
  source,
  language,
  reviewed,
  sample,
  profiles,
}: Props) {
  const [session] = useState(() => draftSession(privateApi, wait, format));
  const [slides, setSlides] = useState<string[]>([]);
  const [overflow, setOverflow] = useState<number[]>([]);
  const project = session.projectId();
  const carousel = format === "carousel";
  const script = format === "faceless";
  const max = script ? 4000 : 12000;
  const title = carousel ? "Carousel" : script ? "Narration script" : "Post";
  const editorId = useId();
  const slideRefs = useRef<(HTMLTextAreaElement | null)[]>([]);
  const invalidSlides =
    carousel &&
    (slides.some((slide) => !slide.trim() || slide.length > 600) ||
      new Set(slides.map((slide) => slide.trim())).size !== slides.length);
  const [base, setBase] = useState<Revision | null>(null);
  const [original, setOriginal] = useState("");
  const [text, setText] = useState("");
  const [error, setError] = useState("");
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState<Action | null>(null);
  const [progress, setProgress] = useState("");
  const [stale, setStale] = useState(false);
  const [latest, setLatest] = useState<Revision | null>(null);
  const [checked, setChecked] = useState(false);
  const controller = useRef<AbortController | null>(null);
  const editor = useRef<HTMLTextAreaElement>(null);
  const changed =
    !!base &&
    (text !== base.text ||
      (carousel && JSON.stringify(slides) !== JSON.stringify(base.slides)));
  const flags = base ? warnings(original, text, base.flags) : [];
  const blocked =
    !reviewed ||
    !source.trim() ||
    source.length > (idea ? 5000 : 4000) ||
    (!fixture && sample);
  useEffect(() => () => controller.current?.abort(), []);

  async function perform(action: Action) {
    if (controller.current) return;
    const request = new AbortController();
    controller.current = request;
    const { signal } = request;
    setBusy(action);
    setError("");
    setNote("");
    setProgress(
      action === "generate"
        ? "Drafting your " + title.toLowerCase() + "…"
        : action === "save"
          ? "Saving revision…"
          : "Loading latest revision…",
    );
    try {
      if (action === "reload") {
        setLatest(await session.current());
        return;
      }
      let result: Revision;
      if (fixture) {
        await wait(action === "generate" ? 800 : 250, signal);
        const profile =
          action === "generate" && profileFixture
            ? await profiles.load()
            : null;
        signal.throwIfAborted();
        // An offline formatting example only. Never synthesize facts from preferences.
        const short =
          profile?.learning_consent &&
          /short|concise|brief/i.test(
            profile.tone + " " + profile.storytelling,
          );
        const example = short
          ? source.trim().replace(/([.!?।])\s+/gu, "$1\n\n")
          : source.trim().replace(/([.!?।])\s+/u, "$1\n\n");
        const parts =
          action === "save" ? slides : example.split(/\n\n+/).filter(Boolean);
        if (carousel && action === "generate" && parts.length === 1) {
          const tokens = source.trim().split(/\s+/);
          const mid = Math.ceil(tokens.length / 2);
          parts.splice(
            0,
            1,
            tokens.slice(0, mid).join(" "),
            tokens.slice(mid).join(" "),
          );
        }
        if (
          carousel &&
          (parts.length > 10 ||
            parts.some((s) => !s.trim() || s.length > 600) ||
            new Set(parts).size !== parts.length)
        ) {
          throw new Error("fixture_slides");
        }
        if (script && action === "generate" && source.length > 4000)
          throw new Error("fixture_script");
        result = {
          format,
          slides: carousel ? parts : undefined,
          id: crypto.randomUUID(),
          parent: base?.id ?? null,
          text: carousel
            ? parts.join("\n\n")
            : action === "save"
              ? text
              : script
                ? source.trim()
                : example,
          language: action === "save" && base ? base.language : language,
          flags: [],
        };
      } else if (action === "save" && base) {
        result = await session.save(base, text, carousel ? slides : undefined);
      } else {
        result = await session.generate(
          source,
          language,
          base?.id ?? null,
          signal,
          setProgress,
          sourceProject,
          idea,
        );
      }
      if (signal.aborted) return;
      setBase(result);
      setSlides(result.slides ?? []);
      setText(result.text);
      setChecked(false);
      if (action === "generate") setOriginal(source);
      setNote(
        action === "save"
          ? "Revision saved."
          : "Your " + title.toLowerCase() + " is ready to edit.",
      );
    } catch (reason) {
      const code =
        reason instanceof ApiError
          ? reason.detail?.code
          : reason instanceof Error
            ? reason.message
            : "";
      if (
        code === "stale_idea" ||
        code === "archived_source" ||
        code === "invalid_handoff"
      ) {
        setError(
          "The saved story changed or is unavailable. Choose it again and review the current text.",
        );
      } else if (code === "fixture_slides" || code === "fixture_script") {
        setError(
          "This example needs a shorter source. For slides use two or more distinct phrases.",
        );
      } else if (
        code === "stale_revision" ||
        (reason instanceof ApiError &&
          reason.status === 409 &&
          code !== "consent_conflict")
      ) {
        setStale(true);
        setError(
          "A newer revision exists. Compare it with your edits before continuing.",
        );
      } else if (
        code === "cancelled" ||
        (signal.aborted && reason instanceof DOMException)
      ) {
        setNote("Draft generation cancelled.");
      } else if (signal.aborted) {
        setError(
          "Cancellation could not be confirmed. Check the latest revision before retrying.",
        );
      } else setError(failure(reason));
    } finally {
      controller.current = null;
      setBusy(null);
    }
  }
  function edit(next: string) {
    setText(next);
    setChecked(false);
    setNote("");
  }
  function chooseVersion(keep: boolean) {
    if (!latest) return;
    setBase(latest);
    if (!keep) {
      edit(latest.text);
      setSlides(latest.slides ?? []);
    }
    setChecked(false);
    setLatest(null);
    setStale(false);
    setError("");
    setNote(
      keep
        ? "Your edits are still local. Check them against the new base before saving."
        : "Loaded latest revision.",
    );
  }

  return (
    <section
      aria-label={title + " editor"}
      className="mt-5 rounded-3xl border border-neutral-200 bg-white p-5 sm:p-8"
    >
      <div className="flex flex-wrap items-center justify-between gap-4">
        <h2 className="flex items-center gap-2 text-xl font-semibold tracking-tight">
          <FilePenLine size={21} className="text-violet-700" />
          Your {title.toLowerCase()}
        </h2>
        {busy === "generate" ? (
          <Button
            className={secondary}
            onClick={() => {
              setProgress("Cancelling…");
              controller.current?.abort();
            }}
          >
            Cancel generation
          </Button>
        ) : idea && base ? null : (
          <Button
            className="bg-[#5135c9] hover:bg-violet-800"
            disabled={blocked || !!busy || stale || changed}
            onClick={() => perform("generate")}
          >
            <Sparkles size={16} />
            {base ? "Generate again" : "Generate " + title.toLowerCase()}
          </Button>
        )}
      </div>
      <p className="mt-3 text-sm text-neutral-600">
        {fixture ? (
          <>
            <strong>DEV FIXTURE</strong> · Local formatting example only.
            Revisions last until you leave this page.
          </>
        ) : (
          "Generate sends your reviewed words and any approved style preferences to Sarvam."
        )}
      </p>
      {!reviewed && (
        <p className="mt-2 text-sm">
          Mark your words as reviewed above to generate a draft.
        </p>
      )}
      {!idea && source.length > 4000 && (
        <p className="mt-2 text-sm">
          Shorten your source to 4,000 characters before generating.
        </p>
      )}
      {sample && !fixture && (
        <p className="mt-2 text-sm">
          Replace the sample with your own words first.
        </p>
      )}
      <div
        role="status"
        className="mt-2 flex items-center gap-2 text-sm text-violet-900"
      >
        {busy ? (
          <>
            <LoaderCircle className="animate-spin" size={16} />
            {progress}
          </>
        ) : (
          note
        )}
      </div>
      {error && (
        <p role="alert" className="mt-2 text-sm text-red-800">
          {error}
        </p>
      )}
      {stale && !latest && (
        <Button
          disabled={!!busy}
          className={secondary + " mt-4"}
          onClick={() => perform("reload")}
        >
          <RefreshCw size={16} />
          Compare latest
        </Button>
      )}
      {latest && (
        <div className="mt-4 rounded-xl bg-violet-50 p-4">
          <h3 className="font-semibold">Latest saved draft</h3>
          <p dir="auto" className="my-3 whitespace-pre-wrap wrap-anywhere">
            {latest.text}
          </p>
          <div className="flex flex-wrap gap-2">
            <Button onClick={() => chooseVersion(false)}>Use latest</Button>
            {base && (
              <Button className={secondary} onClick={() => chooseVersion(true)}>
                Keep my edits on this base
              </Button>
            )}
          </div>
        </div>
      )}
      {base && (
        <>
          {(source !== original || base.language !== language) && (
            <p className="mt-4 text-sm font-medium text-amber-900">
              Your source or language changed. This draft still uses the
              previous source.
            </p>
          )}
          <details className="mt-4 rounded-xl bg-neutral-50 p-4 text-sm">
            <summary className="cursor-pointer font-semibold">
              Compare reviewed source
            </summary>
            <p dir="auto" className="mt-3 whitespace-pre-wrap wrap-anywhere">
              {original}
            </p>
          </details>
          {carousel ? (
            <>
              <CarouselPreview
                slides={slides}
                language={base.language}
                busy={!!busy}
                errors={overflow}
                onOverflow={setOverflow}
                onChange={(next) => {
                  setSlides(next);
                  edit(next.join("\n\n"));
                }}
              />
              <div className="mt-5 grid gap-4 sm:grid-cols-2">
                {slides.map((value, index) => (
                  <div
                    key={index}
                    className="min-w-0 rounded-2xl bg-violet-50 p-4"
                  >
                    <label
                      className="text-sm font-semibold text-violet-900"
                      htmlFor={editorId + index}
                    >
                      Slide {index + 1}
                    </label>
                    <textarea
                      id={editorId + index}
                      ref={(node) => {
                        slideRefs.current[index] = node;
                      }}
                      value={value}
                      dir="auto"
                      lang={base.language}
                      rows={5}
                      disabled={!!busy}
                      className="mt-2 block w-full rounded-xl border border-violet-200 bg-white p-3"
                      onChange={(event) => {
                        const next = slides.map((item, i) =>
                          i === index ? event.target.value : item,
                        );
                        setSlides(next);
                        edit(next.join("\n\n"));
                      }}
                    />
                    <span className="text-xs text-neutral-600">
                      {value.length} / 600
                    </span>
                  </div>
                ))}
                {invalidSlides && (
                  <p role="alert" className="text-sm text-red-800">
                    Use distinct, nonempty slide texts of up to 600 characters.
                  </p>
                )}
              </div>
            </>
          ) : (
            <>
              <label htmlFor={editorId} className="mt-5 block font-medium">
                Edit {title.toLowerCase()}
              </label>
              <textarea
                id={editorId}
                ref={editor}
                rows={7}
                dir="auto"
                lang={base.language}
                value={text}
                disabled={!!busy}
                onChange={(event) => edit(event.target.value)}
                className="mt-2 block w-full resize-y rounded-xl border border-neutral-300 p-4 text-lg font-normal leading-relaxed"
              />
            </>
          )}
          <p className="mt-2 text-sm text-neutral-600">
            {changed ? "Unsaved changes" : "Current revision"} · {text.length} /
            {max.toLocaleString("en-IN")}
          </p>
          {flags.length > 0 ? (
            <div className="mt-4 rounded-2xl bg-amber-50 p-4 text-amber-950">
              <h3 className="flex items-center gap-2 font-semibold">
                <AlertTriangle size={18} />
                Details to check ({flags.length})
              </h3>
              <p className="my-2 text-sm">
                These details may go beyond your source. Select a passage to
                correct it.
              </p>
              <ul className="space-y-2">
                {flags.map((flag) => (
                  <li key={flag.excerpt}>
                    <button
                      className="w-full rounded-xl bg-white p-3 text-left text-sm hover:bg-amber-100"
                      onClick={() => {
                        const target = carousel
                          ? slideRefs.current[
                              slides.findIndex((slide) =>
                                slide.includes(flag.excerpt),
                              )
                            ]
                          : editor.current;
                        if (!target) return;
                        const index = target.value.indexOf(flag.excerpt);
                        target.focus();
                        target.setSelectionRange(
                          index,
                          index + flag.excerpt.length,
                        );
                      }}
                    >
                      <span className="block font-semibold">
                        {flag.suggestion}
                      </span>
                      <span dir="auto" className="wrap-anywhere">
                        {flag.excerpt}
                      </span>
                    </button>
                  </li>
                ))}
              </ul>
              <label className="mt-4 flex items-center gap-2 text-sm">
                <input
                  type="checkbox"
                  checked={checked}
                  onChange={(e) => setChecked(e.target.checked)}
                />
                I checked the remaining details
              </label>
            </div>
          ) : (
            <p className="mt-3 text-sm text-neutral-600">
              Automatic checks can miss details. Verify names, dates, numbers
              and personal claims.
            </p>
          )}
          <div className="mt-5 flex flex-wrap gap-3">
            <Button
              disabled={
                !changed ||
                !!busy ||
                stale ||
                !text.trim() ||
                text.length > max ||
                invalidSlides ||
                overflow.length > 0 ||
                !!(flags.length && !checked)
              }
              onClick={() => perform("save")}
            >
              <Save size={16} />
              Save revision
            </Button>
            <Button
              className={secondary}
              disabled={!!busy || !changed}
              onClick={() => {
                edit(base.text);
                setSlides(base.slides ?? []);
              }}
            >
              Undo edits
            </Button>
            {!carousel && (
              <Button
                className={secondary}
                disabled={!!busy || text === original}
                onClick={() => edit(original)}
              >
                Restore source
              </Button>
            )}
          </div>
          {!script &&
            (fixture ? (
              <p className="mt-4 text-sm text-neutral-600">
                DEV FIXTURE · Downloads require an approved revision in Core.
              </p>
            ) : (
              project &&
              !busy &&
              !stale &&
              !changed &&
              !invalidSlides &&
              !overflow.length &&
              (!flags.length || checked) && (
                <ExportPanel
                  key={base.id}
                  project={project}
                  revision={base.id}
                  count={carousel ? slides.length : 0}
                />
              )
            ))}
        </>
      )}
    </section>
  );
}
