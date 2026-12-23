"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";
import { InterestChart, SeasonChart } from "@/components/charts/interest";
import { ErrorState, Loading } from "@/components/states";
import { ApiError, api } from "@/lib/client";
import { MONTH_NAMES, leftOutText, type Fx, type Interest, type Recalls } from "@/lib/sources";
import { SourceLine } from "./source-line";

type Failure = { message: string; missing: boolean };

function failure(error: unknown): Failure {
  if (error instanceof ApiError) return { message: error.message, missing: error.status === 404 };
  return { message: "The lookup failed.", missing: false };
}

const SHOWN = 4;

/** Recalls whose product name contains the words searched. */
export function RecallsPanel({ orgId, words }: { orgId: string; words: string }) {
  const [found, setFound] = useState<Recalls | null>(null);
  const [failed, setFailed] = useState<Failure | null>(null);
  const [all, setAll] = useState(false);

  const load = useCallback(async () => {
    setFailed(null);
    try {
      setFound(await api<Recalls>(`lookups/recalls?q=${encodeURIComponent(words)}`, { orgId }));
    } catch (e) {
      setFailed(failure(e));
    }
  }, [orgId, words]);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- state is set after the fetch resolves
    void load();
  }, [load]);

  if (failed) return <ErrorState message={failed.message} onRetry={load} />;
  if (!found) return <Loading label="Searching recalls" />;

  const { recalls, total } = found.result;
  const shown = all ? recalls : recalls.slice(0, SHOWN);
  return (
    <div className="space-y-3">
      {total === 0 ? (
        <p>
          No recall has “{found.result.query}” in its product name. That is not a safety
          clearance: try the general product type, and check the rules for the category.
        </p>
      ) : (
        <>
          <p>
            {total} recall{total === 1 ? "" : "s"} with “{found.result.query}” in the product
            name, newest first.
          </p>
          <ul className="space-y-3">
            {shown.map((recall) => (
              <li
                key={recall.number + recall.title}
                className="space-y-1 border-t pt-3 text-sm"
                style={{ borderColor: "var(--border)" }}
              >
                <p className="font-medium break-words">
                  {recall.url ? (
                    <a href={recall.url} target="_blank" rel="noreferrer noopener" className="underline">
                      {recall.title || `Recall ${recall.number}`}
                    </a>
                  ) : (
                    recall.title || `Recall ${recall.number}`
                  )}
                </p>
                <p className="muted">
                  {recall.date
                    ? new Date(`${recall.date}T00:00:00`).toLocaleDateString(undefined, {
                        dateStyle: "medium",
                      })
                    : "Date not given"}
                  {recall.units && ` · ${recall.units} units`}
                  {recall.made_in.length > 0 && ` · made in ${recall.made_in.join(", ")}`}
                </p>
                {recall.hazards.map((hazard) => (
                  <p key={hazard} className="break-words">
                    Hazard: {hazard}
                  </p>
                ))}
                {recall.remedies.length > 0 && (
                  <p className="muted">Remedy: {recall.remedies.join(", ")}</p>
                )}
              </li>
            ))}
          </ul>
          {recalls.length > SHOWN && (
            <button type="button" className="btn btn-small" onClick={() => setAll((open) => !open)}>
              {all ? "Show fewer" : `Show all ${recalls.length}`}
            </button>
          )}
          {total > recalls.length && (
            <p className="muted text-sm">Only the newest {recalls.length} are listed.</p>
          )}
        </>
      )}
      <SourceLine source={found.source} caveats={found.caveats} />
    </div>
  );
}

/** Three years of page views for the Wikipedia article that best matches the words. */
export function InterestPanel({ orgId, words }: { orgId: string; words: string }) {
  const [found, setFound] = useState<Interest | null>(null);
  const [failed, setFailed] = useState<Failure | null>(null);
  // Other matching articles, kept from the search by words so that they stay on offer.
  const [others, setOthers] = useState<string[]>([]);
  const [article, setArticle] = useState<string | null>(null);

  const load = useCallback(async () => {
    setFailed(null);
    setFound(null);
    const query = article === null ? `q=${encodeURIComponent(words)}` : `article=${encodeURIComponent(article)}`;
    try {
      const answer = await api<Interest>(`lookups/interest?${query}`, { orgId });
      setFound(answer);
      if (article === null) setOthers([answer.result.article, ...answer.alternatives]);
    } catch (e) {
      setFailed(failure(e));
    }
  }, [orgId, words, article]);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- state is set after the fetch resolves
    void load();
  }, [load]);

  const choices = others.filter((title) => title !== found?.result.article);
  const switcher = choices.length > 0 && (
    <div className="flex flex-wrap items-center gap-2 text-sm">
      <span className="muted">Not the right article? Try:</span>
      {choices.map((title) => (
        <button key={title} type="button" className="btn btn-small" onClick={() => setArticle(title)}>
          {title}
        </button>
      ))}
    </div>
  );

  if (failed) {
    return failed.missing ? (
      <div className="space-y-3">
        <p>{failed.message}</p>
        {switcher}
      </div>
    ) : (
      <ErrorState message={failed.message} onRetry={load} />
    );
  }
  if (!found) return <Loading label="Reading page views" />;

  const { months, seasonality, peak_months: peaks } = found.result;
  const index = (month: number) => seasonality.find((s) => s.month === month)?.index;
  return (
    <div className="space-y-4">
      <p>
        Monthly views of the Wikipedia article{" "}
        <span className="font-medium">“{found.result.article}”</span>
        {months.length > 0 && `, ${months.length} months`}.
      </p>
      {switcher}
      {months.length === 0 ? (
        <p>The article has no page views on record for this period.</p>
      ) : (
        <InterestChart months={months} />
      )}
      {found.result.left_out && <p className="muted text-sm">{leftOutText(found.result.left_out)}</p>}
      {seasonality.length === 12 ? (
        <div className="space-y-2">
          <h3 className="font-medium">Seasonal pattern</h3>
          <p className="text-sm">
            {peaks.length > 0
              ? `Busiest: ${peaks.map((m) => `${MONTH_NAMES[m - 1]} (${index(m)}× a typical month)`).join(", ")}.`
              : "No month stands at least 15% above a typical month: interest is steady through the year."}
          </p>
          <SeasonChart seasons={seasonality} />
        </div>
      ) : (
        months.length > 0 && (
          <p className="muted text-sm">
            A seasonal pattern needs at least two years of data, so none is shown.
          </p>
        )
      )}
      <SourceLine source={found.source} caveats={found.caveats} />
    </div>
  );
}

// Currencies the European Central Bank publishes that matter most when sourcing.
const CURRENCIES = ["USD", "CNY", "EUR", "GBP", "INR", "JPY", "KRW", "MXN", "CAD", "THB", "TRY", "IDR", "MYR", "PHP", "HKD"];

/** The latest daily reference rate between two currencies. */
export function FxPanel({ orgId }: { orgId: string }) {
  const [base, setBase] = useState("USD");
  const [quote, setQuote] = useState("CNY");
  const [found, setFound] = useState<Fx | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      setFound(await api<Fx>(`lookups/fx?base=${base}&quote=${quote}`, { orgId }));
    } catch (e) {
      setFound(null);
      setError(failure(e).message);
    } finally {
      setBusy(false);
    }
  }

  const select = (label: string, value: string, change: (next: string) => void) => (
    <label className="text-sm">
      {label}
      <select className="field mt-1" value={value} onChange={(event) => change(event.target.value)}>
        {CURRENCIES.map((code) => (
          <option key={code} value={code}>
            {code}
          </option>
        ))}
      </select>
    </label>
  );

  return (
    <div className="space-y-3">
      <form onSubmit={submit} className="flex flex-wrap items-end gap-2">
        {select("From", base, setBase)}
        {select("To", quote, setQuote)}
        <button className="btn" disabled={busy || base === quote}>
          {busy ? "Looking up…" : "Get rate"}
        </button>
      </form>
      {base === quote && <p className="muted text-sm">Choose two different currencies.</p>}
      {error && (
        <p role="alert" className="text-sm" style={{ color: "var(--critical)" }}>
          {error}
        </p>
      )}
      {found && (
        <div className="space-y-2">
          <p role="status" className="text-lg font-semibold">
            1 {found.result.base} = {found.result.rate} {found.result.quote}
            <span className="muted text-sm font-normal">
              {" "}
              · reference rate for{" "}
              {new Date(`${found.result.date}T00:00:00`).toLocaleDateString(undefined, {
                dateStyle: "medium",
              })}
            </span>
          </p>
          <SourceLine source={found.source} caveats={found.caveats} />
        </div>
      )}
    </div>
  );
}
