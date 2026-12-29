"use client";

import { useEffect, useRef, useState } from "react";
import {
  AudioLines,
  Check,
  ChevronRight,
  Languages,
  Lightbulb,
  LoaderCircle,
  Mic,
  Pause,
  PenLine,
  Play,
  Square,
  X,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { PersonalityPanel } from "../personality/personality-panel";
import { preview as fixture, profileClient } from "../personality/client";
import { DraftWorkspace } from "./draft-workspace";
import { privateApi, supabase } from "@/lib/auth";
import { ApiError } from "@/lib/api";
import { languages, transcription, wait } from "./transcription";
import { useRecording } from "./use-recording";

const prompts = [
  "What happened?",
  "What surprised you?",
  "Why does it matter to you?",
];

function Wave({ stream, paused }: { stream?: MediaStream; paused: boolean }) {
  const canvas = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const ctx = canvas.current!.getContext("2d");
    if (!ctx) return;
    const audio =
      stream && !paused && window.AudioContext ? new AudioContext() : null;
    const analyser = audio?.createAnalyser();
    if (stream && analyser)
      audio?.createMediaStreamSource(stream).connect(analyser);
    const samples = new Uint8Array(512);
    let frame = 0;
    function draw() {
      if (!ctx) return;
      ctx.clearRect(0, 0, 640, 92);
      analyser?.getByteTimeDomainData(samples);
      for (let i = 0; i < 80; i++) {
        const wave = Math.abs(Math.sin(i * 0.24) * Math.cos(i * 0.11));
        const peak = Math.max(
          ...samples.subarray(i * 6, i * 6 + 6).map((v) => Math.abs(v - 128)),
        );
        const h =
          6 + (analyser ? Math.min(82, peak * 2) : paused ? 0 : wave * 69);
        ctx.fillStyle = analyser ? "#5135c9" : "#8875df";
        ctx.beginPath();
        ctx.roundRect(i * 8 + 1, 46 - h / 2, 5, h, 3);
        ctx.fill();
      }
      if (analyser) frame = requestAnimationFrame(draw);
    }
    draw();
    return () => {
      cancelAnimationFrame(frame);
      void audio?.close();
    };
  }, [stream, paused]);
  return (
    <canvas
      aria-hidden
      ref={canvas}
      width={640}
      height={92}
      className="h-14 w-full"
    />
  );
}

function Playback({ clip }: { clip: Blob }) {
  const player = useRef<HTMLAudioElement>(null);
  useEffect(() => {
    const url = URL.createObjectURL(clip);
    player.current!.src = url;
    return () => URL.revokeObjectURL(url);
  }, [clip]);
  return (
    <audio
      ref={player}
      aria-label="Original recording"
      className="w-full min-w-0"
      controls
    />
  );
}

function problem(reason: unknown) {
  if (reason instanceof ApiError) {
    if (reason.status === 401)
      return "Sign in to transcribe. Keep this tab open to preserve your recording.";
    if (reason.status === 403 || reason.status === 404)
      return "This private project or transcription service is unavailable.";
    if (reason.status === 409)
      return "Audio is not ready. Wait a moment and try again.";
    if (reason.status === 429)
      return "Too many requests. Wait before trying again.";
  }
  if (reason instanceof Error) {
    if (reason.message === "empty_speech")
      return "No speech detected. Try a clearer recording or type below.";
    if (reason.message === "unsupported_media")
      return "Check the recording format and 30-second limit.";
    if (reason.message === "cancelled") return "Transcription cancelled.";
    if (reason.message === "provider_timeout")
      return "Transcription timed out. Check before retrying.";
  }
  return "Couldn’t transcribe. Your recording is still here. Try again or type below.";
}

export function ExpressWorkspace() {
  const [generation, reset] = useState(0);
  useEffect(() => {
    if (fixture) return;
    let owner: string | null | undefined;
    const subscription = supabase()?.auth.onAuthStateChange(
      (event, session) => {
        const next = session?.user.id ?? null;
        if (event === "SIGNED_OUT" || (owner !== undefined && owner !== next)) {
          reset((previous) => previous + 1);
        }
        owner = next;
      },
    ).data.subscription;
    return () => subscription?.unsubscribe();
  }, []);
  return <PrivateWorkspace key={generation} />;
}

function PrivateWorkspace() {
  const [profiles] = useState(profileClient);
  const mic = useRecording();
  const [language, setLanguage] = useState("en-IN");
  const [text, setText] = useState("");
  const [progress, setProgress] = useState("");
  const [error, setError] = useState("");
  const [pending, setPending] = useState("");
  const [sourceProject, setSourceProject] = useState<string>();
  const [sample, setSample] = useState(false);
  const [prompt, setPrompt] = useState(0);
  const [answer, setAnswer] = useState("");
  const [review, setReview] = useState(false);
  const editor = useRef<HTMLTextAreaElement>(null);
  const operation = useRef<ReturnType<typeof transcription> | null>(null);
  const controller = useRef<AbortController | null>(null);
  const active = mic.phase !== "idle";
  const paused = mic.phase === "paused";
  const busy = !!progress;
  useEffect(
    () => () => {
      controller.current?.abort();
    },
    [],
  );

  function append(value: string) {
    setText((t) => [t.trimEnd(), value.trim()].filter(Boolean).join("\n\n"));
    setReview(false);
  }

  async function transcribe() {
    if (!mic.clip || controller.current) return;
    const request = new AbortController();
    controller.current = request;
    setError("");
    setPending("");
    try {
      let result: string;
      if (fixture) {
        setProgress("Loading sample…");
        await wait(850, request.signal);
        result =
          language === "hi-IN"
            ? "आज मैंने पहली बार मंच पर अपनी कहानी सुनाई।"
            : language === "kn-IN"
              ? "ಇಂದು ನಾನು ಮೊದಲ ಬಾರಿಗೆ ವೇದಿಕೆಯ ಮೇಲೆ ನನ್ನ ಕಥೆಯನ್ನು ಹೇಳಿದೆ."
              : "Today I told my story on stage for the first time.";
        setSample(true);
      } else {
        operation.current ??= transcription(privateApi, mic.clip, language);
        result = await operation.current.run(request.signal, setProgress);
      }
      if (!request.signal.aborted) {
        if (editor.current?.value.trim()) setPending(result);
        else {
          setSourceProject(operation.current?.projectId());
          setText(result);
          setReview(false);
          editor.current?.focus();
        }
      }
    } catch (reason) {
      if (!request.signal.aborted) setError(problem(reason));
      else if (reason instanceof Error && reason.message === "cancel_failed")
        setError("Couldn’t confirm cancellation. The job may still finish.");
    } finally {
      if (controller.current === request) {
        setProgress("");
        controller.current = null;
      }
    }
  }
  function cancel() {
    const request = controller.current;
    if (!request) return;
    setProgress("Cancelling…");
    request.abort();
  }
  const seconds = Math.floor(mic.elapsed / 1000);
  const label =
    mic.phase === "asking"
      ? "Waiting for microphone permission…"
      : paused
        ? "Paused"
        : mic.phase === "recording"
          ? "Recording"
          : mic.phase === "stopping"
            ? "Finishing recording…"
            : mic.clip
              ? "Your recording"
              : "Record a thought";
  const finished = mic.clip && !active;
  return (
    <section className="mx-auto max-w-4xl">
      <header className="mb-7 flex flex-wrap items-end justify-between gap-5">
        <div>
          <h1 className="text-5xl font-semibold tracking-[-.055em]">Express</h1>
          <p className="mt-3 text-neutral-600">
            Speak or type in your own language. Edit every word.
          </p>
        </div>
        <label className="flex items-center gap-2 rounded-full border border-neutral-300 bg-white px-4 py-3 text-sm font-medium">
          <Languages size={18} aria-hidden />
          <select
            aria-label="Language"
            className="bg-transparent"
            disabled={active || busy || !!pending}
            value={language}
            onChange={(e) => {
              setLanguage(e.target.value);
              setReview(false);
              operation.current = null;
              setError("");
            }}
          >
            {Object.entries(languages).map(([tag, name]) => (
              <option key={tag} value={tag + "-IN"}>
                {name}
              </option>
            ))}
          </select>
        </label>
      </header>
      <PersonalityPanel text={text} language={language} client={profiles} />
      <section
        aria-label="Voice input"
        className="rounded-3xl bg-[#e2ddff] p-5 sm:p-8"
      >
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2
            className="flex items-center gap-2 text-lg font-semibold tracking-tight"
            aria-live="polite"
          >
            <AudioLines size={21} />
            {label}
          </h2>
          <span className="whitespace-nowrap text-sm font-medium tabular-nums">
            0:{String(seconds).padStart(2, "0")}{" "}
            <span className="text-neutral-600">/ 0:30</span>
          </span>
        </div>
        {finished && mic.takes.length > 1 && (
          <label className="mt-3 flex items-center gap-2 text-sm">
            Original audio
            <select
              className="rounded-lg bg-white px-3 py-2"
              disabled={busy || !!pending}
              value={mic.selected}
              onChange={(e) => {
                mic.select(Number(e.target.value));
                operation.current = null;
                setError("");
              }}
            >
              {mic.takes.map((_, index) => (
                <option key={index} value={index}>
                  Take {index + 1}
                </option>
              ))}
            </select>
          </label>
        )}
        <div className="mx-auto my-6 max-w-lg">
          {finished ? (
            <Playback clip={mic.clip!} />
          ) : (
            <Wave stream={mic.stream} paused={paused} />
          )}
        </div>
        <div className="flex flex-wrap items-center justify-center gap-3">
          {mic.phase === "asking" ? (
            <Button onClick={mic.reset}>Cancel</Button>
          ) : active ? (
            <>
              <Button
                disabled={mic.phase === "stopping"}
                onClick={mic.pause}
                className="bg-white text-black hover:bg-violet-50"
              >
                {paused ? <Play size={17} /> : <Pause size={17} />}
                {paused ? "Resume" : "Pause"}
              </Button>
              <Button disabled={mic.phase === "stopping"} onClick={mic.stop}>
                <Square size={14} fill="currentColor" />
                Stop
              </Button>
            </>
          ) : busy ? (
            <Button disabled={progress === "Cancelling…"} onClick={cancel}>
              <X size={16} />
              Cancel
            </Button>
          ) : (
            <>
              {finished && (
                <Button
                  onClick={transcribe}
                  disabled={!!pending}
                  className="bg-[#5135c9] hover:bg-violet-800"
                >
                  <AudioLines size={18} />
                  {fixture ? "Load sample transcript" : "Transcribe"}
                </Button>
              )}
              <Button
                disabled={!!pending}
                className={
                  finished
                    ? "bg-white text-black hover:bg-violet-50"
                    : "bg-[#5135c9] hover:bg-violet-800"
                }
                onClick={() => {
                  setError("");
                  operation.current = null;
                  void mic.start();
                }}
              >
                <Mic size={18} />
                {finished ? "Record again" : "Start recording"}
              </Button>
              {!finished && (
                <Button
                  className="bg-white text-black hover:bg-violet-50"
                  onClick={() => editor.current?.focus()}
                >
                  <PenLine size={16} />
                  Type instead
                </Button>
              )}
            </>
          )}
        </div>
        <div
          role="status"
          className="mt-4 text-center text-sm text-neutral-700"
        >
          {busy ? (
            <span className="inline-flex items-center gap-2">
              <LoaderCircle size={16} className="animate-spin" />
              {progress}
            </span>
          ) : fixture ? (
            <span>
              <strong>DEV FIXTURE</strong> · Audio stays here. Sample text is{" "}
              {language === "hi-IN"
                ? "Hindi"
                : language === "kn-IN"
                  ? "Kannada"
                  : "English"}
              .
            </span>
          ) : (
            "Transcribe sends audio to your private project and Saaras."
          )}
        </div>
        {(mic.error || error) && (
          <p
            role="alert"
            className="mt-3 text-center text-sm font-semibold text-red-900"
          >
            {mic.error || error}
          </p>
        )}
      </section>
      <section className="mt-5 rounded-3xl border border-neutral-200 bg-white p-5 sm:p-8">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-xl font-semibold tracking-tight">
            <label htmlFor="thought">Your words</label>
          </h2>
          <span className="text-xs text-neutral-600">
            {sample ? "DEV FIXTURE · " : ""}Only in this tab
          </span>
        </div>
        {pending && (
          <div className="mb-4 rounded-xl bg-violet-50 p-4">
            <p className="text-xs font-semibold">
              {fixture ? "DEV FIXTURE · Sample transcript" : "Transcript ready"}
            </p>
            <p dir="auto" className="my-3 whitespace-pre-wrap wrap-anywhere">
              {pending}
            </p>
            <Button
              onClick={() => {
                append(pending);
                setSourceProject(
                  (current) => current ?? operation.current?.projectId(),
                );
                setPending("");
              }}
            >
              Add to my words
            </Button>
            <button
              className="ml-3 text-sm underline"
              onClick={() => setPending("")}
            >
              Dismiss
            </button>
          </div>
        )}
        <textarea
          id="thought"
          dir="auto"
          lang={language}
          ref={editor}
          rows={5}
          value={text}
          onChange={(e) => {
            setText(e.target.value);
            setReview(false);
            if (!e.target.value) setSample(false);
            if (!e.target.value) setSourceProject(undefined);
          }}
          placeholder="Start typing here, or edit your transcript after recording…"
          className="block w-full resize-y rounded-xl border border-neutral-300 p-4 text-lg leading-relaxed placeholder:text-neutral-500"
        />
        <p className="mt-2 text-sm text-neutral-600">
          Check names, dates and numbers. Your original audio stays unchanged.
        </p>
        <div className="mt-6 border-t border-neutral-200 pt-5">
          <div className="flex items-center justify-between gap-3">
            <label
              htmlFor="context"
              className="flex items-center gap-2 font-medium"
            >
              <Lightbulb className="shrink-0 text-violet-700" size={19} />
              {prompts[prompt]}
            </label>
            <button
              disabled={!!answer.trim()}
              className="flex shrink-0 items-center text-sm font-semibold text-violet-800 disabled:opacity-40"
              onClick={() => setPrompt((prompt + 1) % prompts.length)}
            >
              Next prompt
              <ChevronRight size={16} />
            </button>
          </div>
          <div className="mt-3 flex flex-wrap gap-2">
            <input
              id="context"
              dir="auto"
              className="min-w-0 grow rounded-xl border border-neutral-300 px-4 py-3"
              value={answer}
              onChange={(e) => setAnswer(e.target.value)}
              placeholder="Add a detail (optional)"
            />
            <Button
              disabled={!answer.trim()}
              onClick={() => {
                append(answer);
                setAnswer("");
                setPrompt((prompt + 1) % prompts.length);
              }}
            >
              Add detail
            </Button>
          </div>
        </div>
        <div className="mt-5 flex flex-wrap items-center justify-between gap-3">
          <span className="text-sm text-neutral-600">
            {text.trim() ? text.trim().split(/\s+/).length : 0} words
          </span>
          <Button
            disabled={
              !text.trim() || !!answer.trim() || busy || !!pending || active
            }
            onClick={() => setReview(!review)}
          >
            {review ? <Check size={17} /> : <PenLine size={16} />}
            {review ? "Reviewed · Undo" : "Mark as reviewed"}
          </Button>
        </div>
      </section>
      <DraftWorkspace
        sourceProject={sourceProject}
        source={text}
        language={language}
        reviewed={review && !active && !busy && !pending && !answer.trim()}
        profiles={profiles}
        sample={sample}
      />
    </section>
  );
}
