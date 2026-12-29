"use client";
import { useEffect, useRef, useState } from "react";

type Phase = "idle" | "asking" | "recording" | "paused" | "stopping";
const limit = 30000;
function close(stream: MediaStream) {
  stream.getTracks().forEach((t) => t.stop());
}

export function useRecording() {
  const [phase, setPhase] = useState<Phase>("idle");
  const [error, setError] = useState("");
  const [takes, setTakes] = useState<{ blob: Blob; duration: number }[]>([]);
  const [selected, select] = useState(0);
  const [elapsed, setElapsed] = useState(0);
  const [stream, setStream] = useState<MediaStream>();
  const session = useRef(0);
  const recorder = useRef<MediaRecorder | null>(null);
  const timer = useRef<number | undefined>(undefined);
  const started = useRef(0);
  const previous = useRef(0);

  function release() {
    clearInterval(timer.current);
    const device = recorder.current;
    recorder.current = null;
    if (device) {
      device.onstop = device.onerror = device.ondataavailable = null;
      close(device.stream);
    }
  }
  useEffect(
    () => () => {
      session.current++;
      release();
    },
    [],
  );

  function stop() {
    const device = recorder.current;
    if (!device || device.state === "inactive") return;
    if (device.state === "recording")
      previous.current += performance.now() - started.current;
    clearInterval(timer.current);
    setPhase("stopping");
    device.stop();
  }
  function tick() {
    const duration = previous.current + performance.now() - started.current;
    setElapsed(Math.min(limit, duration));
    // Leave headroom for the final encoded audio frame before the REST limit.
    if (duration >= limit - 250) stop();
  }
  function resumeClock() {
    started.current = performance.now();
    timer.current = window.setInterval(tick, 100);
  }
  function pause() {
    const device = recorder.current;
    if (device?.state === "recording") {
      device.pause();
      previous.current += performance.now() - started.current;
      clearInterval(timer.current);
      setPhase("paused");
    } else if (device?.state === "paused") {
      device.resume();
      resumeClock();
      setPhase("recording");
    }
  }
  function reset() {
    session.current++;
    release();
    setError("");
    setElapsed(0);
    setStream(undefined);
    setPhase("idle");
  }
  async function start() {
    reset();
    const id = session.current;
    setPhase("asking");
    let input: MediaStream | undefined;
    try {
      if (
        !navigator.mediaDevices?.getUserMedia ||
        typeof MediaRecorder === "undefined"
      )
        throw new Error();
      input = await navigator.mediaDevices.getUserMedia({ audio: true });
      if (session.current !== id) {
        close(input);
        return;
      }
      const mimeType = [
        "audio/webm;codecs=opus",
        "audio/mp4",
        "audio/ogg;codecs=opus",
      ].find((t) => MediaRecorder.isTypeSupported(t));
      if (!mimeType) throw new Error();
      const device = new MediaRecorder(input, { mimeType });
      recorder.current = device;
      const chunks: Blob[] = [];
      device.ondataavailable = (e) => {
        if (e.data.size) chunks.push(e.data);
      };
      device.onstop = () => {
        const audio = new Blob(chunks, { type: mimeType.split(";")[0] });
        release();
        setPhase("idle");
        setStream(undefined);
        if (audio.size) {
          const duration = previous.current;
          select(takes.length);
          setTakes((all) => [
            ...all,
            { blob: audio, duration: Math.min(duration, limit) },
          ]);
        } else setError("No audio captured. Try again or type below.");
      };
      device.onerror = () => {
        reset();
        setError("Recording interrupted. Try again or type below.");
      };
      device.start(250);
      previous.current = 0;
      resumeClock();
      setStream(input);
      setPhase("recording");
    } catch (reason) {
      if (input) close(input);
      if (session.current !== id) return;
      reset();
      setError(
        reason instanceof DOMException && reason.name === "NotAllowedError"
          ? "Microphone access denied. Type below or allow the microphone and try again."
          : "Microphone unavailable. Check your device or type below.",
      );
    }
  }
  return {
    phase,
    error,
    elapsed: phase === "idle" ? (takes[selected]?.duration ?? 0) : elapsed,
    clip: takes[selected]?.blob,
    takes,
    selected,
    select,
    stream,
    start,
    stop,
    pause,
    reset,
  };
}
