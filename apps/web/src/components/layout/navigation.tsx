"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import {
  AudioLines,
  House,
  Mic,
  Compass,
  PanelsTopLeft,
  PenLine,
  UserRound,
} from "lucide-react";
import { api } from "@/lib/api";
import { cn } from "@/lib/utils";
const items = [
  ["Home", "/", House],
  ["Express", "/express", PenLine],
  ["Perform", "/perform", Mic],
  ["Discover", "/discover", Compass],
  ["Studio", "/studio", PanelsTopLeft],
  ["Account", "/login", UserRound],
] as const;
export function Navigation() {
  const path = usePathname();
  const [status, set] = useState("Connecting");
  useEffect(() => {
    const check = () =>
      api<{ status: string }>("/health/ready")
        .then((r) => set(r.status === "ready" ? "Connected" : "Unavailable"))
        .catch(() => set("Unavailable"));
    void check();
    const id = setInterval(check, 30000);
    return () => clearInterval(id);
  }, []);
  return (
    <aside className="flex flex-col gap-5 border-neutral-200 bg-white p-5 md:sticky md:top-0 md:h-screen md:w-60 md:gap-12 md:border-r md:py-9">
      <Link
        className="flex items-center gap-2 text-xl font-bold tracking-tight"
        href="/"
      >
        <AudioLines
          className="rounded-xl bg-[#573ed9] p-1.5 text-white"
          size={36}
        />
        Unmute Studio
      </Link>
      <nav className="flex flex-wrap gap-1 md:flex-col">
        {items.map(([label, url, Icon]) => (
          <Link
            key={url}
            href={url}
            aria-current={path === url ? "page" : undefined}
            className={cn(
              "flex items-center gap-2 rounded-lg px-3 py-2.5 text-sm font-medium hover:bg-neutral-100",
              path === url && "bg-violet-100 text-violet-800",
            )}
          >
            <Icon size={17} />
            {label}
          </Link>
        ))}
      </nav>
      <div
        role="status"
        className="mt-auto flex items-center gap-2 text-xs text-neutral-600"
      >
        <span
          className={cn(
            "size-2 rounded-full",
            status === "Connected" ? "bg-emerald-600" : "bg-amber-500",
          )}
        />
        API · {status}
      </div>
    </aside>
  );
}
