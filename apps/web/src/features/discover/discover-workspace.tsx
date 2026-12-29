"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import Link from "next/link";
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
  Trash2,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { ApiError } from "@/lib/api";
import {
  BULBUL_LANGUAGES,
  BULBUL_VOICES,
  type LocalisedDraft,
  type NarrationPreview,
} from "@/features/multilingual/types";
import { LanguageVoiceControls } from "@/features/multilingual/language-voice-controls";
import { cn } from "@/lib/utils";
import {
  createIdea,
  deleteIdea,
  handoffIdea,
  getApprovedDiscoverSource,
  listIdeas,
  listInterviewTurns,
  listProjects,
  submitInterviewTurn,
  submitLocalisation,
  submitNarration,
  updateIdea,
} from "./client";
import type { Project } from "@/types/platform";
import type { DiscoverTab, IdeaItem, InterviewTurn, StorySuggestionWire } from "./types";

export function DiscoverWorkspace() {
  const [activeTab, setActiveTab] = useState<DiscoverTab>("interview");
  const [statusMessage, setStatusMessage] = useState<string>("");
  const [workspaceError, setWorkspaceError] = useState("");
  const [loadingWorkspace, setLoadingWorkspace] = useState(true);
  const [isSending, setIsSending] = useState(false);
  const [isRecording, setIsRecording] = useState(false);
  const [recordedAudio, setRecordedAudio] = useState<Blob | null>(null);
  const [audioPreviewUrl, setAudioPreviewUrl] = useState<string | null>(null);
  const recorderRef = useRef<MediaRecorder | null>(null);
  const recordingStreamRef = useRef<MediaStream | null>(null);
  const recordedChunksRef = useRef<Blob[]>([]);
  const audioPreviewRef = useRef<string | null>(null);
  const [project, setProject] = useState<Project | null>(null);
  const [expressProjectId, setExpressProjectId] = useState<string | null>(null);

  // Interview and Idea Bank state is loaded from the authenticated API.
  const [interviewLanguage, setInterviewLanguage] = useState("en-IN");
  const [turnText, setTurnText] = useState("");
  const [turns, setTurns] = useState<InterviewTurn[]>([]);

  // Idea Bank state
  const [ideas, setIdeas] = useState<IdeaItem[]>([]);
  const [newTitle, setNewTitle] = useState("");
  const [newStory, setNewStory] = useState("");
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editTitle, setEditTitle] = useState("");
  const [editStory, setEditStory] = useState("");
  const [editVersion, setEditVersion] = useState(1);
  const [handoffNotice, setHandoffNotice] = useState<string | null>(null);

  const [sources, setSources] = useState<Project[]>([]);
  const [sourceProject, setSourceProject] = useState<Project | null>(null);
  // Multilingual & narration state
  const [sourceApproved, setSourceApproved] = useState(false);
  const [multilingualSourceLanguage, setMultilingualSourceLanguage] = useState("en-IN");
  const [sourceSegments, setSourceSegments] = useState<Array<{ segment_id: string; text: string }>>([]);
  const [sourceRevisionId, setSourceRevisionId] = useState<string | null>(null);
  const [targetLanguages, setTargetLanguages] = useState<string[]>(["hi-IN"]);
  const [selectedVoice, setSelectedVoice] = useState("shubh");
  const [localisedDrafts, setLocalisedDrafts] = useState<LocalisedDraft[]>([]);
  const [previews, setPreviews] = useState<Record<string, NarrationPreview>>({});
  const [busyAction, setBusyAction] = useState<string | null>(null);

  useEffect(() => {
    if (!sourceProject) return;
    const controller = new AbortController();
    getApprovedDiscoverSource(sourceProject, controller.signal)
      .then((source) => {
        if (controller.signal.aborted) return;
        setSourceRevisionId(source?.revision.id ?? null);
        setSourceApproved(!!source?.approved);
        setMultilingualSourceLanguage(source?.language ?? "en-IN");
        setSourceSegments(source ? [{ segment_id: "body.text", text: source.text }] : []);
        setLocalisedDrafts(source ? [{
          base_revision_id: source.revision.id,
          revision_id: source.revision.id,
          source_language: source.language,
          target_language: source.language,
          segments: [{ segment_id: "body.text", text: source.text }],
          approved: source.approved,
          requires_approval: !source.approved,
        }] : []);
      })
      .catch(() => {
        if (!controller.signal.aborted) {
          setSourceApproved(false);
          setSourceSegments([]);
        }
      });
    return () => controller.abort();
  }, [sourceProject]);

  const latestPreviews = useRef(previews);
  useEffect(() => { latestPreviews.current = previews; }, [previews]);
  useEffect(() => () => {
    for (const preview of Object.values(latestPreviews.current)) {
      if (preview.audio_url?.startsWith("blob:")) URL.revokeObjectURL(preview.audio_url);
    }
  }, []);

  function announce(message: string) {
    setStatusMessage(message);
  }

  useEffect(() => {
    const controller = new AbortController();
    async function load() {
      try {
        const projects = await listProjects(controller.signal);
        const discover = projects.find((item) => item.mode === "discover");
        const express = projects.find((item) => item.mode === "express");
        const available = projects.filter((item) => item.head_revision_id && item.mode !== "perform");
        setSources(available);
        setSourceProject(available.find((item) => item.id === discover?.id) ?? available[0] ?? null);
        setProject(discover ?? null);
        setExpressProjectId(express?.id ?? null);
        if (discover) {
          const [savedIdeas, messages] = await Promise.all([
            listIdeas(controller.signal),
            listInterviewTurns(discover.id, controller.signal),
          ]);
          if (!controller.signal.aborted) {
            setIdeas(savedIdeas);
            setTurns(messages);
          }
        }
      } catch (error) {
        if (!controller.signal.aborted) {
          setWorkspaceError(
            error instanceof ApiError && error.status === 404
              ? "This workspace is unavailable. Refresh or select an active project."
              : "Could not load your private Discover workspace. Check the API and try again.",
          );
        }
      } finally {
        if (!controller.signal.aborted) setLoadingWorkspace(false);
      }
    }
    void load();
    return () => controller.abort();
  }, []);

  useEffect(
    () => () => {
      if (recorderRef.current?.state === "recording") recorderRef.current.stop();
      recorderRef.current = null;
      recordingStreamRef.current?.getTracks().forEach((track) => track.stop());
      if (audioPreviewRef.current) URL.revokeObjectURL(audioPreviewRef.current);
    },
    [],
  );

  function explainError(error: unknown, fallback: string) {
    if (error instanceof ApiError && error.detail?.code === "stale_revision")
      return "Your project changed in another tab. Refresh and try again.";
    if (error instanceof ApiError && error.status === 404)
      return "This workspace is unavailable. Refresh or select an active project.";
    if (error instanceof DOMException && error.name === "AbortError") return "The request timed out. Check project activity before retrying.";
    return fallback;
  }

  function clearRecordedAudio() {
    if (audioPreviewRef.current) URL.revokeObjectURL(audioPreviewRef.current);
    audioPreviewRef.current = null;
    setAudioPreviewUrl(null);
    setRecordedAudio(null);
  }

  async function handleSendTurn(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const cleaned = turnText.trim();
    const audio = recordedAudio;
    if (!cleaned && !audio) {
      announce("Type a reply or record a voice turn before sending.");
      return;
    }
    if (!project) {
      announce("Create a Discover project first.");
      return;
    }
    setIsSending(true);
    announce("Sending your reply to the private interview...");
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 90_000);
    try {
      const job = await submitInterviewTurn(
        project,
        audio ? undefined : cleaned,
        interviewLanguage,
        controller.signal,
        audio ?? undefined,
      );
      const messages = await listInterviewTurns(project.id, controller.signal);
      const suggestions = (job.result?.idea_suggestions ?? []).map(
        (suggestion, index): StorySuggestionWire => {
          if (typeof suggestion !== "string") return suggestion;
          return {
            id: `${job.id}-${index}`,
            title: suggestion.split(/[.!?\n]/, 1)[0].slice(0, 100) || "Story idea",
            story: suggestion,
            language: interviewLanguage,
            source_quotes: [],
            grounded: !(job.result?.flags?.length),
          };
        },
      );
      const assistantId = job.result?.message_ids?.[1];
      setTurns(
        messages.map((message) =>
          message.id === assistantId
            ? {
                ...message,
                suggestions,
                flags: (job.result?.flags ?? []).map((flag) => ({
                  ...flag,
                  suggestion: flag.suggestion ?? undefined,
                })),
                warnings: job.result?.warnings ?? [],
              }
            : message,
        ),
      );
      setTurnText("");
      clearRecordedAudio();
      announce("Interview reply saved.");
    } catch (error) {
      announce(explainError(error, "The interview could not be completed."));
    } finally {
      clearTimeout(timeout);
      setIsSending(false);
    }
  }

  async function handleToggleRecord() {
    const recorder = recorderRef.current;
    if (recorder?.state === "recording") {
      recorder.stop();
      setIsRecording(false);
      return;
    }
    if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder) {
      announce("This browser does not support voice recording. Type your reply instead.");
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      recordingStreamRef.current = stream;
      const supportedMime = ["audio/webm;codecs=opus", "audio/ogg;codecs=opus", "audio/mp4"]
        .find((mime) => MediaRecorder.isTypeSupported(mime));
      const recorder = supportedMime
        ? new MediaRecorder(stream, { mimeType: supportedMime })
        : new MediaRecorder(stream);
      recorderRef.current = recorder;
      recordedChunksRef.current = [];
      clearRecordedAudio();
      setTurnText("");
      recorder.addEventListener("dataavailable", (event) => {
        if (event.data.size) recordedChunksRef.current.push(event.data);
      });
      recorder.addEventListener("stop", () => {
        const blob = new Blob(recordedChunksRef.current, {
          type: recorder.mimeType || "audio/webm",
        });
        stream.getTracks().forEach((track) => track.stop());
        if (recorderRef.current !== recorder) return;
        recorderRef.current = null;
        recordingStreamRef.current = null;
        setIsRecording(false);
        if (blob.size) {
          audioPreviewRef.current = URL.createObjectURL(blob);
          setAudioPreviewUrl(audioPreviewRef.current);
          setRecordedAudio(blob);
          announce("Voice recording ready. Send it when you’re ready, or clear it to start over.");
        } else {
          announce("No audio was captured. Try recording again or type your reply.");
        }
      }, { once: true });
      recorder.start();
      const stopTimer = window.setTimeout(() => {
        if (recorder.state === "recording") recorder.stop();
      }, 29000);
      recorder.addEventListener("stop", () => window.clearTimeout(stopTimer), { once: true });
      setIsRecording(true);
      announce("Recording on this device. Stop when you’re ready to review and send it.");
    } catch {
      recordingStreamRef.current?.getTracks().forEach((track) => track.stop());
      recordingStreamRef.current = null;
      recorderRef.current = null;
      announce("Could not start recording. Check microphone permission or type your reply.");
    }
  }

  async function handleSaveSuggestion(suggestion: StorySuggestionWire) {
    if (!project) return announce("Create a Discover project first.");
    try {
      const item = await createIdea(project.id, {
        title: suggestion.title,
        story: suggestion.story,
        language: suggestion.language,
      });
      setIdeas((prev) => [item, ...prev]);
      setActiveTab("ideas");
      announce(`Saved "${suggestion.title}" to your Idea Bank.`);
    } catch (error) {
      announce(explainError(error, "Could not save the idea."));
    }
  }

  async function handleCreateIdea(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const title = newTitle.trim();
    const story = newStory.trim();
    if (!title || !story) {
      announce("Provide both a title and a story before saving.");
      return;
    }
    if (!project) return announce("Create a Discover project first.");
    try {
      const item = await createIdea(project.id, {
        title,
        story,
        language: interviewLanguage,
      });
      setIdeas((prev) => [item, ...prev]);
      setNewTitle("");
      setNewStory("");
      announce(`Saved "${title}" to your Idea Bank.`);
    } catch (error) {
      announce(explainError(error, "Could not save the idea."));
    }
  }

  function startEdit(item: IdeaItem) {
    setEditingId(item.id);
    setEditTitle(item.title);
    setEditStory(item.story);
    setEditVersion(item.version);
  }

  async function handleSaveEdit(ideaId: string) {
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
    try {
      const updated = await updateIdea(ideaId, editVersion, { title, story });
      setIdeas((prev) => prev.map((item) => (item.id === ideaId ? updated : item)));
      setEditingId(null);
      announce(`Updated "${title}" (version ${updated.version}).`);
    } catch (error) {
      announce(explainError(error, "Could not update the idea."));
    }
  }

  async function handleDeleteIdea(item: IdeaItem) {
    try {
      await deleteIdea(item.id);
      setIdeas((prev) => prev.filter((entry) => entry.id !== item.id));
      if (editingId === item.id) setEditingId(null);
      announce(`Removed "${item.title}" from your Idea Bank.`);
    } catch (error) {
      announce(explainError(error, "Could not remove the idea."));
    }
  }

  async function handleHandoff(item: IdeaItem) {
    if (!expressProjectId) {
      announce("Create an Express project before converting an idea.");
      return;
    }
    try {
      await handoffIdea(item.id, expressProjectId);
      setHandoffNotice(
        `"${item.title}" is ready in the Idea Bank. Open Express and select it there; source Discover recordings remain private.`,
      );
      announce(`Checked the Express handoff for "${item.title}".`);
    } catch (error) {
      announce(explainError(error, "Could not prepare the Express handoff."));
    }
  }

  function handleToggleTargetLanguage(code: string) {
    setTargetLanguages((prev) => (prev.includes(code) ? [] : [code]));
  }

  async function handleTranslate() {
    if (!sourceProject || !sourceApproved || !sourceRevisionId || targetLanguages.length === 0) return;
    const targetLanguage = targetLanguages[0];
    const controller = new AbortController();
    setBusyAction("translate");
    try {
      const draft = await submitLocalisation(
        sourceProject,
        sourceRevisionId,
        multilingualSourceLanguage,
        targetLanguage,
        controller.signal,
      );
      const updated = { ...sourceProject, head_revision_id: draft.revision_id ?? null };
      setSourceProject(updated);
      setSources((items) => items.map((item) => item.id === updated.id ? updated : item));
      if (project?.id === updated.id) setProject(updated);
      setLocalisedDrafts((prev) => [draft, ...prev.filter((item) => item.target_language !== targetLanguage)]);
      setPreviews((prev) => {
        const old = prev[targetLanguage]?.audio_url;
        if (old?.startsWith("blob:")) URL.revokeObjectURL(old);
        const next = { ...prev };
        delete next[targetLanguage];
        return next;
      });
      announce(`Translation saved as a new unapproved ${targetLanguage} revision. Review and approve it in Studio before narration.`);
    } catch (error) {
      announce(explainError(error, "Could not translate this approved revision."));
    } finally {
      setBusyAction(null);
    }
  }

  async function handleRefreshApprovals() {
    if (!sourceProject) return;
    try {
      const source = await getApprovedDiscoverSource(sourceProject);
      if (!source) return;
      setSourceRevisionId(source.revision.id);
      setSourceApproved(source.approved);
      setMultilingualSourceLanguage(source.language);
      setSourceSegments([{ segment_id: "body.text", text: source.text }]);
      setLocalisedDrafts((prev) => prev.map((draft) => ({
        ...draft,
        approved: draft.revision_id === source.revision.id && source.approved,
        requires_approval: !(draft.revision_id === source.revision.id && source.approved),
      })));
      announce(source.approved ? "Studio approval confirmed for the current revision." : "The current revision still needs Studio review and approval.");
    } catch (error) {
      announce(explainError(error, "Could not check Studio approval."));
    }
  }

  async function handleGenerateNarration(targetLanguage: string) {
    const draft = localisedDrafts.find((item) => item.target_language === targetLanguage);
    if (!sourceProject || !draft?.revision_id || !draft.approved) return;
    setBusyAction(`narrate:${targetLanguage}`);
    const voiceMeta =
      BULBUL_VOICES.find((voice) => voice.id === selectedVoice) ?? BULBUL_VOICES[0];
    try {
      const result = await submitNarration(sourceProject, draft.revision_id, voiceMeta.id, new AbortController().signal);
      setPreviews((prev) => {
        const old = prev[targetLanguage]?.audio_url;
        if (old?.startsWith("blob:")) URL.revokeObjectURL(old);
        return { ...prev, [targetLanguage]: {
          revision_id: draft.revision_id!, language: targetLanguage, voice: voiceMeta.id,
          model: voiceMeta.model, mime: "audio/wav", duration_ms: null,
          audio_url: result.audioUrl, warnings: result.warnings, is_fixture: false,
        } };
      });
      announce(`Private narration is ready for ${targetLanguage}. Caption timing still needs Studio review.`);
    } catch (error) {
      announce(explainError(error, "Could not generate narration."));
    } finally {
      setBusyAction(null);
    }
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
              Talk through your experiences, save story ideas to your private
              Idea Bank, and translate approved scripts and preview narration.
            </p>
          </div>
          <div className="max-w-sm rounded-2xl border border-violet-200 bg-white p-3 text-xs text-neutral-800">
            {loadingWorkspace ? (
              <p role="status">Loading your private workspace…</p>
            ) : project ? (
              <p>
                Connected to <strong>{project.title}</strong>
              </p>
            ) : (
              <p>
                No Discover project yet. <Link className="underline" href="/projects">Create one</Link> to save your work.
              </p>
            )}
          </div>
        </div>
      </header>

      {workspaceError && (
        <p role="alert" className="rounded-xl border border-amber-300 bg-amber-50 p-3 text-sm text-amber-950">
          {workspaceError}
        </p>
      )}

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
            <p className="text-xs text-neutral-500">
              Record up to 29 seconds. Audio uploads only when you send it.
            </p>
          </div>

          <div className="space-y-3 rounded-3xl border border-neutral-200 bg-white p-5 md:p-6">
            {!turns.length && !loadingWorkspace && (
              <p className="rounded-xl bg-neutral-50 p-4 text-sm text-neutral-600">
                Start with a memory, opinion, or something you made.
              </p>
            )}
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
                  onClick={() => void handleToggleRecord()}
                  disabled={isSending}
                  className={isRecording ? "bg-rose-600 hover:bg-rose-700" : ""}
                >
                  <Mic size={15} /> {isRecording ? "Stop recording" : "Record voice"}
                </Button>
                <Button type="submit" disabled={!project || isSending || isRecording}>
                  <Send size={15} /> {isSending ? "Waiting for interview…" : "Send"}
                </Button>
              </div>
            </form>
            {recordedAudio && (
              <div className="space-y-2 rounded-xl border border-violet-200 bg-violet-50 p-3 text-sm text-violet-950">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span>Review your voice turn ({Math.ceil(recordedAudio.size / 1024)} KB). It uploads only when sent.</span>
                  <Button type="button" onClick={clearRecordedAudio} disabled={isSending}>
                    Discard recording
                  </Button>
                </div>
                {audioPreviewUrl && <audio controls preload="metadata" src={audioPreviewUrl} className="w-full" />}
              </div>
            )}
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
            <Button type="submit" disabled={!project}>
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
                            Prepare Express handoff <ArrowRight size={15} />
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
        <section>
          {loadingWorkspace ? <p role="status">Loading scripts…</p> : !sourceProject ? (
            <p>Save a post or faceless script in <Link className="underline" href="/studio">Studio</Link> to begin.</p>
          ) : <>
          <label className="mb-4 block font-medium">Script project
            <select className="mt-2 block w-full rounded-xl border p-3" value={sourceProject.id}
              disabled={!!busyAction}
              onChange={(event) => {
                if (event.target.value === sourceProject.id) return;
                setSourceApproved(false);
                setSourceSegments([]);
                setLocalisedDrafts([]);
                Object.values(previews).forEach((item) => { if (item.audio_url) URL.revokeObjectURL(item.audio_url); });
                setPreviews({});
                setSourceProject(sources.find((item) => item.id === event.target.value) ?? null);
              }}>
              {sources.map((item) => <option key={item.id} value={item.id}>{item.title}</option>)}
            </select>
          </label>
          <LanguageVoiceControls
            sourceLanguage={multilingualSourceLanguage}
            sourceApproved={sourceApproved}
            studioHref={`/projects/${sourceProject.id}/studio`}
            sourceSegments={sourceSegments}
            targetLanguages={targetLanguages}
            onToggleTargetLanguage={handleToggleTargetLanguage}
            selectedVoice={selectedVoice}
            onSelectVoice={setSelectedVoice}
            localisedDrafts={localisedDrafts}
            onRefreshApprovals={handleRefreshApprovals}
            onTranslate={handleTranslate}
            onGenerateNarration={handleGenerateNarration}
            previews={previews}
            busyAction={busyAction}
          />
          </>}
        </section>
      )}
    </div>
  );
}
