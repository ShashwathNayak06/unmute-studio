"use client";

import { useRef, useState, type FormEvent } from "react";
import {
  AlertTriangle,
  ArrowRight,
  BookmarkPlus,
  Compass,
  Languages,
  Lightbulb,
  Mic,
  Pencil,
  Send,
  ShieldCheck,
  Square,
  Trash2,
  Volume2,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  BULBUL_LANGUAGES,
  BULBUL_VOICES,
  type LocalisedDraft,
  type NarrationPreview,
} from "@/features/multilingual/types";
import { LanguageVoiceControls } from "@/features/multilingual/language-voice-controls";
import { cn } from "@/lib/utils";
import {
  buildFixtureLocalisedDraft,
  DISCOVER_FIXTURE_MANIFEST,
  FIXTURE_EXPRESS_PROJECT_ID,
  FIXTURE_IDEAS,
  FIXTURE_INTERVIEW_TURNS,
  FIXTURE_PROJECT_ID,
  FIXTURE_REVISION_ID,
  FIXTURE_SOURCE_SEGMENTS,
} from "./fixtures";
import type { DiscoverTab, IdeaItem, InterviewTurn, StorySuggestionWire } from "./types";

const FOLLOW_UP_POOL = [
  "Which moment from that experience felt most meaningful to you?",
  "If a friend asked how you started, what first step would you share?",
  "What detail would you keep private before turning this into a post?",
] as const;

export function DiscoverWorkspace() {
  const nextIdRef = useRef(1);
  const [activeTab, setActiveTab] = useState<DiscoverTab>("interview");
  const [statusMessage, setStatusMessage] = useState<string>("");

  // Interview state (DEV FIXTURE doubles until FastAPI + Shreya STT/LLM connect)
  const [interviewLanguage, setInterviewLanguage] = useState("en-IN");
  const [speakReply, setSpeakReply] = useState(false);
  const [turnText, setTurnText] = useState("");
  const [isRecording, setIsRecording] = useState(false);
  const [turns, setTurns] = useState<InterviewTurn[]>([...FIXTURE_INTERVIEW_TURNS]);

  // Idea Bank state
  const [ideas, setIdeas] = useState<IdeaItem[]>([...FIXTURE_IDEAS]);
  const [newTitle, setNewTitle] = useState("");
  const [newStory, setNewStory] = useState("");
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editTitle, setEditTitle] = useState("");
  const [editStory, setEditStory] = useState("");
  const [editVersion, setEditVersion] = useState(1);
  const [handoffNotice, setHandoffNotice] = useState<string | null>(null);

  // Multilingual & narration state
  const [sourceApproved, setSourceApproved] = useState(false);
  const [targetLanguages, setTargetLanguages] = useState<string[]>(["hi-IN", "kn-IN"]);
  const [selectedVoice, setSelectedVoice] = useState("shubh");
  const [localisedDrafts, setLocalisedDrafts] = useState<LocalisedDraft[]>([]);
  const [previews, setPreviews] = useState<Record<string, NarrationPreview>>({});
  const [busyAction, setBusyAction] = useState<string | null>(null);

  function makeLocalId(prefix: string): string {
    const id = nextIdRef.current;
    nextIdRef.current += 1;
    return `${prefix}-${id}`;
  }

  function announce(message: string) {
    setStatusMessage(message);
  }

  function handleSendTurn(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const cleaned = turnText.trim();
    if (!cleaned) {
      announce("Enter a thought or use a voice turn before sending.");
      return;
    }
    const priorQuestions = new Set(
      turns.filter((t) => t.role === "assistant").map((t) => t.text.toLowerCase()),
    );
    const nextQuestion =
      FOLLOW_UP_POOL.find((q) => !priorQuestions.has(q.toLowerCase())) ??
      "What part of this story would you like to turn into a draft next?";

    const userTurn: InterviewTurn = {
      id: makeLocalId("turn-u"),
      role: "user",
      text: cleaned,
      language: interviewLanguage,
    };
    const assistantTurn: InterviewTurn = {
      id: makeLocalId("turn-a"),
      role: "assistant",
      text: nextQuestion,
      language: interviewLanguage,
      suggestions: [
        {
          id: makeLocalId("sug"),
          title: cleaned.slice(0, 60),
          story: cleaned,
          language: interviewLanguage,
          source_quotes: [cleaned.slice(0, Math.min(cleaned.length, 48))],
          grounded: true,
        },
      ],
      warnings: speakReply ? ["narration_unavailable_in_fixture_mode"] : [],
    };
    setTurns((prev) => [...prev, userTurn, assistantTurn]);
    setTurnText("");
    announce("Added DEV FIXTURE follow-up question.");
  }

  function handleToggleRecord() {
    if (isRecording) {
      setIsRecording(false);
      setTurnText("I practised my speech in Kannada for 10 minutes today.");
      announce("Simulated voice capture ready for review (DEV FIXTURE).");
      return;
    }
    setIsRecording(true);
    announce("Recording placeholder active — stop to insert editable transcript.");
  }

  function handleSaveSuggestion(suggestion: StorySuggestionWire) {
    const now = new Date().toISOString();
    const item: IdeaItem = {
      id: makeLocalId("idea"),
      project_id: FIXTURE_PROJECT_ID,
      title: suggestion.title,
      story: suggestion.story,
      language: suggestion.language,
      version: 1,
      created_at: now,
      updated_at: now,
    };
    setIdeas((prev) => [item, ...prev]);
    setActiveTab("ideas");
    announce(`Saved "${suggestion.title}" to your Idea Bank.`);
  }

  function handleCreateIdea(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const title = newTitle.trim();
    const story = newStory.trim();
    if (!title || !story) {
      announce("Provide both a title and a story before saving.");
      return;
    }
    const now = new Date().toISOString();
    setIdeas((prev) => [
      {
        id: makeLocalId("idea"),
        project_id: FIXTURE_PROJECT_ID,
        title,
        story,
        language: interviewLanguage,
        version: 1,
        created_at: now,
        updated_at: now,
      },
      ...prev,
    ]);
    setNewTitle("");
    setNewStory("");
    announce(`Saved "${title}" to your Idea Bank.`);
  }

  function startEdit(item: IdeaItem) {
    setEditingId(item.id);
    setEditTitle(item.title);
    setEditStory(item.story);
    setEditVersion(item.version);
  }

  function handleSaveEdit(ideaId: string) {
    const title = editTitle.trim();
    const story = editStory.trim();
    if (!title || !story) {
      announce("Title and story cannot be empty.");
      return;
    }
    const current = ideas.find((i) => i.id === ideaId);
    if (!current || current.version !== editVersion) {
      announce("Conflict: idea changed elsewhere (stale_revision). Reload and try again.");
      return;
    }
    const now = new Date().toISOString();
    setIdeas((prev) =>
      prev.map((item) =>
        item.id === ideaId
          ? { ...item, title, story, version: item.version + 1, updated_at: now }
          : item,
      ),
    );
    setEditingId(null);
    announce(`Updated "${title}" (version ${editVersion + 1}).`);
  }

  function handleDeleteIdea(item: IdeaItem) {
    setIdeas((prev) => prev.filter((entry) => entry.id !== item.id));
    if (editingId === item.id) setEditingId(null);
    announce(`Removed "${item.title}" from your Idea Bank.`);
  }

  function handleHandoff(item: IdeaItem) {
    setHandoffNotice(
      `Prepared text-only handoff for "${item.title}" -> Express project ${FIXTURE_EXPRESS_PROJECT_ID.slice(0, 8)}... Source Discover recordings remain private.`,
    );
    announce(`Ready to open "${item.title}" in Express.`);
  }

  function handleToggleTargetLanguage(code: string) {
    setTargetLanguages((prev) =>
      prev.includes(code) ? prev.filter((item) => item !== code) : [...prev, code],
    );
  }

  function handleTranslate() {
    if (!sourceApproved || targetLanguages.length === 0) return;
    setBusyAction("translate");
    const nextDrafts = targetLanguages.map((code) => buildFixtureLocalisedDraft(code));
    setLocalisedDrafts(nextDrafts);
    setPreviews({});
    setBusyAction(null);
    announce(`Translated script into ${nextDrafts.length} target language(s) (DEV FIXTURE).`);
  }

  function handleApproveDraft(targetLanguage: string) {
    setLocalisedDrafts((prev) =>
      prev.map((draft) =>
        draft.target_language === targetLanguage
          ? { ...draft, approved: true, requires_approval: false }
          : draft,
      ),
    );
    announce(`Approved ${targetLanguage} translation for narration.`);
  }

  function handleGenerateNarration(targetLanguage: string) {
    setBusyAction(`narrate:${targetLanguage}`);
    const voiceMeta =
      BULBUL_VOICES.find((voice) => voice.id === selectedVoice) ?? BULBUL_VOICES[0];
    setPreviews((prev) => ({
      ...prev,
      [targetLanguage]: {
        revision_id: FIXTURE_REVISION_ID,
        language: targetLanguage,
        voice: voiceMeta.id,
        model: voiceMeta.model,
        mime: "audio/wav",
        duration_ms: targetLanguage === "hi-IN" ? 4779 : null,
        audio_url: null,
        warnings: targetLanguage === "hi-IN" ? [] : ["duration_unavailable"],
        is_fixture: true,
      },
    }));
    setBusyAction(null);
    announce(`Generated DEV FIXTURE narration metadata for ${targetLanguage}.`);
  }

  const tabs: ReadonlyArray<{ id: DiscoverTab; label: string; icon: typeof Compass }> = [
    { id: "interview", label: "AI Interview", icon: Compass },
    { id: "ideas", label: `Idea Bank (${ideas.length})`, icon: Lightbulb },
    { id: "multilingual", label: "Multilingual & Narration", icon: Languages },
  ];

  return (
    <div className="space-y-6">
      <header className="rounded-3xl bg-[#ece7ff] p-6 md:p-8">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="max-w-2xl">
            <p className="inline-flex items-center gap-2 rounded-full bg-white/80 px-3 py-1 text-xs font-semibold text-violet-900">
              <ShieldCheck size={14} /> Private drafts · Creator stays in control
            </p>
            <h1 className="mt-4 text-3xl font-bold tracking-tight text-neutral-950 md:text-4xl">
              Discover
            </h1>
            <p className="mt-2 text-sm text-neutral-800 md:text-base">
              Talk through your experiences, save grounded stories to your Idea
              Bank, and prepare approved multilingual narration.
            </p>
          </div>
          <div className="max-w-sm rounded-2xl border border-amber-300 bg-amber-50 p-3 text-xs text-amber-950">
            <p className="font-bold">{DISCOVER_FIXTURE_MANIFEST.label}</p>
            <p className="mt-1">{DISCOVER_FIXTURE_MANIFEST.source}</p>
            <p className="mt-1 text-amber-900">
              Languages: {DISCOVER_FIXTURE_MANIFEST.language}
            </p>
          </div>
        </div>
      </header>

      <div
        role="tablist"
        aria-label="Discover workspace sections"
        className="flex flex-wrap gap-2"
      >
        {tabs.map(({ id, label, icon: Icon }) => {
          const selected = activeTab === id;
          return (
            <button
              key={id}
              type="button"
              role="tab"
              aria-selected={selected}
              onClick={() => setActiveTab(id)}
              className={cn(
                "inline-flex items-center gap-2 rounded-full border px-4 py-2.5 text-sm font-semibold transition-colors",
                selected
                  ? "border-[#573ed9] bg-[#573ed9] text-white"
                  : "border-neutral-200 bg-white text-neutral-800 hover:bg-neutral-100",
              )}
            >
              <Icon size={16} />
              {label}
            </button>
          );
        })}
      </div>

      <p role="status" aria-live="polite" className="min-h-5 text-xs text-neutral-600">
        {statusMessage}
      </p>

      {activeTab === "interview" && (
        <section className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-3xl border border-neutral-200 bg-white p-4">
            <div className="flex flex-wrap items-center gap-3">
              <label
                htmlFor="interview-language"
                className="text-sm font-medium text-neutral-700"
              >
                Interview language
              </label>
              <select
                id="interview-language"
                value={interviewLanguage}
                onChange={(event) => setInterviewLanguage(event.target.value)}
                className="rounded-xl border border-neutral-300 bg-white px-3 py-1.5 text-sm"
              >
                {BULBUL_LANGUAGES.map((lang) => (
                  <option key={lang.code} value={lang.code}>
                    {lang.label} ({lang.nativeLabel})
                  </option>
                ))}
              </select>
            </div>
            <label className="flex cursor-pointer items-center gap-2 text-sm text-neutral-700">
              <input
                type="checkbox"
                checked={speakReply}
                onChange={(event) => setSpeakReply(event.target.checked)}
                className="size-4 accent-[#573ed9]"
              />
              <Volume2 size={15} /> Speak interviewer replies
            </label>
          </div>

          <div className="space-y-3 rounded-3xl border border-neutral-200 bg-white p-5 md:p-6">
            {turns.map((turn) => (
              <div
                key={turn.id}
                className={cn(
                  "rounded-2xl p-4 text-sm",
                  turn.role === "user"
                    ? "ml-auto max-w-2xl bg-violet-50 text-neutral-900"
                    : "max-w-2xl bg-[#f8f8f5] text-neutral-900",
                )}
              >
                <div className="mb-1 flex flex-wrap items-center gap-2 text-xs font-semibold text-neutral-600">
                  <span>{turn.role === "user" ? "You" : "Interviewer"}</span>
                  {turn.via_voice && (
                    <span className="inline-flex items-center gap-1 rounded-full bg-white px-2 py-0.5 text-[11px] font-medium text-violet-700">
                      <Mic size={11} /> Voice transcript
                    </span>
                  )}
                </div>
                <p>{turn.text}</p>

                {turn.warnings && turn.warnings.length > 0 && (
                  <p className="mt-2 flex items-center gap-1.5 text-xs text-amber-800">
                    <AlertTriangle size={13} /> {turn.warnings.join(", ")}
                  </p>
                )}

                {turn.flags && turn.flags.length > 0 && (
                  <div className="mt-3 space-y-1.5 rounded-xl border border-amber-200 bg-amber-50 p-3 text-xs text-amber-950">
                    {turn.flags.map((flag) => (
                      <p key={`${turn.id}-${flag.excerpt}`} className="flex items-start gap-1.5">
                        <AlertTriangle size={14} className="mt-0.5 shrink-0" />
                        <span>
                          <strong>{flag.kind}:</strong> {flag.excerpt} —{" "}
                          {flag.suggestion}
                        </span>
                      </p>
                    ))}
                  </div>
                )}

                {turn.suggestions && turn.suggestions.length > 0 && (
                  <div className="mt-3 grid grid-cols-1 gap-2 sm:grid-cols-2">
                    {turn.suggestions.map((suggestion) => (
                      <article
                        key={suggestion.id}
                        className="rounded-xl border border-neutral-200 bg-white p-3"
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <h3 className="text-sm font-semibold text-neutral-900">
                            {suggestion.title}
                          </h3>
                          <span
                            className={cn(
                              "rounded-full px-2 py-0.5 text-[11px] font-semibold",
                              suggestion.grounded
                                ? "bg-emerald-50 text-emerald-800"
                                : "bg-amber-50 text-amber-800",
                            )}
                          >
                            {suggestion.grounded ? "Grounded" : "Check claim"}
                          </span>
                        </div>
                        <p className="mt-1.5 text-xs text-neutral-700">
                          {suggestion.story}
                        </p>
                        <Button
                          type="button"
                          className="mt-3 px-3.5 py-2 text-xs"
                          onClick={() => handleSaveSuggestion(suggestion)}
                        >
                          <BookmarkPlus size={14} /> Save to Idea Bank
                        </Button>
                      </article>
                    ))}
                  </div>
                )}
              </div>
            ))}

            <form
              onSubmit={handleSendTurn}
              className="mt-4 flex flex-col gap-3 border-t border-neutral-200 pt-4 sm:flex-row sm:items-end"
            >
              <div className="min-w-0 flex-1">
                <label
                  htmlFor="discover-turn-input"
                  className="block text-xs font-semibold uppercase tracking-wide text-neutral-500"
                >
                  Your reply (editable before sending)
                </label>
                <textarea
                  id="discover-turn-input"
                  rows={2}
                  value={turnText}
                  onChange={(event) => setTurnText(event.target.value)}
                  placeholder="Share a memory, opinion, or something you made..."
                  className="mt-1.5 w-full rounded-2xl border border-neutral-300 bg-white px-4 py-2.5 text-sm text-neutral-900"
                />
              </div>
              <div className="flex flex-wrap gap-2">
                <Button
                  type="button"
                  onClick={handleToggleRecord}
                  className={cn(
                    isRecording
                      ? "bg-rose-600 hover:bg-rose-700"
                      : "bg-violet-700 hover:bg-violet-800",
                  )}
                >
                  {isRecording ? <Square size={15} /> : <Mic size={15} />}
                  {isRecording ? "Stop" : "Voice turn"}
                </Button>
                <Button type="submit">
                  <Send size={15} /> Send
                </Button>
              </div>
            </form>
          </div>
        </section>
      )}

      {activeTab === "ideas" && (
        <section className="space-y-5">
          {handoffNotice && (
            <div className="rounded-2xl border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-950">
              {handoffNotice}
            </div>
          )}

          <form
            onSubmit={handleCreateIdea}
            className="space-y-3 rounded-3xl border border-neutral-200 bg-white p-5 md:p-6"
          >
            <h2 className="text-lg font-semibold text-neutral-900">
              Add a story idea
            </h2>
            <div className="grid grid-cols-1 gap-3">
              <div>
                <label
                  htmlFor="new-idea-title"
                  className="block text-xs font-semibold uppercase tracking-wide text-neutral-500"
                >
                  Title
                </label>
                <input
                  id="new-idea-title"
                  type="text"
                  maxLength={160}
                  value={newTitle}
                  onChange={(event) => setNewTitle(event.target.value)}
                  placeholder="Short title for your story"
                  className="mt-1 w-full rounded-2xl border border-neutral-300 px-4 py-2.5 text-sm"
                />
              </div>
              <div>
                <label
                  htmlFor="new-idea-story"
                  className="block text-xs font-semibold uppercase tracking-wide text-neutral-500"
                >
                  Story
                </label>
                <textarea
                  id="new-idea-story"
                  rows={3}
                  maxLength={5000}
                  value={newStory}
                  onChange={(event) => setNewStory(event.target.value)}
                  placeholder="Capture your facts in your own words"
                  className="mt-1 w-full rounded-2xl border border-neutral-300 px-4 py-2.5 text-sm"
                />
              </div>
            </div>
            <Button type="submit">
              <BookmarkPlus size={16} /> Save idea
            </Button>
          </form>

          <div className="space-y-3">
            {ideas.length === 0 ? (
              <p className="rounded-3xl border border-dashed border-neutral-300 bg-white p-8 text-center text-sm text-neutral-600">
                No saved ideas yet. Start an interview or add one above.
              </p>
            ) : (
              ideas.map((item) => {
                const isEditing = editingId === item.id;
                return (
                  <article
                    key={item.id}
                    className="rounded-3xl border border-neutral-200 bg-white p-5 md:p-6"
                  >
                    {isEditing ? (
                      <div className="space-y-3">
                        <label className="sr-only" htmlFor={`edit-title-${item.id}`}>
                          Edit title
                        </label>
                        <input
                          id={`edit-title-${item.id}`}
                          type="text"
                          value={editTitle}
                          onChange={(event) => setEditTitle(event.target.value)}
                          className="w-full rounded-2xl border border-neutral-300 px-4 py-2 text-sm font-semibold"
                        />
                        <label className="sr-only" htmlFor={`edit-story-${item.id}`}>
                          Edit story
                        </label>
                        <textarea
                          id={`edit-story-${item.id}`}
                          rows={3}
                          value={editStory}
                          onChange={(event) => setEditStory(event.target.value)}
                          className="w-full rounded-2xl border border-neutral-300 px-4 py-2 text-sm"
                        />
                        <div className="flex flex-wrap gap-2">
                          <Button type="button" onClick={() => handleSaveEdit(item.id)}>
                            Save changes (v{editVersion + 1})
                          </Button>
                          <Button
                            type="button"
                            className="bg-neutral-200 text-neutral-900 hover:bg-neutral-300"
                            onClick={() => setEditingId(null)}
                          >
                            Cancel
                          </Button>
                        </div>
                      </div>
                    ) : (
                      <>
                        <div className="flex flex-wrap items-start justify-between gap-2">
                          <h3 className="text-base font-semibold text-neutral-950">
                            {item.title}
                          </h3>
                          <span className="rounded-full bg-neutral-100 px-3 py-1 text-xs text-neutral-600">
                            {item.language} · v{item.version}
                          </span>
                        </div>
                        <p className="mt-2 text-sm text-neutral-700">{item.story}</p>
                        <div className="mt-4 flex flex-wrap gap-2">
                          <Button
                            type="button"
                            className="bg-violet-700 hover:bg-violet-800"
                            onClick={() => handleHandoff(item)}
                          >
                            Convert to Express <ArrowRight size={15} />
                          </Button>
                          <Button
                            type="button"
                            className="bg-neutral-100 text-neutral-900 hover:bg-neutral-200"
                            onClick={() => startEdit(item)}
                          >
                            <Pencil size={14} /> Edit
                          </Button>
                          <Button
                            type="button"
                            className="bg-rose-50 text-rose-800 hover:bg-rose-100"
                            onClick={() => handleDeleteIdea(item)}
                          >
                            <Trash2 size={14} /> Delete
                          </Button>
                        </div>
                      </>
                    )}
                  </article>
                );
              })
            )}
          </div>
        </section>
      )}

      {activeTab === "multilingual" && (
        <LanguageVoiceControls
          sourceLanguage="en-IN"
          sourceApproved={sourceApproved}
          onToggleSourceApproved={setSourceApproved}
          sourceSegments={FIXTURE_SOURCE_SEGMENTS}
          targetLanguages={targetLanguages}
          onToggleTargetLanguage={handleToggleTargetLanguage}
          selectedVoice={selectedVoice}
          onSelectVoice={setSelectedVoice}
          localisedDrafts={localisedDrafts}
          onApproveDraft={handleApproveDraft}
          onTranslate={handleTranslate}
          onGenerateNarration={handleGenerateNarration}
          previews={previews}
          busyAction={busyAction}
        />
      )}
    </div>
  );
}
