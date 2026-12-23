"use client";

import Link from "next/link";
import { useCallback, useEffect, useState, type ChangeEvent, type FormEvent } from "react";
import { useWorkspace } from "@/components/shell";
import { Empty } from "@/components/states";
import { ApiError, api } from "@/lib/client";
import {
  MAX_FILE_BYTES,
  day,
  decodeFile,
  todayUtc,
  type ImportRecord,
  type Preview,
} from "@/lib/catalog";

type Loaded = { filename: string; content: string; preview: Preview };

function message(error: unknown, fallback: string): string {
  return error instanceof ApiError ? error.message : fallback;
}

export default function ImportProducts() {
  const { org, role } = useWorkspace();
  const orgId = org.id;

  const [loaded, setLoaded] = useState<Loaded | null>(null);
  const [mapping, setMapping] = useState<Record<string, string>>({});
  const [label, setLabel] = useState("");
  const [date, setDate] = useState(todayUtc);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<ImportRecord | null>(null);
  const [past, setPast] = useState<ImportRecord[]>([]);

  const loadPast = useCallback(
    () => api<ImportRecord[]>("imports", { orgId }).then(setPast, () => setPast([])),
    [orgId],
  );

  useEffect(() => {
    void loadPast();
  }, [loadPast]);

  async function choose(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    setError("");
    setResult(null);
    setLoaded(null);
    if (!file) return;
    if (file.size > MAX_FILE_BYTES) {
      setError("This file is larger than 3 MB. Split it and import the parts.");
      return;
    }
    setBusy(true);
    try {
      const content = decodeFile(await file.arrayBuffer());
      const preview = await api<Preview>("imports/preview", { method: "POST", orgId, body: { content } });
      setLoaded({ filename: file.name, content, preview });
      setMapping(
        Object.fromEntries(Object.entries(preview.suggested).map(([key, header]) => [key, header ?? ""])),
      );
      setLabel(file.name.replace(/\.[^.]+$/, "").slice(0, 80));
    } catch (e) {
      setError(message(e, "The file could not be read."));
    } finally {
      setBusy(false);
    }
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!loaded) return;
    setBusy(true);
    setError("");
    try {
      const record = await api<ImportRecord>("imports", {
        method: "POST",
        orgId,
        body: {
          filename: loaded.filename.slice(0, 200),
          content: loaded.content,
          mapping: Object.fromEntries(Object.entries(mapping).filter(([, header]) => header)),
          source_label: label.trim(),
          observed_on: date,
        },
      });
      setResult(record);
      setLoaded(null);
      await loadPast();
    } catch (e) {
      setError(message(e, "The import failed."));
    } finally {
      setBusy(false);
    }
  }

  const intro = (
    <div>
      <p className="text-sm">
        <Link href="/products" className="underline">
          Product Explorer
        </Link>
      </p>
      <h1 className="text-2xl font-semibold">Import a product file</h1>
      <p className="muted">
        Any CSV with an ASIN column works: an export from a research tool you use, an Amazon report,
        or your own spreadsheet. You say which column holds what before anything is stored.
      </p>
    </div>
  );

  if (role === "viewer") {
    return (
      <div className="max-w-4xl space-y-5">
        {intro}
        <Empty title="Your role can read, not import">
          Importing changes the catalog, so it needs the researcher role or above. Ask a workspace
          admin to change your role.
        </Empty>
      </div>
    );
  }

  const used = Object.values(mapping).filter(Boolean);
  const repeated = used.find((header, index) => used.indexOf(header) !== index);
  const sample = (header: string) => {
    const position = loaded?.preview.headers.indexOf(header) ?? -1;
    return position < 0 ? "" : (loaded?.preview.sample[0]?.[position] ?? "");
  };

  return (
    <div className="max-w-4xl space-y-5">
      {intro}

      <section className="panel space-y-3" aria-labelledby="file-title">
        <h2 id="file-title" className="font-semibold">
          1. Choose the file
        </h2>
        <label className="block">
          CSV file
          <input
            type="file"
            accept=".csv,.tsv,.txt,text/csv,text/plain"
            className="field mt-1"
            onChange={(event) => void choose(event)}
          />
        </label>
        <p className="muted text-sm">
          Up to 3 MB and 5,000 rows. Comma, semicolon and tab separated files are all read.
        </p>
        {busy && !loaded && <p role="status">Reading the file…</p>}
      </section>

      {error && (
        <p role="alert" className="panel" style={{ borderColor: "var(--critical)", color: "var(--critical)" }}>
          {error}
        </p>
      )}

      {loaded && (
        <form onSubmit={submit} className="space-y-5">
          <section className="panel space-y-3" aria-labelledby="columns-title">
            <h2 id="columns-title" className="font-semibold">
              2. Match the columns
            </h2>
            <p className="muted text-sm">
              {loaded.filename} has {loaded.preview.row_count.toLocaleString("en-US")} row
              {loaded.preview.row_count === 1 ? "" : "s"} and {loaded.preview.headers.length} columns.
              The matches below are guesses from the column headings; check each one. A field left
              as “Not in this file” is not touched.
            </p>
            <div className="relative overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="muted text-left">
                    <th scope="col" className="py-1 pr-3 font-normal">
                      Field
                    </th>
                    <th scope="col" className="py-1 pr-3 font-normal">
                      Column in the file
                    </th>
                    <th scope="col" className="py-1 font-normal">
                      First row
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {loaded.preview.targets.map((field) => (
                    <tr key={field.key} className="border-t" style={{ borderColor: "var(--border)" }}>
                      <th scope="row" className="py-1.5 pr-3 text-left font-normal">
                        <label htmlFor={`map-${field.key}`}>
                          {field.label}
                          {field.required && <span className="muted"> (required)</span>}
                        </label>
                      </th>
                      <td className="py-1.5 pr-3">
                        <select
                          id={`map-${field.key}`}
                          className="field"
                          required={field.required}
                          value={mapping[field.key] ?? ""}
                          onChange={(event) => setMapping((m) => ({ ...m, [field.key]: event.target.value }))}
                        >
                          <option value="">Not in this file</option>
                          {loaded.preview.headers.map((header) => (
                            <option key={header}>{header}</option>
                          ))}
                        </select>
                      </td>
                      <td className="muted max-w-48 truncate py-1.5">{sample(mapping[field.key] ?? "")}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {repeated && (
              <p role="alert" style={{ color: "var(--critical)" }}>
                The column “{repeated}” is chosen for more than one field. A column can fill only one.
              </p>
            )}
          </section>

          <section className="panel space-y-3" aria-labelledby="about-title">
            <h2 id="about-title" className="font-semibold">
              3. Say what the file is
            </h2>
            <div className="grid gap-3 sm:grid-cols-2">
              <label className="block">
                Where the figures are from
                <input
                  className="field mt-1"
                  required
                  maxLength={80}
                  value={label}
                  onChange={(event) => setLabel(event.target.value)}
                />
                <span className="muted block text-sm">
                  Shown beside every figure from this file, for example the tool&apos;s name.
                </span>
              </label>
              <label className="block">
                Date the figures were true
                <input
                  type="date"
                  className="field mt-1"
                  required
                  max={todayUtc()}
                  value={date}
                  onChange={(event) => setDate(event.target.value)}
                />
                <span className="muted block text-sm">
                  Usually the day the file was exported. Newer figures always win over older ones.
                </span>
              </label>
            </div>
            <button className="btn btn-primary" disabled={busy || Boolean(repeated) || !label.trim()}>
              {busy
                ? "Importing…"
                : `Import ${loaded.preview.row_count.toLocaleString("en-US")} row${loaded.preview.row_count === 1 ? "" : "s"}`}
            </button>
          </section>
        </form>
      )}

      {result && (
        <section className="panel space-y-3" role="status" aria-labelledby="result-title">
          <h2 id="result-title" className="font-semibold">
            Imported {result.filename}
          </h2>
          <p>
            {result.created_count.toLocaleString("en-US")} new product
            {result.created_count === 1 ? "" : "s"}, {result.updated_count.toLocaleString("en-US")} already
            in the catalog and updated, {result.skipped_count.toLocaleString("en-US")} row
            {result.skipped_count === 1 ? "" : "s"} skipped.
          </p>
          {result.problems.length > 0 && (
            <div>
              <p className="font-medium">Rows with something that could not be read</p>
              <p className="muted text-sm">
                A value that could not be read was left empty, never guessed. A row without a usable
                ASIN was skipped.
              </p>
              <ul className="mt-2 max-h-64 space-y-1 overflow-auto text-sm">
                {result.problems.map((problem) => (
                  <li key={`${problem.line}-${problem.message}`}>
                    Line {problem.line}: {problem.message}
                  </li>
                ))}
              </ul>
            </div>
          )}
          <Link href="/products" className="btn btn-primary inline-block">
            See the products
          </Link>
        </section>
      )}

      <section className="panel space-y-3" aria-labelledby="past-title">
        <h2 id="past-title" className="font-semibold">
          Recent imports
        </h2>
        {past.length === 0 ? (
          <p className="muted text-sm">Nothing has been imported into this workspace yet.</p>
        ) : (
          <div className="relative overflow-x-auto">
            <table className="numbers w-full text-sm">
              <thead>
                <tr>
                  <th scope="col">File</th>
                  <th scope="col">Figures from</th>
                  <th scope="col">Dated</th>
                  <th scope="col" style={{ textAlign: "right" }}>
                    New
                  </th>
                  <th scope="col" style={{ textAlign: "right" }}>
                    Updated
                  </th>
                  <th scope="col" style={{ textAlign: "right" }}>
                    Skipped
                  </th>
                </tr>
              </thead>
              <tbody>
                {past.map((record) => (
                  <tr key={record.id}>
                    <th scope="row" className="break-all">
                      {record.filename}
                    </th>
                    <td style={{ textAlign: "left" }}>{record.source_label}</td>
                    <td style={{ textAlign: "left" }} className="whitespace-nowrap">
                      {day(record.observed_on)}
                    </td>
                    <td>{record.created_count.toLocaleString("en-US")}</td>
                    <td>{record.updated_count.toLocaleString("en-US")}</td>
                    <td>{record.skipped_count.toLocaleString("en-US")}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
