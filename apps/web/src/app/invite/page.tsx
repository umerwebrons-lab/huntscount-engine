"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { Loading } from "@/components/states";
import { ApiError, api } from "@/lib/client";

export default function Invite() {
  const router = useRouter();
  const [error, setError] = useState("");
  const started = useRef(false);

  useEffect(() => {
    if (started.current) return;
    started.current = true;
    // Kept for this tab only, so the invitation survives a detour through sign-in.
    if (location.hash) sessionStorage.setItem("hs-invite", location.hash.slice(1));
    history.replaceState(null, "", "/invite");
    const params = new URLSearchParams(sessionStorage.getItem("hs-invite") ?? "");
    api<{ id: string }>("invitations/accept", {
      method: "POST",
      body: { org_id: params.get("org"), token: params.get("token") },
    }).then(
      (org) => {
        sessionStorage.removeItem("hs-invite");
        localStorage.setItem("hs-org", org.id);
        router.replace("/");
      },
      (e: ApiError) => {
        if (e.status === 401) return router.replace("/sign-in");
        sessionStorage.removeItem("hs-invite");
        setError(e.message);
      },
    );
  }, [router]);

  return (
    <main className="mx-auto max-w-md p-6">
      {error ? (
        <div role="alert" className="panel">
          <p>{error}</p>
          <Link href="/" className="underline">
            Go to your workspace
          </Link>
        </div>
      ) : (
        <Loading label="Accepting invitation" />
      )}
    </main>
  );
}
