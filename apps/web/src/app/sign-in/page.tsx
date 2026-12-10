"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import type { FormEvent } from "react";
import { request } from "@/lib/client";

export default function SignIn() {
  const router = useRouter();
  const [mode, setMode] = useState<"login" | "register">("login");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    const body = { mode, ...Object.fromEntries(new FormData(event.currentTarget)) };
    try {
      await request("/api/session", { method: "POST", body });
      router.replace(sessionStorage.getItem("hs-invite") ? "/invite" : "/");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Request failed.");
      setBusy(false);
    }
  }

  return (
    <main className="mx-auto max-w-sm p-6">
      <h1 className="mb-1 text-2xl font-semibold">
        {mode === "login" ? "Sign in" : "Create your account"}
      </h1>
      <p className="muted mb-4 text-sm">Development sign-in. Not for real customer accounts.</p>
      <form onSubmit={submit} className="panel space-y-3">
        {mode === "register" && (
          <label className="block">
            Name
            <input name="name" required maxLength={80} autoComplete="name" className="field mt-1" />
          </label>
        )}
        <label className="block">
          Email
          <input name="email" type="email" required autoComplete="email" className="field mt-1" />
        </label>
        <label className="block">
          Password
          <input
            name="password"
            type="password"
            required
            minLength={mode === "register" ? 10 : undefined}
            autoComplete={mode === "register" ? "new-password" : "current-password"}
            className="field mt-1"
          />
        </label>
        {error && (
          <p role="alert" style={{ color: "var(--critical)" }}>
            {error}
          </p>
        )}
        <button className="btn btn-primary w-full" disabled={busy}>
          {mode === "login" ? "Sign in" : "Create account"}
        </button>
      </form>
      <button
        type="button"
        className="mt-3 underline"
        onClick={() => {
          setError("");
          setMode(mode === "login" ? "register" : "login");
        }}
      >
        {mode === "login" ? "Create an account" : "I already have an account"}
      </button>
    </main>
  );
}
