"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  createContext,
  useContext,
  useEffect,
  useState,
  useRef,
  type ReactNode,
} from "react";
import {
  LayoutGrid,
  Folder,
  PanelsTopLeft,
  PenLine,
  Mic,
  Compass,
  Menu,
  LogOut,
  ChevronDown,
  ChevronRight,
  Check,
  X,
} from "lucide-react";
import { Brand } from "@/components/shared/brand";
import { api } from "@/lib/api";
import { supabase } from "@/lib/auth";
import type { Identity } from "@/types/platform";

const links = [
  ["Dashboard", "/", LayoutGrid],
  ["Projects", "/projects", Folder],
  ["Studio", "/studio", PanelsTopLeft],
  ["Express", "/express", PenLine],
  ["Perform", "/perform", Mic],
  ["Discover", "/discover", Compass],
] as const;
const Toast = createContext<(message: string) => void>(() => {});
export const useNotice = () => useContext(Toast);

export function Navigation({
  identity,
  children,
}: {
  identity: Identity;
  children: ReactNode;
}) {
  const path = usePathname();
  const [ready, setReady] = useState<boolean | null>(null);
  useEffect(() => {
    const controller = new AbortController();
    const check = () =>
      api<{ status: string }>("/health/ready", {
        signal: AbortSignal.any([controller.signal, AbortSignal.timeout(8000)]),
      })
        .then((result) => setReady(result.status === "ready"))
        .catch(() => {
          if (!controller.signal.aborted) setReady(false);
        });
    void check();
    const timer = setInterval(check, 30000);
    return () => {
      controller.abort();
      clearInterval(timer);
    };
  }, []);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState(false);
  const [busy, setBusy] = useState(false);
  const drawer = useRef<HTMLDialogElement>(null);
  const profile = useRef<HTMLDetailsElement>(null);
  const email = identity.email ?? "Creator";
  const current = path.endsWith("/studio") ? "/studio" : path;
  useEffect(() => {
    if (!notice) return;
    const id = setTimeout(() => setNotice(""), 3600);
    return () => clearTimeout(id);
  }, [notice]);
  useEffect(() => {
    const close = (e: Event) => {
      if (profile.current && !profile.current.contains(e.target as Node))
        profile.current.open = false;
    };
    document.addEventListener("pointerdown", close);
    return () => document.removeEventListener("pointerdown", close);
  }, []);
  async function signOut() {
    setBusy(true);
    try {
      const result = await supabase()?.auth.signOut({ scope: "local" });
      if (result?.error) setError(true);
    } catch {
      setError(true);
    } finally {
      setBusy(false);
    }
  }
  const nav = (
    <>
      <div className="flex items-center justify-between">
        <Link href="/" onClick={() => drawer.current?.close()}>
          <Brand />
        </Link>
        <button
          className="icon mobile-toggle"
          aria-label="Close menu"
          onClick={() => drawer.current?.close()}
        >
          <X />
        </button>
      </div>
      <nav aria-label="Workspace">
        {links.map(([name, url, Icon], i) => (
          <div key={url}>
            {i === 3 && <p className="eyebrow mt-10 mb-4 px-3">Create</p>}
            <Link
              href={url}
              aria-current={current === url ? "page" : undefined}
              onClick={() => drawer.current?.close()}
            >
              <Icon size={18} />
              {name}
            </Link>
          </div>
        ))}
      </nav>
      <div className="mt-12 flex items-center gap-2 px-3 text-xs muted">
        <span
          className={
            ready
              ? "size-2 rounded-full bg-emerald-400"
              : "size-2 rounded-full bg-amber-400"
          }
        />
        API ·{" "}
        {ready === null ? "Connecting" : ready ? "Connected" : "Unavailable"}
      </div>
    </>
  );
  return (
    <Toast.Provider value={setNotice}>
      <aside className="sidebar hidden lg:block">{nav}</aside>
      <dialog
        className="sidebar mobile"
        ref={drawer}
        aria-label="Mobile navigation"
      >
        {nav}
      </dialog>
      <div className="lg:ml-60">
        <header className="topbar">
          <button
            className="icon mobile-toggle"
            aria-label="Open menu"
            onClick={() => drawer.current?.showModal()}
          >
            <Menu />
          </button>
          <div className="flex items-center gap-2 text-sm">
            <Link className="hidden muted sm:block" href="/">
              Workspace
            </Link>
            <ChevronRight size={14} className="hidden muted sm:block" />
            {links.find(([, url]) => url === current)?.[0] ?? "Project"}
          </div>
          <details
            ref={profile}
            className="relative ml-auto"
            onKeyDown={(e) => {
              if (e.key === "Escape") e.currentTarget.open = false;
            }}
          >
            <summary
              aria-label="Profile menu"
              className="flex items-center gap-2"
            >
              <span className="avatar">{email.slice(0, 1).toUpperCase()}</span>
              <ChevronDown size={16} />
            </summary>
            <div className="profile">
              <p className="muted mb-2 text-xs">Signed in as</p>
              <p className="break-all">{email}</p>
              <button
                disabled={busy}
                onClick={signOut}
                className="mt-4 flex items-center gap-2"
              >
                <LogOut size={16} />
                {busy ? "Signing out…" : "Sign out"}
              </button>
              {error && <p role="alert">Unable to sign out. Try again.</p>}
            </div>
          </details>
        </header>
        <main className="workspace">{children}</main>
      </div>
      {notice && (
        <div className="toast" role="status">
          <Check size={16} />
          {notice}
        </div>
      )}
    </Toast.Provider>
  );
}
