"use client";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { privateApi } from "@/lib/auth";
import type { Project } from "@/types/platform";
import { problem } from "./projects";

export type Action =
  | { kind: "create" }
  | { kind: "edit" | "archive" | "restore"; project: Project };
const labels = {
  create: "Create project",
  edit: "Save changes",
  archive: "Archive project",
  restore: "Restore project",
};
export function ProjectDialog({
  action,
  close,
  done,
}: {
  action: Action;
  close: () => void;
  done: (p?: Project) => void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const project = action.kind === "create" ? undefined : action.project;
  useEffect(() => {
    const el = ref.current!;
    el.showModal();
    return () => el.close();
  }, []);
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    const fields = {
      title: String(form.get("title")).trim(),
      language: String(form.get("language")).trim(),
    };
    const path = "/projects/" + project?.id;
    setBusy(true);
    setError("");
    try {
      switch (action.kind) {
        case "create":
          done(
            await privateApi<Project>("/projects", {
              method: "POST",
              body: JSON.stringify({ ...fields, mode: form.get("mode") }),
            }),
          );
          break;
        case "edit":
          await privateApi(path, {
            method: "PATCH",
            body: JSON.stringify(fields),
          });
          done();
          break;
        case "archive":
          await privateApi(path, { method: "DELETE" });
          done();
          break;
        case "restore":
          await privateApi(path + "/restore", { method: "POST" });
          done();
          break;
      }
    } catch (err) {
      setError(problem(err));
      setBusy(false);
    }
  }
  return (
    <dialog
      ref={ref}
      aria-labelledby="dialog-title"
      onCancel={(e) => {
        e.preventDefault();
        if (!busy) close();
      }}
    >
      <form onSubmit={submit} className="grid gap-5">
        <div className="flex items-center justify-between">
          <h2 id="dialog-title">
            {action.kind === "edit" ? "Project details" : labels[action.kind]}
          </h2>
          <button
            type="button"
            aria-label="Close"
            className="icon"
            disabled={busy}
            onClick={close}
          >
            <X size={18} />
          </button>
        </div>
        {action.kind === "archive" || action.kind === "restore" ? (
          <p className="muted break-words">
            {action.kind === "archive"
              ? "Move to archive? You can restore this project later."
              : "Move back to your active projects?"}
            <strong className="mt-3 block text-white">{project?.title}</strong>
          </p>
        ) : (
          <>
            <label>
              Project title
              <input
                required
                maxLength={160}
                pattern=".*\S.*"
                name="title"
                placeholder="Give your project a name"
                defaultValue={project?.title}
              />
            </label>
            {!project && (
              <label>
                Creation mode
                <select name="mode">
                  <option value="express">Express</option>
                  <option value="perform">Perform</option>
                  <option value="discover">Discover</option>
                </select>
              </label>
            )}
            <label>
              Language code
              <input
                name="language"
                required
                defaultValue={project?.language ?? "en-IN"}
                maxLength={64}
                list="languages"
              />
              <datalist id="languages">
                {[
                  "en-IN",
                  "hi-IN",
                  "kn-IN",
                  "ta-IN",
                  "te-IN",
                  "ml-IN",
                  "mr-IN",
                  "bn-IN",
                ].map((l) => (
                  <option key={l}>{l}</option>
                ))}
              </datalist>
              <span className="muted text-xs">
                Use a language tag such as kn-IN or en-IN.
              </span>
            </label>
          </>
        )}
        {error && <p role="alert">{error}</p>}
        <div className="flex justify-end gap-2">
          <Button
            type="button"
            disabled={busy}
            className="secondary"
            onClick={close}
          >
            Cancel
          </Button>
          <Button disabled={busy}>
            {busy ? "Saving…" : labels[action.kind]}
          </Button>
        </div>
      </form>
    </dialog>
  );
}
