"use client";

import { useCallback, useEffect, useState } from "react";
import type { FormEvent } from "react";
import { useWorkspace } from "@/components/shell";
import { ErrorState, Loading } from "@/components/states";
import { ApiError, api } from "@/lib/client";
import {
  KIND_LABELS,
  STATUS_LABELS,
  period,
  type TableDetail,
  type TableKind,
  type TableRow,
  type Template,
} from "@/lib/reference";

type Draft = {
  id: string | null;
  kind: TableKind;
  name: string;
  version: string;
  effective_from: string;
  effective_to: string;
  source_url: string;
  note: string;
  data: string;
};

const KINDS = Object.keys(KIND_LABELS) as TableKind[];

function toDraft(table: TableDetail, copy: boolean): Draft {
  return {
    id: copy ? null : table.id,
    kind: table.kind,
    name: table.name,
    version: copy ? "" : table.version,
    effective_from: table.effective_from,
    effective_to: table.effective_to ?? "",
    source_url: table.source_url,
    note: table.note,
    data: JSON.stringify(table.data, null, 2),
  };
}

function Editor({
  draft,
  orgId,
  onDone,
  onCancel,
}: {
  draft: Draft;
  orgId: string;
  onDone: () => void;
  onCancel: () => void;
}) {
  const [value, setValue] = useState(draft);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const set = (patch: Partial<Draft>) => setValue((current) => ({ ...current, ...patch }));

  async function submit(event: FormEvent) {
    event.preventDefault();
    setError("");
    let data: unknown;
    try {
      data = JSON.parse(value.data);
    } catch {
      setError("The table data is not valid JSON.");
      return;
    }
    setBusy(true);
    try {
      await api(value.id ? `reference-tables/${value.id}` : "reference-tables", {
        method: value.id ? "PUT" : "POST",
        orgId,
        body: {
          kind: value.kind,
          name: value.name.trim(),
          version: value.version.trim(),
          effective_from: value.effective_from,
          effective_to: value.effective_to || null,
          source_url: value.source_url.trim(),
          note: value.note,
          data,
        },
      });
      onDone();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Saving failed.");
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} className="panel space-y-3">
      <h2 className="font-semibold">{value.id ? "Edit draft table" : "New draft table"}</h2>
      <div className="grid gap-3 sm:grid-cols-2">
        <label className="block text-sm">
          Kind
          <select
            className="field mt-1"
            value={value.kind}
            disabled={value.id !== null}
            onChange={(event) => set({ kind: event.target.value as TableKind })}
          >
            {KINDS.map((kind) => (
              <option key={kind} value={kind}>
                {KIND_LABELS[kind]}
              </option>
            ))}
          </select>
        </label>
        <label className="block text-sm">
          Name
          <input
            className="field mt-1"
            required
            maxLength={120}
            value={value.name}
            onChange={(event) => set({ name: event.target.value })}
          />
        </label>
        <label className="block text-sm">
          Version
          <input
            className="field mt-1"
            required
            maxLength={40}
            pattern="[A-Za-z0-9._\-]{1,40}"
            title="Letters, digits, dots, dashes and underscores"
            value={value.version}
            onChange={(event) => set({ version: event.target.value })}
          />
        </label>
        <label className="block text-sm">
          Source page (https)
          <input
            className="field mt-1"
            type="url"
            required
            maxLength={500}
            value={value.source_url}
            onChange={(event) => set({ source_url: event.target.value })}
          />
        </label>
        <label className="block text-sm">
          In force from
          <input
            className="field mt-1"
            type="date"
            required
            value={value.effective_from}
            onChange={(event) => set({ effective_from: event.target.value })}
          />
        </label>
        <label className="block text-sm">
          In force until (optional)
          <input
            className="field mt-1"
            type="date"
            value={value.effective_to}
            onChange={(event) => set({ effective_to: event.target.value })}
          />
        </label>
      </div>
      <label className="block text-sm">
        Note
        <input
          className="field mt-1"
          maxLength={1000}
          value={value.note}
          onChange={(event) => set({ note: event.target.value })}
        />
      </label>
      <label className="block text-sm">
        Table data (JSON). Amounts and rates are written as text, for example &quot;3.06&quot;.
        <textarea
          className="field mt-1 font-mono text-sm"
          rows={16}
          spellCheck={false}
          required
          value={value.data}
          onChange={(event) => set({ data: event.target.value })}
        />
      </label>
      {error && (
        <p role="alert" style={{ color: "var(--critical)" }}>
          {error}
        </p>
      )}
      <div className="flex gap-2">
        <button className="btn btn-primary" disabled={busy}>
          Save draft
        </button>
        <button type="button" className="btn" onClick={onCancel}>
          Cancel
        </button>
      </div>
    </form>
  );
}

export default function ReferenceData() {
  const { org, role } = useWorkspace();
  const orgId = org.id;
  const isAdmin = role === "owner" || role === "admin";

  const [tables, setTables] = useState<TableRow[] | null>(null);
  const [templates, setTemplates] = useState<Template[]>([]);
  const [error, setError] = useState<ApiError | null>(null);
  const [draft, setDraft] = useState<Draft | null>(null);
  const [viewing, setViewing] = useState<TableDetail | null>(null);

  const load = useCallback(async () => {
    try {
      const [rows, available] = await Promise.all([
        api<TableRow[]>("reference-tables", { orgId }),
        api<Template[]>("reference-templates", { orgId }),
      ]);
      setTables(rows);
      setTemplates(available);
    } catch (e) {
      setError(e as ApiError);
    }
  }, [orgId]);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- state is set after the fetch resolves
    void load();
  }, [load]);

  async function act(action: () => Promise<unknown>) {
    setError(null);
    try {
      await action();
    } catch (e) {
      setError(e as ApiError);
    }
    await load();
  }

  const post = (path: string) => act(() => api(path, { method: "POST", orgId }));
  const detail = (id: string) => api<TableDetail>(`reference-tables/${id}`, { orgId });

  function confirmTable(table: TableRow) {
    const sure = confirm(
      `Confirm “${table.name}”?\n\nThis records that you checked every value against the source page. A confirmed table can no longer be edited.`,
    );
    if (sure) void post(`reference-tables/${table.id}/verify`);
  }

  if (!tables) {
    return error ? <ErrorState message={error.message} onRetry={load} /> : <Loading />;
  }

  const have = new Set(tables.map((t) => `${t.kind}:${t.version}`));
  const pending = templates.filter((t) => !have.has(`${t.kind}:${t.version}`));

  return (
    <div className="max-w-5xl space-y-6">
      <div>
        <h1 className="text-2xl font-semibold">Reference data</h1>
        <p className="muted">
          Amazon fee schedules and customs rates used by the Profit Lab. They change, so each table
          has a source page, the dates it is in force and a record of who confirmed it.
        </p>
      </div>
      {error && <ErrorState message={error.message} requestId={error.requestId} />}

      {draft && (
        <Editor
          key={draft.id ?? "new"}
          draft={draft}
          orgId={orgId}
          onCancel={() => setDraft(null)}
          onDone={() => {
            setDraft(null);
            void load();
          }}
        />
      )}

      <section className="panel space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="font-semibold">Tables in this workspace</h2>
          {isAdmin && !draft && (
            <button
              type="button"
              className="btn btn-small"
              onClick={() =>
                setDraft({
                  id: null,
                  kind: "tariff_set",
                  name: "",
                  version: "",
                  effective_from: "",
                  effective_to: "",
                  source_url: "",
                  note: "",
                  data: "{}",
                })
              }
            >
              New table
            </button>
          )}
        </div>
        {tables.length === 0 ? (
          <p className="muted">
            No tables yet. Until one covers today&apos;s date, the Profit Lab cannot look fees up and
            you enter them yourself.
          </p>
        ) : (
          <div className="relative overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="muted">
                <tr>
                  <th className="py-1 pr-3 font-normal">Table</th>
                  <th className="pr-3 font-normal">In force</th>
                  <th className="pr-3 font-normal">Status</th>
                  <th className="font-normal">
                    <span className="sr-only">Actions</span>
                  </th>
                </tr>
              </thead>
              <tbody>
                {tables.map((table) => (
                  <tr key={table.id} className="align-top" style={{ borderTop: "1px solid var(--border)" }}>
                    <td className="py-2 pr-3">
                      <span className="font-medium">{table.name}</span>
                      <br />
                      <span className="muted">
                        {KIND_LABELS[table.kind]} · version {table.version} ·{" "}
                        <a
                          href={table.source_url}
                          target="_blank"
                          rel="noreferrer noopener"
                          className="underline"
                        >
                          source page
                        </a>
                      </span>
                    </td>
                    <td className="py-2 pr-3 whitespace-nowrap">
                      {period(table.effective_from, table.effective_to)}
                    </td>
                    <td className="py-2 pr-3">
                      <span>{STATUS_LABELS[table.status]}</span>
                      {table.verified_at && (
                        <span className="muted">
                          <br />
                          {new Date(table.verified_at).toLocaleDateString()}
                        </span>
                      )}
                    </td>
                    <td className="py-2">
                      <div className="flex flex-wrap justify-end gap-1.5">
                        <button
                          type="button"
                          className="btn btn-small"
                          onClick={() =>
                            viewing?.id === table.id
                              ? setViewing(null)
                              : void act(async () => setViewing(await detail(table.id)))
                          }
                        >
                          {viewing?.id === table.id ? "Hide values" : "View values"}
                        </button>
                        {isAdmin && table.status === "draft" && (
                          <>
                            <button
                              type="button"
                              className="btn btn-small btn-primary"
                              onClick={() => confirmTable(table)}
                            >
                              Confirm
                            </button>
                            <button
                              type="button"
                              className="btn btn-small"
                              onClick={() =>
                                void act(async () => setDraft(toDraft(await detail(table.id), false)))
                              }
                            >
                              Edit
                            </button>
                            <button
                              type="button"
                              className="btn btn-small"
                              onClick={() => {
                                if (!confirm(`Delete the draft “${table.name}”?`)) return;
                                void act(() =>
                                  api(`reference-tables/${table.id}`, { method: "DELETE", orgId }),
                                );
                              }}
                            >
                              Delete
                            </button>
                          </>
                        )}
                        {isAdmin && table.status === "verified" && (
                          <button
                            type="button"
                            className="btn btn-small"
                            onClick={() => {
                              if (!confirm(`Retire “${table.name}”? It will stop being used.`)) return;
                              void post(`reference-tables/${table.id}/retire`);
                            }}
                          >
                            Retire
                          </button>
                        )}
                        {isAdmin && (
                          <button
                            type="button"
                            className="btn btn-small"
                            onClick={() =>
                              void act(async () => setDraft(toDraft(await detail(table.id), true)))
                            }
                          >
                            Copy as new
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {viewing && (
          <div>
            <h3 className="text-sm font-medium">
              {viewing.name}, version {viewing.version}
            </h3>
            {viewing.note && <p className="muted text-sm">{viewing.note}</p>}
            <pre
              className="mt-1 max-h-96 overflow-auto rounded-md border p-3 text-xs"
              style={{ borderColor: "var(--border)" }}
              tabIndex={0}
            >
              {JSON.stringify(viewing.data, null, 2)}
            </pre>
          </div>
        )}
        <p className="muted text-sm">
          A draft answers lookups, but every figure from it is marked as an assumption until someone
          confirms it. When two tables cover the same date, a confirmed one is used first.
        </p>
      </section>

      <section className="panel space-y-3">
        <h2 className="font-semibold">Starter tables</h2>
        <p className="muted text-sm">
          Copied by hand from Amazon&apos;s published US fee pages in December 2026. They are added as
          drafts: open the source page, check the values, then confirm.
        </p>
        {pending.length === 0 ? (
          <p className="muted">Every starter table is already in this workspace.</p>
        ) : (
          <ul className="space-y-2">
            {pending.map((template) => (
              <li
                key={template.slug}
                className="flex flex-wrap items-start justify-between gap-2 border-t pt-2"
                style={{ borderColor: "var(--border)" }}
              >
                <div className="min-w-0 text-sm">
                  <p className="font-medium">{template.name}</p>
                  <p className="muted">
                    {KIND_LABELS[template.kind]} · {period(template.effective_from, template.effective_to)} ·{" "}
                    <a
                      href={template.source_url}
                      target="_blank"
                      rel="noreferrer noopener"
                      className="underline"
                    >
                      source page
                    </a>
                  </p>
                </div>
                {isAdmin && (
                  <button
                    type="button"
                    className="btn btn-small"
                    onClick={() => void post(`reference-templates/${template.slug}/import`)}
                  >
                    Add as draft<span className="sr-only">: {template.name}</span>
                  </button>
                )}
              </li>
            ))}
          </ul>
        )}
        {isAdmin && pending.length > 1 && (
          <button
            type="button"
            className="btn"
            onClick={() =>
              void act(async () => {
                for (const template of pending) {
                  await api(`reference-templates/${template.slug}/import`, { method: "POST", orgId });
                }
              })
            }
          >
            Add all {pending.length} as drafts
          </button>
        )}
        {!isAdmin && (
          <p className="muted text-sm">Only an owner or admin can add or confirm tables.</p>
        )}
      </section>
    </div>
  );
}
