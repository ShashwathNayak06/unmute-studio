"use client";
import { RevisionEditor } from "./revision-editor";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import {
  ArrowUpRight,
  ArrowRight,
  Archive,
  ArchiveRestore,
  FolderOpen,
  PenLine,
  Mic,
  Compass,
  Plus,
  Search,
  RefreshCw,
  Pencil,
} from "lucide-react";
import { Art } from "@/components/shared/art";
import { useIdentity } from "@/components/auth/session";
import { useNotice } from "@/components/layout/navigation";
import { Button } from "@/components/ui/button";
import type { Project, Mode } from "@/types/platform";
import { useProjects } from "./projects";
import { ProjectDialog, type Action } from "./project-dialog";

const modes = [
  {
    id: "express",
    name: "Express",
    icon: PenLine,
    summary: "Start with a thought or voice note.",
  },
  {
    id: "perform",
    name: "Perform",
    icon: Mic,
    summary: "Start with a recording.",
  },
  {
    id: "discover",
    name: "Discover",
    icon: Compass,
    summary: "Find a story through conversation.",
  },
] as const;
function ModeIcon({ mode }: { mode: Mode }) {
  const Icon = modes.find((m) => m.id === mode)!.icon;
  return (
    <span className={"mode-icon " + mode}>
      <Icon size={19} />
    </span>
  );
}
function date(project: Project) {
  return new Date(project.created_at).toLocaleDateString(undefined, {
    day: "numeric",
    month: "short",
    year: "numeric",
  });
}
function Status({ project }: { project: Project }) {
  return (
    <span className={"badge " + project.status}>
      {project.status === "processing" && project.job_status === "queued"
        ? "Queued"
        : project.status}
    </span>
  );
}
function ProjectRow({
  project: p,
  act,
}: {
  project: Project;
  act: (a: Action) => void;
}) {
  const archived = p.status === "archived";
  const info = (
    <>
      <ModeIcon mode={p.mode} />
      <span className="min-w-0">
        <strong className="block truncate font-medium">{p.title}</strong>
        <span className="muted text-xs">
          <span className="capitalize">{p.mode}</span> · {p.language} ·{" "}
          {date(p)}
        </span>
      </span>
    </>
  );
  return (
    <li className="project-row">
      {archived ? (
        <div className="row-title">{info}</div>
      ) : (
        <Link
          className="row-title"
          href={`/projects/${p.id}/studio`}
          aria-label={"Resume " + p.title}
        >
          {info}
        </Link>
      )}
      <Status project={p} />
      <div className="flex items-center gap-1">
        {archived ? (
          <button
            className="icon"
            aria-label={"Restore " + p.title}
            title="Restore"
            onClick={() => act({ kind: "restore", project: p })}
          >
            <ArchiveRestore size={17} />
          </button>
        ) : (
          <>
            <button
              className="icon"
              title="Edit project"
              aria-label={"Edit " + p.title}
              onClick={() => act({ kind: "edit", project: p })}
            >
              <Pencil size={16} />
            </button>
            <button
              className="icon"
              title="Archive project"
              aria-label={"Archive " + p.title}
              onClick={() => act({ kind: "archive", project: p })}
            >
              <Archive size={16} />
            </button>
            <Link
              className="icon"
              aria-label={"Open " + p.title}
              href={`/projects/${p.id}/studio`}
            >
              <ArrowRight size={18} />
            </Link>
          </>
        )}
      </div>
    </li>
  );
}

export function Dashboard({
  view = "home",
}: {
  view?: "home" | "projects" | "studio";
}) {
  const home = view === "home",
    studio = view === "studio";
  const identity = useIdentity();
  const name = identity.email?.split("@")[0].split(/[._+-]/)[0];
  const notify = useNotice(),
    router = useRouter();
  const [filter, setFilter] = useState("all");
  const [mode, setMode] = useState("all");
  const [query, setQuery] = useState("");
  const [action, act] = useState<Action | null>(null);
  const archived = filter === "archived";
  const { projects, error, reload } = useProjects(archived);
  const matches = projects?.filter(
    (p) =>
      (archived || filter === "all" || filter === p.status) &&
      (mode === "all" || p.mode === mode) &&
      p.title.toLocaleLowerCase().includes(query.trim().toLocaleLowerCase()),
  );
  const recent =
    home && !query && !archived && filter === "all" && mode === "all";
  const rows = recent ? matches?.slice(0, 6) : matches;
  function done(created?: Project) {
    if (!action) return;
    notify(
      {
        create: "Project created",
        edit: "Project updated",
        archive: "Project archived",
        restore: "Project restored",
      }[action.kind],
    );
    act(null);
    if (created) router.push("/projects/" + created.id + "/studio");
    else reload();
  }
  return (
    <>
      <div className="intro">
        <div className="min-w-0">
          <h1>
            {home
              ? "Welcome" +
                (name ? ", " + name[0].toUpperCase() + name.slice(1) : "")
              : studio
                ? "Content Studio"
                : "Your projects"}
          </h1>
          <p className="muted mt-2">
            {home
              ? "What would you like to create today?"
              : studio
                ? "Select a project to enter its workspace."
                : "Organize your drafts and revisit archived work."}
          </p>
        </div>
        <Button onClick={() => act({ kind: "create" })}>
          <Plus size={18} />
          New project
        </Button>
      </div>
      {home && (
        <section aria-label="Creation modes" className="cards">
          {modes.map(({ id, name, icon: Icon, summary }) => (
            <Link className={"mode-card " + id} href={"/" + id} key={id}>
              <div className="flex justify-between">
                <Icon size={20} />
                <ArrowUpRight size={19} />
              </div>
              <Art mode={id} />
              <h2>{name}</h2>
              <p>{summary}</p>
            </Link>
          ))}
        </section>
      )}
      <section className="library">
        <div className="flex items-center justify-between gap-3">
          <h2>
            {recent
              ? "Recent projects"
              : archived
                ? "Archived projects"
                : studio
                  ? "Select project"
                  : "Projects"}
          </h2>
          {home && (
            <Link
              href="/projects"
              className="accent flex items-center gap-2 text-sm"
            >
              View all <ArrowRight size={15} />
            </Link>
          )}
        </div>
        <div className="filters">
          <div className="search">
            <Search size={17} />
            <input
              aria-label="Search projects"
              type="search"
              value={query}
              placeholder="Search projects"
              onChange={(e) => setQuery(e.target.value)}
            />
          </div>
          <select
            aria-label="Mode filter"
            value={mode}
            onChange={(e) => setMode(e.target.value)}
          >
            <option value="all">All modes</option>
            {modes.map((m) => (
              <option key={m.id} value={m.id}>
                {m.name}
              </option>
            ))}
          </select>
          <select
            aria-label="Status filter"
            value={filter}
            onChange={(e) => setFilter(e.target.value)}
          >
            <option value="all">All active</option>
            <option value="draft">Drafts</option>
            <option value="processing">Processing</option>
            <option value="failed">Failed</option>
            {!studio && <option value="archived">Archived</option>}
          </select>
          <button
            className="icon"
            title="Refresh"
            aria-label="Refresh projects"
            onClick={reload}
          >
            <RefreshCw size={16} />
          </button>
        </div>
        {error ? (
          <Problem error={error} retry={reload} />
        ) : !rows ? (
          <p role="status" className="empty">
            Loading projects…
          </p>
        ) : rows.length ? (
          <ul className="rows">
            {rows.map((p) => (
              <ProjectRow key={p.id} project={p} act={act} />
            ))}
          </ul>
        ) : (
          <div className="empty">
            <FolderOpen size={26} />
            <h3>
              {projects?.length
                ? "No matching projects"
                : archived
                  ? "Your archive is empty"
                  : "Your first project starts here"}
            </h3>
            {projects?.length ? (
              <button
                className="accent"
                onClick={() => {
                  setMode("all");
                  setFilter("all");
                  setQuery("");
                }}
              >
                Clear filters
              </button>
            ) : archived ? (
              <button className="accent" onClick={() => setFilter("all")}>
                See active projects
              </button>
            ) : (
              <button
                className="accent"
                onClick={() => act({ kind: "create" })}
              >
                Create a project
              </button>
            )}
          </div>
        )}
      </section>
      {action && (
        <ProjectDialog action={action} close={() => act(null)} done={done} />
      )}
    </>
  );
}

function Problem({ error, retry }: { error: string; retry: () => void }) {
  return (
    <div className="empty">
      <p role="alert">{error}</p>
      <Button className="secondary" onClick={retry}>
        Try again
      </Button>
    </div>
  );
}

export function StudioEntry({ id }: { id: string }) {
  const { projects, error, reload } = useProjects(false, id);
  const p = projects?.[0];
  const [editing, edit] = useState(false);
  const notify = useNotice();
  return (
    <>
      <Link href="/studio" className="accent text-sm">
        <span aria-hidden>←</span> Choose another project
      </Link>
      {error && p && <Problem error={error} retry={reload} />}
      {error && !p ? (
        <Problem error={error} retry={reload} />
      ) : !p ? (
        <p className="empty" role="status">
          Opening project…
        </p>
      ) : (
        <>
          <div className="intro mt-8">
            <h1>{p.title}</h1>
            <Button className="secondary" onClick={() => edit(true)}>
              <Pencil size={16} />
              Edit details
            </Button>
          </div>
          <RevisionEditor project={p} />
          <section className={"overview mt-6 " + p.mode}>
            <Art mode={p.mode} />
            <ModeIcon mode={p.mode} />
            <h2 className="mt-5">Project workspace</h2>
            <dl>
              {[
                ["Mode", p.mode],
                ["Language", p.language],
                ["Created", date(p)],
                ["Status", <Status key="status" project={p} />],
                ["Job", p.job_status ?? "None"],
              ].map(([label, value]) => (
                <div key={String(label)}>
                  <dt>{label}</dt>
                  <dd>{value}</dd>
                </div>
              ))}
            </dl>
          </section>
          {editing && (
            <ProjectDialog
              action={{ kind: "edit", project: p }}
              close={() => edit(false)}
              done={() => {
                edit(false);
                notify("Project updated");
                reload();
              }}
            />
          )}
        </>
      )}
    </>
  );
}
