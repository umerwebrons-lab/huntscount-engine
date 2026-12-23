"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useCallback, useEffect, useState, type FormEvent } from "react";
import { HistoryChart } from "@/components/charts/history";
import { useWorkspace } from "@/components/shell";
import { Empty, ErrorState, Loading } from "@/components/states";
import { ApiError, api } from "@/lib/client";
import {
  FIGURES,
  OLD_AFTER_DAYS,
  age,
  amazonConnected,
  blankSnapshot,
  day,
  figureNote,
  labPrefill,
  money,
  movement,
  series,
  show,
  snapshotBody,
  snapshotProblems,
  type FigureKey,
  type ProductDetail,
  type Refreshed,
  type SnapshotForm,
  type Watchlist,
} from "@/lib/catalog";
import { units, usdAxis } from "@/lib/decimal";

const compact = new Intl.NumberFormat("en-US", { notation: "compact", maximumFractionDigits: 1 });
const count = (value: number) => (value >= 10_000 ? compact.format(value) : units(value));

/** The figures worth a chart, each on its own axis. */
const CHARTS: { key: FigureKey; note: string; tick: (value: number) => string }[] = [
  { key: "price", note: "", tick: (value) => usdAxis(value, value >= 10_000) },
  { key: "bsr", note: "A lower rank means more sales.", tick: count },
  { key: "review_count", note: "", tick: count },
  { key: "monthly_sales", note: "An estimate from the source named on each reading.", tick: count },
];
const LABELS = Object.fromEntries(FIGURES.map((f) => [f.key, f])) as Record<
  FigureKey,
  (typeof FIGURES)[number]
>;
const MEASURES = [
  ["weight_lb", "Weight (lb)"],
  ["length_in", "Length (in)"],
  ["width_in", "Width (in)"],
  ["height_in", "Height (in)"],
] as const;

function message(error: unknown, fallback: string): string {
  return error instanceof ApiError ? error.message : fallback;
}

export default function ProductPage() {
  const { org, role } = useWorkspace();
  const orgId = org.id;
  const canEdit = role !== "viewer";
  const router = useRouter();
  const asin = String(useParams<{ asin: string }>().asin).toUpperCase();
  const valid = /^[A-Z0-9]{10}$/.test(asin);

  const [detail, setDetail] = useState<ProductDetail | null>(null);
  const [failure, setFailure] = useState<ApiError | null>(null);
  const [watchlists, setWatchlists] = useState<Watchlist[]>([]);
  const [reading, setReading] = useState<SnapshotForm>(blankSnapshot);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [amazon, setAmazon] = useState(false);
  const [amazonNotes, setAmazonNotes] = useState<string[]>([]);

  const load = useCallback(async () => {
    if (!valid) return;
    try {
      setDetail(await api<ProductDetail>(`products/${asin}`, { orgId }));
      setFailure(null);
    } catch (e) {
      setFailure(e as ApiError);
    }
  }, [asin, orgId, valid]);

  const loadWatchlists = useCallback(
    () => api<Watchlist[]>("watchlists", { orgId }).then(setWatchlists, () => setWatchlists([])),
    [orgId],
  );

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- state is set after the fetch resolves
    void load();
    void loadWatchlists();
    api<{ key: string; state: string }[]>("providers", { orgId }).then(
      (providers) => setAmazon(amazonConnected(providers)),
      () => setAmazon(false),
    );
  }, [load, loadWatchlists, orgId]);

  const back = (
    <p className="text-sm">
      <Link href="/products" className="underline">
        Product Explorer
      </Link>
    </p>
  );

  if (!valid || failure?.status === 404) {
    return (
      <div className="max-w-3xl space-y-4">
        {back}
        <Empty title="This product is not in the catalog">
          No product with the ASIN {asin.slice(0, 20)} is in this workspace. It may have been
          deleted, or it belongs to another workspace.
        </Empty>
      </div>
    );
  }
  if (failure) {
    return (
      <div className="max-w-3xl space-y-4">
        {back}
        <ErrorState message={failure.message} requestId={failure.requestId} onRetry={load} />
      </div>
    );
  }
  if (!detail) return <Loading label="Loading the product" />;

  const { product, history } = detail;
  const name = product.title || "Untitled product";
  const days = product.observed_on ? age(product.observed_on) : 0;
  const issues = snapshotProblems(reading);
  const typed = FIGURES.some((f) => reading[f.key].trim());

  async function act(run: () => Promise<void>, fallback: string) {
    setBusy(true);
    setError("");
    setNotice("");
    setAmazonNotes([]);
    try {
      await run();
    } catch (e) {
      setError(message(e, fallback));
    } finally {
      setBusy(false);
    }
  }

  function record(event: FormEvent) {
    event.preventDefault();
    if (Object.keys(issues).length) return;
    void act(async () => {
      const next = await api<ProductDetail>(`products/${asin}/snapshots`, {
        method: "POST",
        orgId,
        body: snapshotBody(reading),
      });
      setDetail(next);
      setNotice(`Recorded the figures for ${day(reading.date)}.`);
      setReading(blankSnapshot());
    }, "Recording the figures failed.");
  }

  function refresh() {
    void act(async () => {
      const next = await api<Refreshed>(`products/${asin}/refresh`, { method: "POST", orgId });
      setDetail({ product: next.product, history: next.history });
      setNotice("Read from Amazon just now and recorded as today's figures.");
      setAmazonNotes(next.notes);
    }, "Reading from Amazon failed.");
  }

  function saveDetails(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const text = (field: string) => String(data.get(field) ?? "").trim();
    const body: Record<string, string | null> = {
      title: text("title"),
      brand: text("brand"),
      category: text("category"),
      note: text("note"),
    };
    for (const [field] of MEASURES) body[field] = text(field) || null;
    void act(async () => {
      setDetail(await api<ProductDetail>(`products/${asin}`, { method: "PATCH", orgId, body }));
      setNotice("Saved the details.");
    }, "Saving the details failed.");
  }

  function setListed(list: Watchlist, listed: boolean) {
    void act(async () => {
      await api(`watchlists/${list.id}/items/${asin}`, { method: listed ? "PUT" : "DELETE", orgId });
      await Promise.all([load(), loadWatchlists()]);
    }, "Changing the watchlist failed.");
  }

  function remove() {
    if (!confirm(`Delete “${name}” and its whole history from this workspace?`)) return;
    void act(async () => {
      await api(`products/${asin}`, { method: "DELETE", orgId });
      router.push("/products");
    }, "Deleting the product failed.");
  }

  function startModel() {
    const key = `hs-lab-${orgId}`;
    let current: Record<string, unknown> | null = null;
    try {
      current = JSON.parse(localStorage.getItem(key) ?? "null");
    } catch {
      current = null;
    }
    const inUse = current && (current.price || current.manufacturing || current.orderQty);
    if (
      inUse &&
      !confirm(
        "The Profit Lab already has numbers in it. Starting a model for this product replaces them. Saved scenarios are not affected.",
      )
    ) {
      return;
    }
    localStorage.setItem(key, JSON.stringify(labPrefill(product)));
    router.push("/profit-lab");
  }

  return (
    <div className="max-w-5xl space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          {back}
          <h1 className="text-2xl font-semibold break-words">{name}</h1>
          <p className="muted">
            ASIN {product.asin}
            {product.brand && ` · ${product.brand}`}
            {product.category && ` · ${product.category}`}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <a
            href={`https://www.amazon.com/dp/${product.asin}`}
            target="_blank"
            rel="noreferrer noopener"
            className="btn"
          >
            Open the listing on Amazon
          </a>
          {canEdit && amazon && (
            <button type="button" className="btn" disabled={busy} onClick={refresh}>
              {busy ? "Working…" : "Refresh from Amazon"}
            </button>
          )}
          <button type="button" className="btn btn-primary" onClick={startModel}>
            Start a Profit Lab model
          </button>
        </div>
      </div>

      {notice && <p role="status">{notice}</p>}
      {amazonNotes.length > 0 && (
        <ul className="panel list-disc space-y-1 pl-9 text-sm" aria-label="What was read from Amazon">
          {amazonNotes.map((note) => (
            <li key={note}>{note}</li>
          ))}
        </ul>
      )}
      {error && (
        <p role="alert" style={{ color: "var(--critical)" }}>
          {error}
        </p>
      )}
      {product.note && (
        <p className="panel whitespace-pre-wrap break-words" style={{ padding: "0.75rem 1rem" }}>
          <span className="muted block text-sm">Note</span>
          {product.note}
        </p>
      )}

      <section className="panel space-y-3" aria-labelledby="now-title">
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <h2 id="now-title" className="font-semibold">
            Latest figures
          </h2>
          {days > OLD_AFTER_DAYS && (
            <p className="text-sm">
              <span aria-hidden="true" style={{ color: "var(--warning)" }}>
                ▲{" "}
              </span>
              The newest figure is {days} days old. Prices and ranks move; record fresh numbers
              before relying on these.
            </p>
          )}
        </div>
        {product.observed_on === null ? (
          <p className="muted">
            No figures yet. Record what you read on the listing below, or import a file that
            includes this ASIN.
          </p>
        ) : (
          <dl className="grid gap-x-6 gap-y-4 sm:grid-cols-2 lg:grid-cols-4">
            {FIGURES.map(({ key, label }) => {
              const info = product.figures[key];
              return (
                <div key={key}>
                  <dt className="muted text-sm">{label}</dt>
                  <dd className="text-xl font-semibold">{show(key, product[key])}</dd>
                  <dd className="muted text-xs break-words">{info ? figureNote(info) : "Not given by any source"}</dd>
                </div>
              );
            })}
            <div>
              <dt className="muted text-sm">Revenue a month per review</dt>
              <dd className="text-xl font-semibold">{money(product.revenue_per_review)}</dd>
              <dd className="muted text-xs">
                {product.revenue_per_review === null
                  ? "Needs a revenue estimate and a review count"
                  : "The revenue estimate divided by the review count"}
              </dd>
            </div>
          </dl>
        )}
        <p className="muted text-sm">
          Size and weight:{" "}
          {MEASURES.some(([field]) => product[field] !== null)
            ? MEASURES.filter(([field]) => product[field] !== null)
                .map(([field, label]) => `${label.toLowerCase()} ${product[field]}`)
                .join(", ")
            : "not recorded"}
          .
        </p>
      </section>

      {history.length > 0 && (
        <section className="panel space-y-4" aria-labelledby="trend-title">
          <h2 id="trend-title" className="font-semibold">
            How it has moved
          </h2>
          <div className="grid gap-6 md:grid-cols-2">
            {CHARTS.map(({ key, note, tick }) => {
              const points = series(history, key);
              if (points.length === 0) return null;
              const label = LABELS[key].label;
              return (
                <div key={key} className="min-w-0 space-y-1">
                  <h3 className="font-medium">{label}</h3>
                  {points.length === 1 ? (
                    <p className="muted text-sm">
                      One reading so far: {show(key, points[0].value)} on {day(points[0].date)}. Record
                      another on a later date to see how it moves.
                    </p>
                  ) : (
                    <>
                      <p className="muted text-sm">
                        {movement(points, key)} {note}
                      </p>
                      <HistoryChart
                        name={label}
                        points={points}
                        format={(value) => show(key, value)}
                        tick={tick}
                      />
                    </>
                  )}
                </div>
              );
            })}
          </div>
        </section>
      )}

      {canEdit && (
        <section className="panel space-y-3" aria-labelledby="record-title">
          <h2 id="record-title" className="font-semibold">
            Record figures
          </h2>
          <p className="muted text-sm">
            Type what you read on the listing or in a report. Leave a field empty when you do not
            have it. The same date and source again replaces the earlier entry.
            {!amazon && (
              <>
                {" "}
                Price, rank and number of offers can be read directly once your Amazon seller
                account is connected under{" "}
                <Link href="/data-sources" className="underline">
                  Data sources
                </Link>
                .
              </>
            )}
          </p>
          <form onSubmit={record} className="space-y-3">
            <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
              <label className="flex flex-col justify-end text-sm">
                Date
                <input
                  type="date"
                  className="field mt-1"
                  required
                  max={blankSnapshot().date}
                  value={reading.date}
                  onChange={(event) => setReading({ ...reading, date: event.target.value })}
                />
              </label>
              {FIGURES.map(({ key, label, kind }) => (
                <div key={key} className="flex flex-col justify-end text-sm">
                  <label className="block">
                    {label}
                    <input
                      className="field mt-1"
                      inputMode={kind === "money" || kind === "rating" ? "decimal" : "numeric"}
                      value={reading[key]}
                      aria-invalid={Boolean(issues[key])}
                      aria-describedby={issues[key] ? `issue-${key}` : undefined}
                      onChange={(event) => setReading({ ...reading, [key]: event.target.value })}
                    />
                  </label>
                  {issues[key] && (
                    <p id={`issue-${key}`} className="text-xs" style={{ color: "var(--critical)" }}>
                      {issues[key]}
                    </p>
                  )}
                </div>
              ))}
              <label className="col-span-2 block text-sm">
                Where the figures are from
                <input
                  className="field mt-1"
                  required
                  maxLength={80}
                  value={reading.label}
                  onChange={(event) => setReading({ ...reading, label: event.target.value })}
                />
              </label>
            </div>
            <button className="btn btn-primary" disabled={busy || !typed || Object.keys(issues).length > 0}>
              Record figures
            </button>
          </form>
        </section>
      )}

      <section className="panel space-y-3" aria-labelledby="lists-title">
        <h2 id="lists-title" className="font-semibold">
          Watchlists
        </h2>
        {watchlists.length === 0 ? (
          <p className="muted text-sm">
            This workspace has no watchlists yet.{" "}
            <Link href="/watchlists" className="underline">
              Create one
            </Link>{" "}
            to group the products you are weighing up.
          </p>
        ) : (
          <ul className="flex flex-wrap gap-x-5 gap-y-2">
            {watchlists.map((list) => (
              <li key={list.id}>
                <label className="flex items-center gap-2">
                  <input
                    type="checkbox"
                    checked={product.watchlists.includes(list.id)}
                    disabled={!canEdit || busy}
                    onChange={(event) => setListed(list, event.target.checked)}
                  />
                  {list.name}
                </label>
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="panel space-y-3" aria-labelledby="history-title">
        <h2 id="history-title" className="font-semibold">
          Every reading
        </h2>
        {history.length === 0 ? (
          <p className="muted text-sm">Nothing recorded yet.</p>
        ) : (
          <div className="relative max-h-96 overflow-auto">
            <table className="numbers w-full text-sm">
              <caption className="sr-only">Each dated reading of this product, newest first</caption>
              <thead>
                <tr>
                  <th scope="col">Date</th>
                  <th scope="col">Source</th>
                  {FIGURES.map(({ key, short }) => (
                    <th key={key} scope="col" style={{ textAlign: "right" }} className="whitespace-nowrap">
                      {short}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {[...history].reverse().map((snapshot) => (
                  <tr key={snapshot.id} className="border-t" style={{ borderColor: "var(--border)" }}>
                    <th scope="row" className="whitespace-nowrap">
                      {day(snapshot.observed_on)}
                    </th>
                    <td style={{ textAlign: "left" }} className="min-w-32 break-words">
                      {snapshot.source_label}
                    </td>
                    {FIGURES.map(({ key }) => (
                      <td key={key}>{show(key, snapshot[key])}</td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {canEdit && (
        <details className="panel">
          <summary className="cursor-pointer font-medium">Edit details, note, size and weight</summary>
          <form onSubmit={saveDetails} className="mt-3 space-y-3">
            <div className="grid gap-3 sm:grid-cols-2">
              <label className="block text-sm sm:col-span-2">
                Title
                <input name="title" className="field mt-1" maxLength={500} defaultValue={product.title} />
              </label>
              <label className="block text-sm">
                Brand
                <input name="brand" className="field mt-1" maxLength={120} defaultValue={product.brand} />
              </label>
              <label className="block text-sm">
                Category
                <input name="category" className="field mt-1" maxLength={200} defaultValue={product.category} />
              </label>
              <label className="block text-sm sm:col-span-2">
                Note
                <textarea name="note" className="field mt-1" rows={3} maxLength={2000} defaultValue={product.note} />
              </label>
            </div>
            <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
              {MEASURES.map(([field, label]) => (
                <label key={field} className="block text-sm">
                  {label}
                  <input
                    name={field}
                    className="field mt-1"
                    inputMode="decimal"
                    pattern="\d{1,5}(\.\d{1,4})?"
                    title="A number such as 1.25"
                    defaultValue={product[field] ?? ""}
                  />
                </label>
              ))}
            </div>
            <div className="flex flex-wrap gap-2">
              <button className="btn btn-primary" disabled={busy}>
                Save details
              </button>
              <button type="button" className="btn" disabled={busy} onClick={remove}>
                Delete this product
              </button>
            </div>
          </form>
        </details>
      )}

      <p className="muted text-sm">
        Opening the listing is a plain link for you to follow. Hunt Scout never reads Amazon&apos;s
        website on its own.
      </p>
    </div>
  );
}
