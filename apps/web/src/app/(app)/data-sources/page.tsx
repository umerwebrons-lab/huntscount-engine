"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";
import { useWorkspace } from "@/components/shell";
import { ErrorState, Loading } from "@/components/states";
import { ApiError, api } from "@/lib/client";
import { STATES, TONE_COLORS, type Check, type Provider } from "@/lib/sources";

const CHECKABLE = new Set(["verified_live", "unverified", "failing"]);

function Status({ provider }: { provider: Provider }) {
  const state = STATES[provider.state];
  return (
    <span
      className="inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-sm whitespace-nowrap"
      style={{ borderColor: TONE_COLORS[state.tone] }}
    >
      <span aria-hidden="true" className="font-bold">
        {state.mark}
      </span>
      {state.label}
    </span>
  );
}

function when(moment: string): string {
  return new Date(moment).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
}

/** Credentials for a source the owner connects with their own account. Write-only. */
function Credentials({
  provider,
  orgId,
  onChanged,
}: {
  provider: Provider;
  orgId: string;
  onChanged: (next: Provider | null) => void;
}) {
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const values = Object.fromEntries(provider.fields.map((f) => [f.name, String(data.get(f.name) ?? "")]));
    setBusy(true);
    setError("");
    try {
      const next = await api<Provider>(`providers/${provider.key}/credential`, {
        method: "PUT",
        orgId,
        body: { values },
      });
      setOpen(false);
      onChanged(next);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Saving the credentials failed.");
    } finally {
      setBusy(false);
    }
  }

  async function remove() {
    if (!confirm(`Remove the stored credentials for ${provider.name}?`)) return;
    setBusy(true);
    setError("");
    try {
      await api(`providers/${provider.key}/credential`, { method: "DELETE", orgId });
      onChanged(null);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Removing the credentials failed.");
    } finally {
      setBusy(false);
    }
  }

  const showForm = open || !provider.has_credential;
  return (
    <div className="space-y-2 border-t pt-3 text-sm" style={{ borderColor: "var(--border)" }}>
      {provider.has_credential && (
        <div className="flex flex-wrap items-center justify-between gap-2">
          <p>
            Credentials stored
            {provider.credential_set_at && ` ${when(provider.credential_set_at)}`}. They are kept
            encrypted and are never shown again.
          </p>
          <div className="flex flex-wrap gap-2">
            <button type="button" className="btn btn-small" disabled={busy} onClick={() => setOpen((o) => !o)}>
              {open ? "Cancel" : "Replace credentials"}
            </button>
            <button type="button" className="btn btn-small" disabled={busy} onClick={() => void remove()}>
              Remove credentials
            </button>
          </div>
        </div>
      )}
      {showForm && (
        <form onSubmit={save} className="space-y-2" autoComplete="off">
          <div className="grid gap-2 sm:grid-cols-3">
            {provider.fields.map((field) => (
              <label key={field.name} className="block">
                {field.label}
                <input
                  name={field.name}
                  type={field.secret ? "password" : "text"}
                  className="field mt-1"
                  required
                  maxLength={2000}
                  autoComplete="off"
                />
              </label>
            ))}
          </div>
          <button className="btn btn-small btn-primary" disabled={busy}>
            Save credentials
          </button>
          <p className="muted">
            Saving stores them encrypted on this server. The source is shown as working only after
            a check makes a real call with them.
          </p>
        </form>
      )}
      {error && (
        <p role="alert" style={{ color: "var(--critical)" }}>
          {error}
        </p>
      )}
    </div>
  );
}

function Card({
  provider,
  canCheck,
  busy,
  onCheck,
  orgId,
  onChanged,
}: {
  provider: Provider;
  canCheck: boolean;
  busy: boolean;
  onCheck: () => void;
  orgId: string;
  onChanged: (next: Provider | null) => void;
}) {
  return (
    <li className="panel space-y-2">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <h3 className="font-semibold">{provider.name}</h3>
        <Status provider={provider} />
      </div>
      {provider.gives && <p>{provider.gives}</p>}
      {provider.note && <p className="muted text-sm">{provider.note}</p>}
      {(provider.cost || provider.terms) && (
        <p className="muted text-sm">
          {[provider.cost, provider.terms].filter(Boolean).join(" · ")}
          {provider.docs_url && (
            <>
              {" · "}
              <a href={provider.docs_url} target="_blank" rel="noreferrer noopener" className="underline">
                Official documentation
              </a>
            </>
          )}
        </p>
      )}
      {CHECKABLE.has(provider.state) && (
        <div className="flex flex-wrap items-center justify-between gap-2 text-sm">
          <p>
            {provider.last_check_at ? (
              <>
                Last real call {when(provider.last_check_at)}
                {provider.last_check_detail && `: ${provider.last_check_detail}`}
              </>
            ) : (
              "No real call has been made yet, so this source is not shown as working."
            )}
            <span className="muted">
              {" "}
              · {provider.calls_30d} call{provider.calls_30d === 1 ? "" : "s"} in 30 days
              {provider.failed_30d > 0 && `, ${provider.failed_30d} failed`}
            </span>
          </p>
          {canCheck && (
            <button type="button" className="btn btn-small" disabled={busy} onClick={onCheck}>
              {busy ? "Checking…" : "Check now"}
            </button>
          )}
        </div>
      )}
      {provider.kind === "credentials" &&
        (canCheck ? (
          <Credentials provider={provider} orgId={orgId} onChanged={onChanged} />
        ) : (
          <p className="muted text-sm">A workspace admin can connect or disconnect this source.</p>
        ))}
    </li>
  );
}

export default function DataSources() {
  const { org, role } = useWorkspace();
  const orgId = org.id;
  const isAdmin = role === "owner" || role === "admin";

  const [providers, setProviders] = useState<Provider[] | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [checking, setChecking] = useState<string[]>([]);

  const load = useCallback(async () => {
    try {
      setProviders(await api<Provider[]>("providers", { orgId }));
      setError(null);
    } catch (e) {
      setError(e as ApiError);
    }
  }, [orgId]);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- state is set after the fetch resolves
    void load();
  }, [load]);

  async function check(keys: string[]) {
    setError(null);
    setChecking(keys);
    for (const key of keys) {
      try {
        const result = await api<Check>(`providers/${key}/test`, { method: "POST", orgId });
        setProviders(
          (current) => current?.map((p) => (p.key === key ? result.provider : p)) ?? current,
        );
      } catch (e) {
        setError(e as ApiError);
      }
      setChecking((current) => current.filter((k) => k !== key));
    }
  }

  if (!providers) {
    return error ? <ErrorState message={error.message} onRetry={load} /> : <Loading />;
  }

  const keyless = providers.filter((p) => p.kind === "keyless");
  const accounts = providers.filter((p) => p.kind === "credentials");
  const own = providers.filter((p) => p.state === "manual_import");
  const planned = providers.filter((p) => p.state === "planned");
  const off = providers.filter((p) => p.state === "disabled");
  // A source that still waits for credentials is not in use, so it is not counted either way.
  const active = [...keyless, ...accounts].filter((p) => CHECKABLE.has(p.state));
  const working = active.filter((p) => p.state === "verified_live").length;
  const checkable = active.map((p) => p.key);

  const changed = (key: string) => (next: Provider | null) => {
    if (next) setProviders((current) => current?.map((p) => (p.key === key ? next : p)) ?? current);
    else void load();
  };

  const group = (title: string, note: string, items: Provider[]) =>
    items.length > 0 && (
      <section className="space-y-3" aria-label={title}>
        <div>
          <h2 className="font-semibold">{title}</h2>
          <p className="muted text-sm">{note}</p>
        </div>
        <ul className="space-y-3">
          {items.map((provider) => (
            <Card
              key={provider.key}
              provider={provider}
              canCheck={isAdmin}
              busy={checking.includes(provider.key)}
              onCheck={() => void check([provider.key])}
              orgId={orgId}
              onChanged={changed(provider.key)}
            />
          ))}
        </ul>
      </section>
    );

  return (
    <div className="max-w-4xl space-y-6">
      <div>
        <h1 className="text-2xl font-semibold">Data sources</h1>
        <p className="muted">
          Where this workspace&apos;s outside data comes from. A source is shown as working only
          after a real call to it has succeeded, and every lookup names its source.
        </p>
      </div>
      {error && <ErrorState message={error.message} requestId={error.requestId} />}
      <div className="panel flex flex-wrap items-center justify-between gap-3">
        <p role="status">
          {working} of {active.length} sources in use {working === 1 ? "is" : "are"} confirmed working.
        </p>
        {isAdmin ? (
          <button
            type="button"
            className="btn"
            disabled={checking.length > 0 || checkable.length === 0}
            onClick={() => void check(checkable)}
          >
            {checking.length > 0 ? "Checking…" : "Check all now"}
          </button>
        ) : (
          <p className="muted text-sm">A workspace admin can run the checks.</p>
        )}
      </div>
      {group("In use", "Free public sources. No key and no account are needed.", keyless)}
      {group(
        "Your own accounts",
        "Connected with credentials you create in your own account. Nothing is read until you connect it.",
        accounts,
      )}
      {group("Your own data", "Loaded by you. Nothing is fetched from anywhere.", own)}
      {group("Not built yet", "Planned next. Nothing is read from these today.", planned)}
      {group("Off", "Deliberately not used, with the reason.", off)}
    </div>
  );
}
