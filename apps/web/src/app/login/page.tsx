"use client";
import { useEffect, useState } from "react";
import { privateApi, supabase } from "@/lib/auth";
import { Button } from "@/components/ui/button";
import type { Identity } from "@/types/platform";
export default function Account() {
  const [message, set] = useState(
    "Supabase sign-in is not configured for this workspace.",
  );
  const [signed, setSigned] = useState(false);
  useEffect(() => {
    const client = supabase();
    if (!client) {
      return;
    }
    const { data } = client.auth.onAuthStateChange((_, session) => {
      setSigned(!!session);
      set(session ? "Signed in" : "Sign in to your account.");
    });
    return () => data.subscription.unsubscribe();
  }, []);
  return (
    <>
      <h1 className="text-4xl font-bold">Account</h1>
      <p role="status" className="my-6">
        {message}
      </p>
      {signed ? (
        <div className="flex gap-2">
          <Button
            onClick={() =>
              privateApi<Identity>("/me")
                .then(() => set("API session verified"))
                .catch(() => set("Session verification failed"))
            }
          >
            Verify session
          </Button>
          <Button onClick={() => supabase()?.auth.signOut()}>Sign out</Button>
        </div>
      ) : (
        supabase() && (
          <form
            className="grid max-w-sm gap-4"
            onSubmit={async (e) => {
              e.preventDefault();
              const form = new FormData(e.currentTarget);
              const result = await supabase()?.auth.signInWithPassword({
                email: String(form.get("email")),
                password: String(form.get("password")),
              });
              if (result?.error) set("Sign-in failed");
            }}
          >
            <input
              required
              className="rounded-lg border p-3"
              type="email"
              name="email"
              aria-label="Email"
              placeholder="Email"
            />
            <input
              required
              className="rounded-lg border p-3"
              type="password"
              name="password"
              aria-label="Password"
              placeholder="Password"
            />
            <Button>Sign in</Button>
          </form>
        )
      )}
    </>
  );
}
