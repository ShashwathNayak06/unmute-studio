"use client";
import { useState, type FormEvent } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ArrowRight, Eye, EyeOff, MailCheck } from "lucide-react";
import { Brand } from "@/components/shared/brand";
import { supabase } from "@/lib/auth";
import { Button } from "@/components/ui/button";
import { Art } from "@/components/shared/art";

const titles = {
  login: "Welcome back",
  register: "Create your account",
  "forgot-password": "Reset your password",
  "reset-password": "Set a new password",
};
const actions = {
  login: "Sign in",
  register: "Create account",
  "forgot-password": "Send reset link",
  "reset-password": "Save password",
};
const errors: Record<string, string> = {
  invalid_credentials: "The email or password is incorrect.",
  email_not_confirmed:
    "Confirm your email before signing in. Check your inbox and spam folder.",
  weak_password: "Choose a stronger password with at least eight characters.",
  same_password: "Choose a different password.",
  over_email_send_rate_limit:
    "Too many emails requested. Wait a few minutes and try again.",
  over_request_rate_limit: "Please wait before trying again.",
  validation_failed: "Check your email address and password.",
  user_already_exists: "Try signing in or resetting your password.",
};
export function AuthForm({ action }: { action: keyof typeof titles }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [show, setShow] = useState(false);
  const router = useRouter();
  const reset = action === "reset-password",
    forgot = action === "forgot-password",
    login = action === "login";
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    const email = String(form.get("email")).trim(),
      password = String(form.get("password"));
    const client = supabase();
    if (!client || busy) return;
    setError("");
    setBusy(true);
    try {
      const origin = window.location.origin;
      const { error } = await (login
        ? client.auth.signInWithPassword({ email, password })
        : forgot
          ? client.auth.resetPasswordForEmail(email, {
              redirectTo: origin + "/reset-password",
            })
          : reset
            ? client.auth.updateUser({ password })
            : client.auth.signUp({
                email,
                password,
                options: { emailRedirectTo: origin + "/login" },
              }));
      if (error) {
        setError(
          errors[error.code ?? ""] ??
            "We couldn’t complete this request. Please try again.",
        );
        return;
      }
      if (reset) router.replace("/");
      else if (!login)
        setNotice(
          forgot
            ? "If the account exists, a password reset link is on its way."
            : "Follow the confirmation link in your inbox before signing in. Check spam if it hasn’t arrived.",
        );
    } catch {
      setError("Connection failed. Check your network and try again.");
    } finally {
      setBusy(false);
    }
  }
  return (
    <main className="auth-wrap">
      <aside className="auth-art">
        <Brand />
        <Art mode="express" />
        <div>
          <p className="eyebrow">Your creative workspace</p>
          <h2>
            You express.
            <br />
            <span>We create.</span>
          </h2>
        </div>
      </aside>
      <section className="center px-6">
        <div className="w-full max-w-sm">
          <div className="mb-10 lg:hidden">
            <Brand />
          </div>
          {notice ? (
            <div role="status">
              <MailCheck size={38} className="mb-5 text-violet-300" />
              <h1>Check your email</h1>
              <p className="my-5 muted">{notice}</p>
            </div>
          ) : (
            <>
              <h1>{titles[action]}</h1>
              <p className="muted mt-3 mb-8">
                {login
                  ? "Sign in to pick up where you left off."
                  : forgot
                    ? "We’ll send a recovery link to your email."
                    : reset
                      ? "Use at least eight characters."
                      : "Confirm your email to start your workspace."}
              </p>
              <form onSubmit={submit} className="grid gap-5">
                {!reset && (
                  <label>
                    Email
                    <input
                      name="email"
                      required
                      type="email"
                      autoComplete="email"
                      placeholder="you@example.com"
                    />
                  </label>
                )}
                {!forgot && (
                  <div>
                    <label htmlFor="password">Password</label>
                    <div className="relative">
                      <input
                        id="password"
                        required
                        minLength={login ? 1 : 8}
                        name="password"
                        autoComplete={
                          login ? "current-password" : "new-password"
                        }
                        type={show ? "text" : "password"}
                        className="pr-12"
                        placeholder={
                          login
                            ? "Enter your password"
                            : "At least 8 characters"
                        }
                      />
                      <button
                        type="button"
                        className="absolute right-3 top-3 muted"
                        aria-label={show ? "Hide password" : "Show password"}
                        onClick={() => setShow(!show)}
                      >
                        {show ? <EyeOff size={19} /> : <Eye size={19} />}
                      </button>
                    </div>
                  </div>
                )}
                {login && (
                  <Link className="text-right text-sm" href="/forgot-password">
                    Forgot password?
                  </Link>
                )}
                {error && <p role="alert">{error}</p>}
                <Button disabled={busy}>
                  {busy ? "Please wait…" : actions[action]}
                  <ArrowRight size={16} />
                </Button>
              </form>
            </>
          )}
          <div className="mt-7 text-center text-sm muted">
            {login ? (
              <>
                New here? <Link href="/register">Create account</Link>
              </>
            ) : reset ? (
              <Link href="/">Back to dashboard</Link>
            ) : (
              <Link href="/login">Back to sign in</Link>
            )}
          </div>
        </div>
      </section>
    </main>
  );
}
