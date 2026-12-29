"use client";
import { createContext, useContext, useState, useEffect } from "react";
import { usePathname, useRouter } from "next/navigation";
import { supabase } from "@/lib/auth";
import { api, ApiError } from "@/lib/api";
import type { Identity } from "@/types/platform";
import { Navigation } from "@/components/layout/navigation";
import { Button } from "@/components/ui/button";

type State =
  | { kind: "loading" | "guest" | "offline" | "expired" | "unconfigured" }
  | { kind: "verified"; identity: Identity };
const IdentityContext = createContext<Identity | null>(null);
export function useIdentity() {
  const identity = useContext(IdentityContext);
  if (!identity) throw new Error("Session required");
  return identity;
}

export function SessionGate({ children }: { children: React.ReactNode }) {
  const [state, set] = useState<State>({ kind: "loading" });
  const [attempt, retry] = useState(0);
  const path = usePathname();
  const router = useRouter();
  const guestPage = ["/login", "/register", "/forgot-password"].includes(path);
  const recovery = path === "/reset-password";
  useEffect(() => {
    const client = supabase();
    let revision = 0;
    if (!client) {
      queueMicrotask(() => set({ kind: "unconfigured" }));
      return;
    }
    const { data } = client.auth.onAuthStateChange((event, session) => {
      const current = ++revision;
      if (!session) {
        set({ kind: "guest" });
        return;
      }
      if (event === "PASSWORD_RECOVERY") router.replace("/reset-password");
      set((prev) =>
        prev.kind === "verified" && prev.identity.id === session.user.id
          ? prev
          : { kind: "loading" },
      );
      // Keep Supabase callbacks synchronous. Never trust a stored session for access.
      void api<Identity>("/me", {}, session.access_token)
        .then((identity) => {
          if (current === revision)
            set(
              identity.id === session.user.id
                ? { kind: "verified", identity }
                : { kind: "expired" },
            );
        })
        .catch((error) => {
          if (current === revision)
            set({
              kind:
                error instanceof ApiError && [401, 403].includes(error.status)
                  ? "expired"
                  : "offline",
            });
        });
    });
    const expired = () => {
      revision++;
      set({ kind: "expired" });
    };
    window.addEventListener("session-expired", expired);
    return () => {
      revision++;
      data.subscription.unsubscribe();
      window.removeEventListener("session-expired", expired);
    };
  }, [attempt, router]);
  useEffect(() => {
    if (state.kind === "guest" && !guestPage && !recovery)
      router.replace("/login");
    if (state.kind === "verified" && guestPage) router.replace("/");
  }, [state.kind, guestPage, recovery, router]);
  if (state.kind === "unconfigured")
    return (
      <div className="center" role="alert">
        Supabase is not configured for this workspace.
      </div>
    );
  if (state.kind === "offline" || state.kind === "expired")
    return (
      <div className="center gap-4">
        <p role="alert">
          {state.kind === "expired"
            ? "Your session expired or access was denied."
            : "We couldn’t verify your session. Check the API connection."}
        </p>
        {state.kind === "offline" && (
          <Button
            onClick={() => {
              set({ kind: "loading" });
              retry((x) => x + 1);
            }}
          >
            Retry
          </Button>
        )}
        <Button
          onClick={async () => {
            await supabase()?.auth.signOut({ scope: "local" });
            router.replace("/login");
          }}
        >
          Return to sign in
        </Button>
      </div>
    );
  if (state.kind === "guest" && recovery)
    return (
      <div className="center gap-4">
        This recovery link is invalid or expired.
        <a href="/forgot-password">Request a new link</a>
      </div>
    );
  if (state.kind === "guest" && guestPage) return children;
  if (state.kind !== "verified" || guestPage)
    return (
      <div role="status" className="center">
        Checking your session…
      </div>
    );
  if (recovery) return children;
  return (
    <IdentityContext.Provider value={state.identity} key={state.identity.id}>
      <Navigation identity={state.identity}>{children}</Navigation>
    </IdentityContext.Provider>
  );
}
