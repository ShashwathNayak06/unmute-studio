"use client";

import { MixReview } from "./mix-review";
import { useEffect, useMemo, useRef, useState } from "react";
import {
  AudioLines,
  Check,
  FileAudio,
  FileVideo2,
  Music2,
  Plus,
  Upload,
  X,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { privateApi } from "@/lib/auth";
import type { Asset, Page, Project } from "@/types/platform";

type TrackRole = "video" | "vocal" | "instrumental" | "other";
type LocalTrack = {
  key: string;
  file: File;
  role: TrackRole;
  asset?: Asset;
  error?: string;
};
type Ratio = "9:16" | "1:1" | "4:5" | "16:9";

const roleLabels: Record<TrackRole, string> = {
  video: "Video",
  vocal: "Vocal",
  instrumental: "Instrumental",
  other: "Other audio",
};
const maxBytes = 32 * 1024 * 1024;

export function PerformWorkspace() {
  const picker = useRef<HTMLInputElement>(null);
  const [tracks, setTracks] = useState<LocalTrack[]>([]);
  const [choices, setChoices] = useState<Project[]>([]);
  const [project, setProject] = useState<Project | null>(null);
  const [loading, setLoading] = useState(false);
  const [message, setMessage] = useState(
    "Choose performance media to begin. Original files stay private.",
  );
  const [offset, setOffset] = useState(0);
  const [ratio, setRatio] = useState<Ratio>("9:16");
  const [enhance, setEnhance] = useState(true);
  const [auto, automatic] = useState(true);

  useEffect(() => {
    let current = true;
    privateApi<Page<Project>>("/projects?limit=100")
      .then((result) => {
        if (current)
          setChoices(
            result.items.filter(
              (item) => item.mode === "perform" && !item.archived_at,
            ),
          );
      })
      .catch(() => undefined);
    return () => {
      current = false;
    };
  }, []);

  const localVideo = useMemo(
    () => tracks.find((track) => track.role === "video")?.file,
    [tracks],
  );
  const localAudio = useMemo(
    () => tracks.find((track) => track.role !== "video")?.file,
    [tracks],
  );
  const previewUrls = useMemo(
    () => ({
      video: localVideo ? URL.createObjectURL(localVideo) : undefined,
      audio: localAudio ? URL.createObjectURL(localAudio) : undefined,
    }),
    [localAudio, localVideo],
  );
  useEffect(
    () => () => {
      if (previewUrls.video) URL.revokeObjectURL(previewUrls.video);
      if (previewUrls.audio) URL.revokeObjectURL(previewUrls.audio);
    },
    [previewUrls],
  );

  function addFiles(files: FileList | File[]) {
    const additions = Array.from(files).map((file) => {
      const accepted = /^(audio|video)\//.test(file.type);
      const error = !accepted
        ? "Choose an audio or video file."
        : file.size > maxBytes
          ? "File exceeds the 32 MB limit."
          : undefined;
      return {
        key: crypto.randomUUID(),
        file,
        role: file.type.startsWith("video/")
          ? ("video" as const)
          : ("vocal" as const),
        error,
      };
    });
    setTracks((current) => [...current, ...additions]);

    setMessage(
      additions.some((item) => item.error)
        ? "Some files need attention before upload."
        : `${additions.length} file(s) ready. Assign each track, then upload.`,
    );
  }

  async function upload() {
    const candidates = tracks.filter((track) => !track.error && !track.asset);
    if (!candidates.length) return;
    setLoading(true);
    setMessage("Preparing your private project…");
    try {
      let activeProject = project;
      if (!activeProject) {
        activeProject = await privateApi<Project>("/projects", {
          method: "POST",
          body: JSON.stringify({
            title: "Performance session",
            mode: "perform",
            language: "en-IN",
          }),
        });
        setProject(activeProject);
        setChoices([activeProject, ...choices]);
      }
      for (const track of candidates) {
        const body = new FormData();
        body.append("file", track.file);
        const asset = await privateApi<Asset>(
          `/projects/${activeProject.id}/assets`,
          { method: "POST", body },
        );
        setTracks((current) =>
          current.map((item) =>
            item.key === track.key ? { ...item, asset } : item,
          ),
        );
      }
      setMessage(
        "Uploads are stored as private originals. Process the preview to save roles and settings.",
      );
    } catch (error) {
      setMessage(
        error instanceof Error
          ? error.message
          : "Upload failed. Your local files are still available to retry.",
      );
    } finally {
      setLoading(false);
    }
  }

  function removeTrack(key: string) {
    const track = tracks.find((item) => item.key === key);
    setTracks((current) => current.filter((item) => item.key !== key));

    if (track?.asset) {
      setMessage(
        "Removed from this session. The private original remains in the project.",
      );
    }
  }

  return (
    <main
      className="space-y-6 text-neutral-950"
      aria-labelledby="perform-title"
    >
      <header className="rounded-3xl bg-[#e8f1ff] p-6 md:p-8">
        <p className="inline-flex items-center gap-2 rounded-full bg-white/80 px-3 py-1 text-xs font-semibold text-blue-950">
          <AudioLines size={15} /> Private performance workspace
        </p>
        <h1
          id="perform-title"
          className="mt-4 text-3xl font-bold tracking-tight text-neutral-950 md:text-4xl"
        >
          Perform
        </h1>
        <p className="mt-2 max-w-2xl text-sm text-neutral-800 md:text-base">
          Bring together your video, vocals and instruments. Review every change
          while keeping your original recordings intact.
        </p>
        <label className="mt-4 block">
          Destination project
          <select
            className="ml-2 max-w-full rounded-lg bg-white p-2"
            disabled={loading || tracks.some((t) => !!t.asset)}
            value={project?.id ?? ""}
            onChange={(e) =>
              setProject(choices.find((p) => p.id === e.target.value) ?? null)
            }
          >
            <option value="">New performance session</option>
            {choices.map((p) => (
              <option key={p.id} value={p.id}>
                {p.title}
              </option>
            ))}
          </select>
        </label>
      </header>

      <section
        className="rounded-3xl border border-neutral-200 bg-white p-5 md:p-6"
        aria-labelledby="media-heading"
      >
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 id="media-heading" className="text-lg font-semibold">
              1. Add performance media
            </h2>
            <p className="mt-1 text-sm text-neutral-600">
              Audio and video, up to 32 MB each.
            </p>
          </div>
          <div className="flex gap-2">
            <Button type="button" onClick={() => picker.current?.click()}>
              <Plus size={16} /> Choose files
            </Button>
            <Button
              type="button"
              disabled={
                loading || tracks.every((track) => track.asset || track.error)
              }
              onClick={upload}
            >
              <Upload size={16} /> {loading ? "Uploading…" : "Upload originals"}
            </Button>
          </div>
        </div>
        <input
          ref={picker}
          className="sr-only"
          type="file"
          multiple
          accept="audio/*,video/*"
          onChange={(event) =>
            event.target.files && addFiles(event.target.files)
          }
        />
        <div
          onDragOver={(event) => event.preventDefault()}
          onDrop={(event) => {
            event.preventDefault();
            addFiles(event.dataTransfer.files);
          }}
          className="mt-4 rounded-2xl border-2 border-dashed border-neutral-300 bg-neutral-50 p-6 text-center text-sm text-neutral-700"
        >
          Drop audio or video files here, or choose files above.
        </div>
        <div className="mt-4 space-y-2">
          {tracks.map((track) => (
            <article
              key={track.key}
              className="flex flex-wrap items-center gap-3 rounded-2xl border border-neutral-200 p-3"
            >
              {track.file.type.startsWith("video/") ? (
                <FileVideo2 size={19} className="text-blue-700" />
              ) : (
                <FileAudio size={19} className="text-violet-700" />
              )}
              <div className="min-w-0 flex-1">
                <p className="truncate text-sm font-medium">
                  {track.file.name}
                </p>
                <p className="text-xs text-neutral-500">
                  {(track.file.size / 1024 / 1024).toFixed(1)} MB{" "}
                  {track.asset ? "· Uploaded privately" : "· Local original"}
                </p>
                {track.error && (
                  <p className="text-xs text-rose-700">{track.error}</p>
                )}
              </div>
              <label className="text-xs font-semibold text-neutral-600">
                Track role{" "}
                <select
                  aria-label={`Track role for ${track.file.name}`}
                  value={track.role}
                  onChange={(event) => {
                    const role = event.target.value as TrackRole;
                    setTracks((current) =>
                      current.map((item) =>
                        item.key === track.key ? { ...item, role } : item,
                      ),
                    );
                  }}
                  className="ml-2 rounded-lg border border-neutral-300 bg-white px-2 py-1.5 text-sm text-neutral-900"
                >
                  {Object.entries(roleLabels).map(([value, label]) => (
                    <option key={value} value={value}>
                      {label}
                    </option>
                  ))}
                </select>
              </label>
              {track.asset && (
                <Check
                  size={17}
                  aria-label="Uploaded"
                  className="text-emerald-700"
                />
              )}
              <button
                type="button"
                aria-label={`Remove ${track.file.name} from session`}
                onClick={() => removeTrack(track.key)}
                className="rounded-lg p-2 text-neutral-600 hover:bg-neutral-100"
              >
                <X size={16} />
              </button>
            </article>
          ))}
        </div>
      </section>

      <section className="grid gap-6 lg:grid-cols-2">
        <div className="rounded-3xl border border-neutral-200 bg-white p-5 md:p-6">
          <h2 className="text-lg font-semibold">2. Review settings</h2>
          <p className="mt-1 text-sm text-neutral-600">
            Adjust roles and processing before making a preview.
          </p>
          <label className="mt-5 flex items-center justify-between gap-3 text-sm font-medium">
            Conservative audio enhancement{" "}
            <input
              type="checkbox"
              checked={enhance}
              onChange={(event) => setEnhance(event.target.checked)}
              className="size-4 accent-violet-700"
            />
          </label>
          <label className="mt-4 block text-sm font-medium">
            <input
              type="checkbox"
              checked={!auto}
              onChange={(e) => automatic(!e.target.checked)}
            />{" "}
            Manual audio offset{" "}
            <span className="font-normal text-neutral-500">
              (positive delays the external audio)
            </span>
            <div className="mt-2 flex items-center gap-3">
              <input
                aria-label="Manual audio offset in milliseconds"
                type="number"
                min={-30000}
                max={30000}
                step={10}
                disabled={auto}
                value={offset}
                onChange={(event) => {
                  setOffset(Number(event.target.value));
                }}
                className="w-36 rounded-xl border border-neutral-300 px-3 py-2"
              />
              <span className="text-sm text-neutral-500">ms</span>
            </div>
          </label>
          <label className="mt-4 block text-sm font-medium">
            Video aspect ratio
            <select
              value={ratio}
              onChange={(event) => {
                setRatio(event.target.value as Ratio);
              }}
              className="mt-2 block w-full rounded-xl border border-neutral-300 bg-white px-3 py-2"
            >
              {(["9:16", "1:1", "4:5", "16:9"] as const).map((value) => (
                <option key={value}>{value}</option>
              ))}
            </select>
          </label>
        </div>
        <div className="rounded-3xl border border-neutral-200 bg-white p-5 md:p-6">
          <h2 className="text-lg font-semibold">3. Preview originals</h2>
          <p className="mt-1 text-sm text-neutral-600">
            Local playback lets you check the selected media.
          </p>
          {localVideo ? (
            <video
              controls
              playsInline
              className="mt-4 max-h-80 w-full rounded-2xl bg-black"
              src={previewUrls.video}
            />
          ) : localAudio ? (
            <audio controls className="mt-4 w-full" src={previewUrls.audio} />
          ) : (
            <div className="mt-4 flex min-h-44 flex-col items-center justify-center rounded-2xl bg-neutral-100 text-neutral-500">
              <Music2 size={26} />
              <span className="mt-2 text-sm">
                Add a video or audio track to preview it.
              </span>
            </div>
          )}
        </div>
      </section>
      {project &&
        tracks.length > 0 &&
        tracks.every((t) => t.asset && !t.error) && (
          <MixReview
            project={project}
            tracks={tracks.map((t) => ({
              asset_id: t.asset!.id,
              role: t.role,
            }))}
            original={previewUrls.audio ?? previewUrls.video}
            aspect_ratio={ratio}
            enhance={enhance}
            offset_ms={auto ? null : offset}
          />
        )}
      <p
        role="status"
        aria-live="polite"
        className="min-h-5 text-sm text-neutral-700"
      >
        {message}
      </p>
    </main>
  );
}
