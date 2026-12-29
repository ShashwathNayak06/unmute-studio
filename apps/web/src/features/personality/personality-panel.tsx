"use client";
import { useEffect, useEffectEvent, useRef, useState } from "react";
import { ChevronDown, Fingerprint, Sparkles, Trash2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { ApiError } from "@/lib/api";
import { supabase } from "@/lib/auth";
import { languages } from "../express/transcription";
import { preview, profileClient } from "./client";
import {
  applyChoices,
  emptyProfile,
  words,
  type Profile,
  type Proposal,
} from "./profile";

const fields = ["tone", "vocabulary", "storytelling"] as const;
const labels = {
  tone: "Tone",
  vocabulary: "Vocabulary",
  storytelling: "Storytelling",
};
const input =
  "mt-2 block w-full rounded-xl border border-neutral-300 bg-white p-3 text-base font-normal";
const secondary =
  "bg-white text-violet-900 ring-1 ring-violet-200 hover:bg-violet-50";
type Action = "load" | "save" | "consent" | "suggest" | "delete";

export function PersonalityPanel({
  text,
  language,
  client,
}: {
  text: string;
  language: string;
  client: ReturnType<typeof profileClient>;
}) {
  const [open, setOpen] = useState(false);
  const [saved, setSaved] = useState<Profile | null>(null);
  const [profile, setProfile] = useState(emptyProfile);
  const [terms, setTerms] = useState("");
  const [busy, setBusy] = useState<Action | null>(null);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const [unavailable, setUnavailable] = useState(false);
  const [confirm, setConfirm] = useState(false);
  const [proposal, setProposal] = useState<Proposal | null>(null);
  const [choices, setChoices] = useState<(keyof Proposal)[]>([]);
  const operation = useRef<AbortController | null>(null);
  const saving = !!busy && busy !== "suggest";

  function clearProposal() {
    setProposal(null);
    setChoices([]);
  }
  function replace(value: Profile | null) {
    setSaved(value);
    setProfile(value ?? emptyProfile());
    setTerms(value?.vocabulary.join(", ") ?? "");
    clearProposal();
    setConfirm(false);
  }
  function close() {
    operation.current?.abort();
    operation.current = null;
    setOpen(false);
    replace(null);
    setBusy(null);
    setError("");
    setNotice("");
  }
  const clearSession = useEffectEvent(close);
  useEffect(() => {
    let owner: string | undefined;
    const subscription = preview
      ? null
      : supabase()?.auth.onAuthStateChange((event, session) => {
          const next = session?.user.id;
          if (event === "SIGNED_OUT" || (owner && next !== owner))
            clearSession();
          owner = next;
        }).data.subscription;
    return () => {
      operation.current?.abort();
      subscription?.unsubscribe();
    };
  }, []);

  async function perform(
    action: Action,
    work: (request: AbortSignal) => Promise<() => void>,
  ) {
    operation.current?.abort();
    const controller = new AbortController();
    operation.current = controller;
    setBusy(action);
    setError("");
    setNotice("");
    try {
      const commit = await work(controller.signal);
      if (!controller.signal.aborted) commit();
    } catch (reason) {
      if (controller.signal.aborted) return;
      const status = reason instanceof ApiError ? reason.status : 0;
      if (action === "load" || [401, 403, 409].includes(status)) {
        replace(null);
        setUnavailable(true);
      }
      setError(
        status === 409
          ? "Your consent settings changed. Reload before editing."
          : status === 401
            ? "Sign in to manage your private preferences."
            : action === "suggest"
              ? "Suggestions unavailable. You can still edit your preferences."
              : "Couldn’t confirm this change. Reload to check your saved settings.",
      );
    } finally {
      if (operation.current === controller) {
        operation.current = null;
        setBusy(null);
      }
    }
  }
  function load() {
    setOpen(true);
    setUnavailable(false);
    void perform("load", async () => {
      const current = await client.load();
      return () => replace(current);
    });
  }
  function update(value: Partial<Profile>) {
    setProfile({ ...profile, ...value });
    setNotice("");
  }
  function toggleConsent() {
    const enabled = !saved?.learning_consent;
    clearProposal();
    void perform("consent", async () => {
      const updated = await client.save(
        { ...(saved ?? emptyProfile()), learning_consent: enabled },
        saved,
      );
      return () => {
        setSaved(updated);
        setProfile({ ...profile, learning_consent: enabled });
        setNotice(
          enabled
            ? "Learning enabled. You choose when to request suggestions."
            : "Consent withdrawn. Your saved preferences are excluded from new generations.",
        );
      };
    });
  }
  function save() {
    const next = {
      ...profile,
      tone: profile.tone.trim(),
      storytelling: profile.storytelling.trim(),
      vocabulary: words(terms),
    };
    if (
      next.vocabulary.length > 30 ||
      next.vocabulary.some((item) => Array.from(item).length > 64)
    ) {
      setError("Use up to 30 phrases, each no longer than 64 characters.");
      return;
    }
    void perform("save", async () => {
      const updated = await client.save(next, saved);
      return () => {
        replace(updated);
        setNotice("Preferences saved.");
      };
    });
  }
  function suggest() {
    clearProposal();
    void perform("suggest", async (signal) => {
      const result = await client.suggest(text.trim(), language, signal);
      return () => setProposal(result);
    });
  }
  function apply() {
    if (!proposal) return;
    const next = applyChoices(
      { ...profile, vocabulary: words(terms) },
      proposal,
      choices,
    );
    setProfile(next);
    setTerms(next.vocabulary.join(", "));
    clearProposal();
    setNotice(
      "Selected changes added to the form. Review and save to use them.",
    );
  }
  function remove() {
    void perform("delete", async () => {
      await client.remove();
      return () => {
        replace(null);
        setNotice("Profile deleted. Learning is off.");
      };
    });
  }
  return (
    <section
      aria-label="Personality DNA"
      className="mb-5 rounded-3xl border border-neutral-200 bg-white"
    >
      <button
        type="button"
        aria-expanded={open}
        aria-controls="personality-settings"
        disabled={saving}
        onClick={open ? close : load}
        className="flex w-full items-center gap-3 rounded-3xl p-5 text-left sm:px-7"
      >
        <span className="rounded-full bg-violet-100 p-2 text-violet-800">
          <Fingerprint size={22} />
        </span>
        <span className="grow">
          <strong className="block tracking-tight">Personality DNA</strong>
          <span className="text-sm text-neutral-600">
            Optional · Choose how your writing sounds
          </span>
        </span>
        <ChevronDown className={open ? "rotate-180" : ""} size={19} />
      </button>
      <div
        id="personality-settings"
        hidden={!open}
        className="px-5 pb-6 sm:px-7"
      >
        {preview && (
          <p className="mb-4 rounded-xl bg-amber-50 p-3 text-sm text-amber-950">
            <strong>DEV FIXTURE</strong> · Preferences last until you leave this
            page. Suggestions are examples. Nothing is sent.
          </p>
        )}
        {busy === "load" ? (
          <p role="status">Loading preferences…</p>
        ) : unavailable ? (
          <Button onClick={load}>Reload preferences</Button>
        ) : (
          <>
            <div className="mb-5 flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-xl font-semibold tracking-tight">
                {saved ? "Your preferences" : "Make it sound like you"}
              </h2>
              <button
                className="text-sm font-semibold text-violet-800"
                disabled={saving}
                onClick={close}
              >
                {saved ? "Close without saving" : "Skip for now"}
              </button>
            </div>
            <fieldset
              disabled={saving || confirm}
              className="grid min-w-0 gap-4 text-sm font-semibold"
            >
              <label>
                Tone
                <input
                  className={input}
                  dir="auto"
                  value={profile.tone}
                  maxLength={100}
                  placeholder="Warm, direct, a little playful"
                  onChange={(e) => update({ tone: e.target.value })}
                />
              </label>
              <label>
                Vocabulary{" "}
                <span className="font-normal text-neutral-600">
                  · Separate phrases with commas
                </span>
                <input
                  className={input}
                  dir="auto"
                  value={terms}
                  maxLength={2000}
                  placeholder="Words you often use"
                  onChange={(e) => {
                    setTerms(e.target.value);
                    setNotice("");
                  }}
                />
              </label>
              <label>
                Storytelling
                <textarea
                  className={input}
                  dir="auto"
                  rows={2}
                  maxLength={400}
                  value={profile.storytelling}
                  placeholder="Start with a memory and end with a question"
                  onChange={(e) => update({ storytelling: e.target.value })}
                />
              </label>
              <fieldset className="min-w-0">
                <legend>Preferred languages</legend>
                <div className="mt-2 flex flex-wrap gap-2">
                  {profile.languages.map((tag) => (
                    <button
                      key={tag}
                      className="rounded-full bg-violet-100 px-3 py-2 text-violet-900"
                      aria-label={"Remove " + tag}
                      onClick={() =>
                        update({
                          languages: profile.languages.filter((x) => x !== tag),
                        })
                      }
                    >
                      {languages[tag.split("-")[0] as keyof typeof languages]} ×
                    </button>
                  ))}
                  <select
                    aria-label="Add preferred language"
                    value=""
                    className="rounded-full border border-neutral-300 bg-white px-3 py-2"
                    onChange={(e) =>
                      update({
                        languages: [...profile.languages, e.target.value],
                      })
                    }
                  >
                    <option value="" disabled>
                      Add language
                    </option>
                    {Object.entries(languages).map(([code, name]) => (
                      <option
                        key={code}
                        value={code + "-IN"}
                        disabled={profile.languages.includes(code + "-IN")}
                      >
                        {name}
                      </option>
                    ))}
                  </select>
                </div>
              </fieldset>
            </fieldset>
            <div className="mt-5 rounded-2xl bg-violet-50 p-4">
              <h3 className="font-semibold">
                Learning is {saved?.learning_consent ? "on" : "off"}
              </h3>
              <p className="my-2 text-sm leading-relaxed">
                Allow approved preferences in new generations. Only requesting
                suggestions sends your current words to Sarvam for style
                analysis. Withdraw anytime to stop both. Saved preferences stay
                available for editing.
              </p>
              <div className="flex flex-wrap gap-3">
                <Button
                  className={secondary}
                  disabled={saving || confirm}
                  onClick={toggleConsent}
                >
                  {saved?.learning_consent
                    ? "Withdraw consent"
                    : "Allow learning"}
                </Button>
                {saved?.learning_consent && (
                  <Button
                    onClick={suggest}
                    disabled={
                      !!busy ||
                      confirm ||
                      !text.trim() ||
                      text.trim().length > 4000
                    }
                  >
                    <Sparkles size={16} />
                    {preview
                      ? "Preview sample suggestions"
                      : "Suggest from my words"}
                  </Button>
                )}
              </div>
              {saved?.learning_consent && !text.trim() && (
                <p className="mt-3 text-sm">
                  Type or correct your words below first.
                </p>
              )}
              {saved?.learning_consent && text.trim().length > 4000 && (
                <p className="mt-3 text-sm">
                  Use up to 4,000 characters for suggestions.
                </p>
              )}
              {proposal && (
                <fieldset className="mt-4 min-w-0 space-y-3">
                  <legend className="font-semibold">Review suggestions</legend>
                  <p className="text-sm">
                    Select changes to replace tone or storytelling, or add
                    vocabulary. Nothing is saved yet.
                  </p>
                  {fields.map((key) => (
                    <label
                      key={key}
                      className="flex items-start gap-3 rounded-xl bg-white p-3 text-sm"
                    >
                      <input
                        type="checkbox"
                        className="mt-1 size-4 shrink-0 accent-violet-700"
                        checked={choices.includes(key)}
                        onChange={(e) =>
                          setChoices(
                            e.target.checked
                              ? [...choices, key]
                              : choices.filter((x) => x !== key),
                          )
                        }
                      />
                      <span className="wrap-anywhere">
                        <strong className="block">{labels[key]}</strong>
                        {key === "vocabulary"
                          ? proposal.vocabulary.join(", ")
                          : proposal[key]}
                      </span>
                    </label>
                  ))}
                  <div className="flex flex-wrap items-center gap-4">
                    <Button disabled={!choices.length} onClick={apply}>
                      Apply selected
                    </Button>
                    <button
                      onClick={clearProposal}
                      className="text-sm underline"
                    >
                      Dismiss suggestions
                    </button>
                  </div>
                </fieldset>
              )}
            </div>
            <div className="mt-5 flex flex-wrap items-center justify-between gap-4">
              <Button disabled={!!busy || confirm || !!proposal} onClick={save}>
                Save preferences
              </Button>
              {saved && !confirm && (
                <button
                  disabled={saving}
                  className="flex items-center gap-2 text-sm font-semibold text-red-800"
                  onClick={() => {
                    operation.current?.abort();
                    setBusy(null);
                    clearProposal();
                    setConfirm(true);
                  }}
                >
                  <Trash2 size={15} />
                  Delete profile
                </button>
              )}
            </div>
            {confirm && (
              <div className="mt-4 rounded-xl border border-red-200 p-4">
                <p className="mb-3 text-sm">
                  Delete all saved preferences and turn off learning? Your
                  recordings and drafts stay unchanged.
                </p>
                <Button
                  className="bg-red-800 hover:bg-red-900"
                  disabled={saving}
                  onClick={remove}
                >
                  Confirm deletion
                </Button>
                <button
                  className="ml-3 text-sm underline"
                  disabled={saving}
                  onClick={() => setConfirm(false)}
                >
                  Keep profile
                </button>
              </div>
            )}
          </>
        )}
        <p role="status" className="mt-3 text-sm text-violet-900">
          {busy === "suggest"
            ? "Preparing suggestions…"
            : saving
              ? "Updating…"
              : notice}
        </p>
        {error && (
          <p role="alert" className="mt-2 text-sm text-red-800">
            {error}
          </p>
        )}
      </div>
    </section>
  );
}
