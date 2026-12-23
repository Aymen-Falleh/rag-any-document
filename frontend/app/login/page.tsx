"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { Specimen } from "@/components/Specimen";
import { api } from "@/lib/api";

export default function Login() {
  const router = useRouter();
  const [mode, setMode] = useState<"login" | "register">("login");
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      await (mode === "login" ? api.login : api.register)(username, password);
      router.replace("/");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong");
    } finally {
      setBusy(false);
    }
  }

  const field = "mt-1.5 h-12 w-full rounded-lg border border-line bg-panel px-3.5 text-[17px] outline-none transition-colors focus:border-accent";

  return (
    <main className="grid min-h-dvh lg:grid-cols-[1fr_1.12fr]">
      <div className="flex items-center justify-center px-6 py-12">
        <form onSubmit={submit} className="w-full max-w-sm">
          <h1 className="font-serif text-[2.6rem] font-medium leading-[1.08] tracking-[-0.025em]">Docs with proof</h1>
          <p className="mt-4 text-[17px] leading-relaxed text-muted">
            Ask your documents a question. See the page, the lines and the exact quote behind every answer.
          </p>
          <label className="mt-9 block text-[15px] font-medium">
            Username
            <input
              className={field}
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              autoComplete="username"
              required
              minLength={3}
            />
          </label>
          <label className="mt-5 block text-[15px] font-medium">
            Password
            <input
              type="password"
              className={field}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              autoComplete={mode === "login" ? "current-password" : "new-password"}
              aria-describedby={mode === "register" ? "password-hint" : undefined}
              required
              minLength={8}
            />
            {mode === "register" && (
              <span id="password-hint" className="mt-1.5 block text-sm font-normal text-muted">
                At least 8 characters
              </span>
            )}
          </label>
          {error && (
            <p role="alert" className="mt-4 text-[15px] text-danger">
              {error}
            </p>
          )}
          <button
            disabled={busy}
            className="mt-7 h-12 w-full rounded-lg bg-accent font-medium text-accent-ink transition hover:brightness-110 active:scale-[0.99] disabled:opacity-60"
          >
            {busy ? "One moment…" : mode === "login" ? "Sign in" : "Create account"}
          </button>
          <button
            type="button"
            onClick={() => {
              setMode(mode === "login" ? "register" : "login");
              setError("");
            }}
            className="mt-3 h-11 w-full rounded-lg text-[15px] font-medium text-accent hover:bg-accent-soft"
          >
            {mode === "login" ? "Create an account" : "I already have an account"}
          </button>
        </form>
      </div>
      <div className="desk hidden place-items-center bg-desk p-12 lg:grid">
        <Specimen className="w-full max-w-[36rem] text-[clamp(1rem,1.45vw,1.4rem)]" />
      </div>
    </main>
  );
}
