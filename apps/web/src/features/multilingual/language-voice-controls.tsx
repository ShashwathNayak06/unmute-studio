"use client";

import { useMemo } from "react";
import { AlertTriangle, CheckCircle2, Globe, Volume2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import {
  BULBUL_LANGUAGES,
  BULBUL_VOICES,
  type LocalisedDraft,
  type NarrationPreview,
  type ScriptSegment,
} from "./types";

interface LanguageVoiceControlsProps {
  sourceLanguage: string;
  sourceApproved: boolean;
  studioHref: string;
  sourceSegments: readonly ScriptSegment[];
  targetLanguages: readonly string[];
  onToggleTargetLanguage: (code: string) => void;
  selectedVoice: string;
  onSelectVoice: (voiceId: string) => void;
  localisedDrafts: readonly LocalisedDraft[];
  onRefreshApprovals: () => void;
  onTranslate: () => void;
  onGenerateNarration: (targetLanguage: string) => void;
  previews: Record<string, NarrationPreview>;
  busyAction: string | null;
}

export function LanguageVoiceControls({
  sourceLanguage,
  sourceApproved,
  studioHref,
  sourceSegments,
  targetLanguages,
  onToggleTargetLanguage,
  selectedVoice,
  onSelectVoice,
  localisedDrafts,
  onRefreshApprovals,
  onTranslate,
  onGenerateNarration,
  previews,
  busyAction,
}: LanguageVoiceControlsProps) {
  const compatibleVoices = useMemo(() => {
    if (targetLanguages.length === 0) return BULBUL_VOICES.filter((voice) => voice.model === "bulbul:v3");
    return BULBUL_VOICES.filter((voice) =>
      voice.model === "bulbul:v3" && targetLanguages.every((code) => voice.languages.includes(code)),
    );
  }, [targetLanguages]);

  const activeVoice =
    compatibleVoices.find((v) => v.id === selectedVoice) ?? compatibleVoices[0];

  return (
    <div className="space-y-6">
      <section className="rounded-3xl border border-neutral-200 bg-white p-5 md:p-6">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h2 className="flex items-center gap-2 text-lg font-semibold text-neutral-900">
              <Globe size={18} className="text-[#573ed9]" />
              1. Source script &amp; approval gate
            </h2>
            <p className="mt-1 text-sm text-neutral-600">
              Sarvam Translate runs on approved text only. Bulbul TTS speaks the
              translated script and never replaces translation.
            </p>
          </div>
          <span className="rounded-full bg-neutral-100 px-3 py-1 text-xs font-medium text-neutral-700">
            Source: {sourceLanguage}
          </span>
        </div>

        {!sourceSegments.length && <p role="status">Choose a saved post or faceless script. Refresh after saving in Studio.</p>}
        <ol className="mt-4 space-y-2">
          {sourceSegments.map((segment) => (
            <li
              key={segment.segment_id}
              className="flex flex-col gap-1 rounded-2xl border border-neutral-200 bg-[#f8f8f5] px-4 py-3 text-sm sm:flex-row sm:items-center sm:gap-3"
            >
              <code className="shrink-0 text-xs font-semibold text-violet-700">
                {segment.segment_id}
              </code>
              <span className="min-w-0 break-words text-neutral-900">{segment.text}</span>
            </li>
          ))}
        </ol>

        <div className="mt-4 flex flex-wrap items-center gap-3 text-sm">
          <span className={sourceApproved ? "font-medium text-emerald-700" : "text-amber-800"}>
            {sourceApproved ? "This exact revision is approved in Studio." : "Studio approval is required for this exact revision."}
          </span>
          <a className="font-medium text-violet-700 underline" href={studioHref}>
            Review in Studio
          </a>
        </div>
      </section>

      <section className="rounded-3xl border border-neutral-200 bg-white p-5 md:p-6">
        <h2 className="text-lg font-semibold text-neutral-900">
          2. Target languages &amp; narration voice
        </h2>
        <p className="mt-1 text-sm text-neutral-600">
          Select one target language. Each saved translation becomes a new revision;
          approve it in Studio before translating again or narrating it.
        </p>

        <fieldset className="mt-4">
          <legend className="text-xs font-semibold uppercase tracking-wide text-neutral-500">
            Target languages
          </legend>
          <div className="mt-2 flex flex-wrap gap-2">
            {BULBUL_LANGUAGES.map((lang) => {
              const selected = targetLanguages.includes(lang.code);
              return (
                <button
                  key={lang.code}
                  type="button"
                  aria-pressed={selected}
                  onClick={() => onToggleTargetLanguage(lang.code)}
                  className={cn(
                    "rounded-full border px-3.5 py-2 text-sm font-medium transition-colors",
                    selected
                      ? "border-[#573ed9] bg-violet-100 text-violet-900"
                      : "border-neutral-200 bg-white text-neutral-700 hover:bg-neutral-100",
                  )}
                >
                  {lang.label}{" "}
                  <span className="text-xs opacity-75">({lang.nativeLabel})</span>
                </button>
              );
            })}
          </div>
        </fieldset>

        <div className="mt-5 grid grid-cols-1 gap-4 md:grid-cols-[1fr_auto] md:items-end">
          <div>
            <label
              htmlFor="narration-voice"
              className="block text-xs font-semibold uppercase tracking-wide text-neutral-500"
            >
              Narration voice (Bulbul)
            </label>
            <select
              id="narration-voice"
              value={activeVoice?.id ?? ""}
              onChange={(event) => onSelectVoice(event.target.value)}
              className="mt-2 w-full rounded-2xl border border-neutral-300 bg-white px-4 py-2.5 text-sm text-neutral-900"
            >
              {compatibleVoices.map((voice) => (
                <option key={voice.id} value={voice.id}>
                  {voice.label} · {voice.model} · {voice.style}
                </option>
              ))}
            </select>
          </div>
          <Button
            type="button"
            disabled={
              !sourceApproved ||
              targetLanguages.length === 0 ||
              targetLanguages[0].split("-")[0] === sourceLanguage.split("-")[0] ||
              busyAction === "translate"
            }
            onClick={onTranslate}
          >
            {busyAction === "translate" ? "Translating..." : "Translate approved script"}
          </Button>
        </div>

        {!sourceApproved && (
          <p className="mt-3 text-xs text-amber-700">
            Approve the source script above before running translation.
          </p>
        )}
      </section>

      {localisedDrafts.length > 0 && (
        <section className="space-y-4">
          <h2 className="text-lg font-semibold text-neutral-900">
            3. Review current script &amp; private narration preview
          </h2>
          {localisedDrafts.map((draft) => {
            const candidate = previews[draft.target_language];
            const preview = candidate?.revision_id === draft.revision_id ? candidate : undefined;
            const langMeta = BULBUL_LANGUAGES.find(
              (item) => item.code === draft.target_language,
            );
            return (
              <article
                key={draft.target_language}
                className="rounded-3xl border border-neutral-200 bg-white p-5 md:p-6"
              >
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div>
                    <h3 className="text-base font-semibold text-neutral-900">
                      {langMeta?.label ?? draft.target_language}{" "}
                      <span className="text-sm font-normal text-neutral-500">
                        ({draft.target_language})
                      </span>
                    </h3>
                    <p className="text-xs text-neutral-600">
                      Segment IDs preserved for captions &amp; faceless reel sync.
                    </p>
                  </div>
                  <span
                    className={cn(
                      "inline-flex items-center gap-1 rounded-full px-3 py-1 text-xs font-medium",
                      draft.approved
                        ? "bg-emerald-50 text-emerald-800"
                        : "bg-amber-50 text-amber-800",
                    )}
                  >
                    {draft.approved ? (
                      <>
                        <CheckCircle2 size={14} /> Approved for narration
                      </>
                    ) : (
                      "Review required"
                    )}
                  </span>
                </div>

        {!sourceSegments.length && <p role="status">Choose a saved post or faceless script. Refresh after saving in Studio.</p>}
                <ol className="mt-4 space-y-2">
                  {draft.segments.map((segment) => (
                    <li
                      key={segment.segment_id}
                      className="flex flex-col gap-1 rounded-2xl border border-neutral-200 bg-[#f8f8f5] px-4 py-3 text-sm sm:flex-row sm:items-center sm:gap-3"
                    >
                      <code className="shrink-0 text-xs font-semibold text-violet-700">
                        {segment.segment_id}
                      </code>
                      <span className="min-w-0 break-words text-neutral-900">
                        {segment.text}
                      </span>
                    </li>
                  ))}
                </ol>

                <div className="mt-4 flex flex-wrap items-center gap-3">
                  {!draft.approved && (
                    <Button
                      type="button"
                      className="bg-violet-700 hover:bg-violet-800"
                      onClick={onRefreshApprovals}
                    >
                      Check Studio approval
                    </Button>
                  )}
                  <Button
                    type="button"
                    disabled={
                      !draft.approved ||
                      busyAction === `narrate:${draft.target_language}`
                    }
                    onClick={() => onGenerateNarration(draft.target_language)}
                  >
                    <Volume2 size={16} />
                    {busyAction === `narrate:${draft.target_language}`
                      ? "Synthesising..."
                      : "Generate narration preview"}
                  </Button>
                </div>

                {preview && (
                  <div className="mt-4 rounded-2xl border border-violet-200 bg-violet-50 p-4 text-sm">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-semibold text-violet-900">
                        Private narration preview · {preview.voice} ({preview.model})
                      </span>
                      <span className="text-xs text-violet-800">
                        {preview.duration_ms !== null
                          ? `Duration: ${(preview.duration_ms / 1000).toFixed(2)}s`
                          : "Duration unavailable"}
                      </span>
                    </div>
                    {preview.is_fixture && (
                      <p className="mt-1 text-xs font-medium text-amber-800">
                        DEV FIXTURE — Connect FastAPI + Bulbul TTS to stream real
                        private audio.
                      </p>
                    )}
                    {preview.audio_url ? (
                      <audio
                        controls
                        preload="none"
                        src={preview.audio_url}
                        className="mt-3 w-full"
                      />
                    ) : (
                      <p className="mt-2 text-xs text-neutral-700">
                        No live audio stream attached in offline fixture mode.
                      </p>
                    )}
                    {preview.warnings.length > 0 && (
                      <p className="mt-2 flex items-center gap-1.5 text-xs text-amber-800">
                        <AlertTriangle size={14} />
                        Warnings: {preview.warnings.join(", ")}
                      </p>
                    )}
                  </div>
                )}
              </article>
            );
          })}
        </section>
      )}
    </div>
  );
}
