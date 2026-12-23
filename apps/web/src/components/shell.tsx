"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { createContext, useCallback, useContext, useEffect, useState } from "react";
import type { FormEvent, ReactNode } from "react";
import { ApiError, api, request, type Role } from "@/lib/client";
import { ErrorState, Loading } from "./states";

type Organization = { id: string; name: string };
type Me = {
  id: string;
  email: string;
  name: string;
  memberships: { organization: Organization; role: Role }[];
};
type Workspace = { me: Me; org: Organization; role: Role };

const WorkspaceContext = createContext<Workspace | null>(null);

export function useWorkspace(): Workspace {
  const value = useContext(WorkspaceContext);
  if (!value) throw new Error("useWorkspace needs the app shell");
  return value;
}

const PLANNED = ["Supplier Hub"];

function CreateWorkspace({ onCreated }: { onCreated: (id: string) => void }) {
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    const name = new FormData(event.currentTarget).get("name");
    try {
      const org = await api<Organization>("organizations", { method: "POST", body: { name } });
      onCreated(org.id);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Request failed.");
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} className="panel max-w-md space-y-3">
      <h2 className="font-semibold">Create a workspace</h2>
      <label className="block">
        Workspace name
        <input name="name" required maxLength={80} className="field mt-1" />
      </label>
      {error && (
        <p role="alert" style={{ color: "var(--critical)" }}>
          {error}
        </p>
      )}
      <button className="btn btn-primary" disabled={busy}>
        Create workspace
      </button>
    </form>
  );
}

export function Shell({ children }: { children: ReactNode }) {
  const router = useRouter();
  const pathname = usePathname();
  const [me, setMe] = useState<Me | null>(null);
  const [orgId, setOrgId] = useState<string | null>(null);
  const [failure, setFailure] = useState<ApiError | null>(null);
  const [creating, setCreating] = useState(false);

  const load = useCallback(
    () =>
      api<Me>("me").then(
        (data) => {
          setFailure(null);
          setMe(data);
          setOrgId((current) => current ?? localStorage.getItem("hs-org"));
        },
        (e: ApiError) => {
          if (e.status === 401) router.replace("/sign-in");
          else setFailure(e);
        },
      ),
    [router],
  );

  useEffect(() => {
    void load();
  }, [load]);

  function choose(id: string) {
    localStorage.setItem("hs-org", id);
    setOrgId(id);
  }

  function toggleTheme() {
    const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
    document.documentElement.dataset.theme = next;
    localStorage.setItem("hs-theme", next);
  }

  async function signOut() {
    await request("/api/session", { method: "DELETE" });
    localStorage.removeItem("hs-org");
    router.replace("/sign-in");
  }

  if (failure) {
    return (
      <main className="p-8">
        <ErrorState message={failure.message} requestId={failure.requestId} onRetry={load} />
      </main>
    );
  }
  if (!me) {
    return (
      <main className="p-8">
        <Loading />
      </main>
    );
  }
  const membership = me.memberships.find((m) => m.organization.id === orgId) ?? me.memberships[0];

  return (
    <div className="flex min-h-screen flex-col lg:flex-row">
      <aside
        className="space-y-5 border-b p-4 lg:w-60 lg:border-r lg:border-b-0 print:hidden"
        style={{ borderColor: "var(--border)", background: "var(--panel)" }}
      >
        <p className="font-bold">Hunt Scout Engine</p>
        {membership && (
          <label className="block text-sm">
            Workspace
            <select
              className="field mt-1"
              value={membership.organization.id}
              onChange={(e) => choose(e.target.value)}
            >
              {me.memberships.map((m) => (
                <option key={m.organization.id} value={m.organization.id}>
                  {m.organization.name}
                </option>
              ))}
            </select>
          </label>
        )}
        <nav aria-label="Main" className="space-y-1">
          {[
            ["/", "Dashboard"],
            ["/research", "Research missions"],
            ["/products", "Product Explorer"],
            ["/watchlists", "Watchlists"],
            ["/profit-lab", "Profit Lab"],
            ["/product-checks", "Product checks"],
            ["/product-rules", "Product rules"],
            ["/reference-data", "Reference data"],
            ["/data-sources", "Data sources"],
            ["/team", "Team"],
          ].map(([href, label]) => (
            <Link
              key={href}
              href={href}
              aria-current={
                pathname === href || (href !== "/" && pathname.startsWith(`${href}/`)) ? "page" : undefined
              }
              className="block rounded px-2 py-1 aria-[current=page]:font-semibold aria-[current=page]:underline"
            >
              {label}
            </Link>
          ))}
        </nav>
        <div className="text-sm">
          <p className="muted font-medium">Not built yet</p>
          <ul className="muted">
            {PLANNED.map((item) => (
              <li key={item} className="px-2">
                {item}
              </li>
            ))}
          </ul>
        </div>
        <div className="space-y-2 text-sm">
          <p className="muted break-all">{me.email}</p>
          <button type="button" className="btn w-full" onClick={() => setCreating((c) => !c)}>
            {creating ? "Close new workspace" : "New workspace"}
          </button>
          <button type="button" className="btn w-full" onClick={toggleTheme}>
            Switch theme
          </button>
          <button type="button" className="btn w-full" onClick={signOut}>
            Sign out
          </button>
        </div>
      </aside>
      <main className="min-w-0 flex-1 p-4 sm:p-6 print:p-0">
        {creating || !membership ? (
          <CreateWorkspace
            onCreated={(id) => {
              choose(id);
              setCreating(false);
              void load();
            }}
          />
        ) : (
          <WorkspaceContext.Provider
            key={membership.organization.id}
            value={{ me, org: membership.organization, role: membership.role }}
          >
            {children}
          </WorkspaceContext.Provider>
        )}
      </main>
    </div>
  );
}
