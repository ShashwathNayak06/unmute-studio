"use client";

import { useEffect, useRef, useState, type ComponentProps } from "react";
import { BookOpen, FileText, GalleryHorizontalEnd, Mic2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { privateApi, supabase } from "@/lib/auth";
import { ApiError } from "@/lib/api";
import { languages } from "./transcription";
import { PostEditor } from "./post-editor";
import { parseIdeas, type Format, type ReviewedIdea } from "./drafts";

const fixture =
  process.env.NODE_ENV === "development" &&
  process.env.NEXT_PUBLIC_EXPRESS_FIXTURES !== "off";
const formats = [
  ["post", "Post", FileText],
  ["carousel", "Carousel", GalleryHorizontalEnd],
  ["faceless", "Narration script", Mic2],
] as const;

type Props = Omit<ComponentProps<typeof PostEditor>, "format" | "idea">;

function Editors({ idea, ...props }: Props & { idea?: ReviewedIdea }) {
  const [format, setFormat] = useState<Format>("post");
  return (
    <>
      <div
        role="group"
        aria-label="Draft format"
        className="mt-5 flex flex-wrap gap-2"
      >
        {formats.map(([value, label, Icon]) => (
          <button
            key={value}
            aria-pressed={format === value}
            onClick={() => setFormat(value)}
            className="inline-flex items-center gap-2 rounded-full border border-neutral-200 bg-white px-4 py-2.5 text-sm font-semibold aria-pressed:border-violet-200 aria-pressed:bg-[#e2ddff] aria-pressed:text-violet-950"
          >
            <Icon size={16} />
            {label}
          </button>
        ))}
      </div>
      {formats.map(([value]) => (
        <div key={value} hidden={format !== value}>
          <PostEditor
            {...props}
            sourceProject={value === "post" ? props.sourceProject : undefined}
            format={value}
            idea={idea}
          />
        </div>
      ))}
    </>
  );
}

export function DraftWorkspace(props: Props) {
  const [open, setOpen] = useState(false);
  const [ideas, setIdeas] = useState<ReviewedIdea[]>([]);
  const [selected, setSelected] = useState("");
  const [approved, setApproved] = useState(false);
  const [cursor, setCursor] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const request = useRef<AbortController | null>(null);
  const idea = ideas.find((entry) => entry.id === selected);

  useEffect(() => {
    let owner: string | undefined;
    const subscription = fixture
      ? null
      : supabase()?.auth.onAuthStateChange((event, session) => {
          if (event === "SIGNED_OUT" || (owner && owner !== session?.user.id)) {
            request.current?.abort();
            setOpen(false);
            setIdeas([]);
            setSelected("");
            setApproved(false);
            setCursor(null);
            setLoading(false);
          }
          owner = session?.user.id;
        }).data.subscription;
    return () => {
      request.current?.abort();
      subscription?.unsubscribe();
    };
  }, []);

  async function load(next: string | null = null) {
    request.current?.abort();
    const controller = new AbortController();
    request.current = controller;
    setError("");
    setLoading(true);
    try {
      const data = fixture
        ? {
            items: [
              {
                id: "360b59fa-24a8-4aa3-9bde-71b20a21f858",
                title: "My first open mic",
                story:
                  "I nearly left before my turn. Then I read my first poem on stage. My friends clapped.",
                language: "en-IN",
                version: 1,
              },
            ],
          }
        : await privateApi(
            "/ideas?limit=25" + (next ? "&cursor=" + next : ""),
            {
              signal: AbortSignal.any([
                controller.signal,
                AbortSignal.timeout(8000),
              ]),
            },
          );
      if (controller.signal.aborted) return;
      const page = parseIdeas(
        data,
        Object.keys(languages).map((code) => code + "-IN"),
      );
      setIdeas((previous) =>
        next
          ? [
              ...previous,
              ...page.items.filter((v) => !previous.some((p) => p.id === v.id)),
            ]
          : page.items,
      );
      setCursor(page.next);
    } catch (reason) {
      if (!controller.signal.aborted)
        setError(
          reason instanceof ApiError && reason.status === 401
            ? "Sign in to open your Idea Bank."
            : "Couldn’t load your saved stories. Try again.",
        );
    } finally {
      if (!controller.signal.aborted) setLoading(false);
    }
  }
  return (
    <div className="mt-6">
      <button
        aria-expanded={open}
        className="flex items-center gap-2 text-sm font-semibold text-violet-800"
        onClick={() => {
          setOpen(!open);
          if (!open && !ideas.length && !loading) void load();
        }}
      >
        <BookOpen size={18} />
        {open ? "Back to my words" : "Use a saved idea"}
      </button>
      <div hidden={open}>
        <Editors {...props} />
      </div>
      {open && (
        <section className="mt-4 rounded-3xl border border-violet-200 bg-violet-50 p-5">
          <h2 className="text-xl font-semibold tracking-tight">Idea Bank</h2>
          <p className="my-2 text-sm">
            {fixture ? "DEV FIXTURE · Example story from Discover. " : ""}Review
            the story before creating a separate draft. Recordings stay in
            Discover.
          </p>
          {!approved && (
            <>
              {ideas.length > 0 && (
                <select
                  aria-label="Saved story"
                  className="w-full rounded-xl border border-neutral-300 bg-white p-3"
                  value={selected}
                  onChange={(e) => setSelected(e.target.value)}
                >
                  <option value="">Choose a saved story</option>
                  {ideas.map((item) => (
                    <option key={item.id} value={item.id}>
                      {item.title}
                    </option>
                  ))}
                </select>
              )}
              {loading ? (
                <p role="status">Loading stories…</p>
              ) : error ? (
                <>
                  <p role="alert">{error}</p>
                  <button onClick={() => load(cursor)} className="underline">
                    Retry
                  </button>
                </>
              ) : !ideas.length ? (
                <p>No saved ideas yet.</p>
              ) : cursor ? (
                <button className="mt-2 underline" onClick={() => load(cursor)}>
                  More stories
                </button>
              ) : null}
            </>
          )}
          {idea && (
            <div className="mt-3 rounded-2xl bg-white p-4">
              <h3 className="font-semibold wrap-anywhere">
                {idea.title} · {idea.language}
              </h3>
              <p
                lang={idea.language}
                dir="auto"
                className="my-3 whitespace-pre-wrap wrap-anywhere"
              >
                {idea.story}
              </p>
              {!approved ? (
                <Button onClick={() => setApproved(true)}>
                  Use this reviewed story
                </Button>
              ) : (
                <button
                  className="text-sm font-semibold text-violet-800"
                  onClick={() => {
                    if (
                      !window.confirm(
                        "Close this story and discard any unsaved idea edits?",
                      )
                    )
                      return;
                    setSelected("");
                    setApproved(false);
                    setIdeas([]);
                    setCursor(null);
                    void load();
                  }}
                >
                  Choose another story
                </button>
              )}
            </div>
          )}
        </section>
      )}
      {approved && idea && (
        <div hidden={!open}>
          <Editors
            key={idea.id}
            source={idea.story}
            language={idea.language}
            profiles={props.profiles}
            reviewed
            sample={fixture}
            idea={idea}
          />
        </div>
      )}
    </div>
  );
}
