"use client";

import { useEffect, useState, type FormEvent } from "react";
import { ApiError, api } from "@/lib/client";
import { rateToPercent } from "@/lib/decimal";
import type { Tariff, TariffLine } from "@/lib/sources";
import { SourceLine } from "./source-line";

type Props = {
  orgId: string;
  /** Words or a code to search for straight away; the box stays editable. */
  initial?: string;
  /** Given in the Profit Lab: puts a line's general rate in the base duty row. */
  onBase?: (line: TariffLine) => void;
  /** Given in the Profit Lab: adds a duty published under a Chapter 99 heading. */
  onAdded?: (line: TariffLine) => void;
};

const SHOWN = 12;

function tariffPath(words: string): string {
  return `lookups/tariff?q=${encodeURIComponent(words)}`;
}

/** One Chapter 99 heading a tariff line points to, fetched only when asked for. */
function Heading({ orgId, code, onAdded }: { orgId: string; code: string; onAdded?: Props["onAdded"] }) {
  const [line, setLine] = useState<TariffLine | null>(null);
  const [state, setState] = useState<"idle" | "busy" | "missing" | "added">("idle");
  const [error, setError] = useState("");

  async function open() {
    setState("busy");
    setError("");
    try {
      const found = await api<Tariff>(tariffPath(code), { orgId });
      const match = found.result.lines.find((item) => item.hts === code) ?? null;
      setLine(match);
      setState(match ? "idle" : "missing");
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "The lookup failed.");
      setState("idle");
    }
  }

  if (!line) {
    return (
      <div className="text-sm">
        <button type="button" className="btn btn-small" disabled={state === "busy"} onClick={open}>
          {state === "busy" ? "Reading…" : `Read heading ${code}`}
        </button>
        {state === "missing" && <span className="muted"> The schedule has no line {code}.</span>}
        {error && (
          <span role="alert" style={{ color: "var(--critical)" }}>
            {" "}
            {error}
          </span>
        )}
      </div>
    );
  }
  return (
    <div className="space-y-1 rounded-md border p-2 text-sm" style={{ borderColor: "var(--border)" }}>
      <p className="font-medium">
        Heading {line.hts}: {line.general || "no rate published"}
      </p>
      <p className="muted">{line.description}</p>
      {line.additional_rate !== null && onAdded && (
        <button
          type="button"
          className="btn btn-small"
          onClick={() => {
            onAdded(line);
            setState("added");
          }}
        >
          {state === "added"
            ? `Added ${rateToPercent(line.additional_rate)}%`
            : `Add ${rateToPercent(line.additional_rate)}% if this applies to my product`}
        </button>
      )}
    </div>
  );
}

/** Searches the US tariff schedule by code or product words. */
export function TariffLookup({ orgId, initial = "", onBase, onAdded }: Props) {
  const [words, setWords] = useState(initial);
  const [found, setFound] = useState<Tariff | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [all, setAll] = useState(false);
  const [used, setUsed] = useState("");
  const [added, setAdded] = useState("");

  async function search(query: string) {
    setBusy(true);
    setError("");
    setAll(false);
    setUsed("");
    setAdded("");
    try {
      setFound(await api<Tariff>(tariffPath(query), { orgId }));
    } catch (e) {
      setFound(null);
      setError(e instanceof ApiError ? e.message : "The lookup failed.");
    } finally {
      setBusy(false);
    }
  }

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- state is set after the fetch resolves
    if (initial.trim().length >= 2) void search(initial.trim());
    // Runs once for the words the page was opened with.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  function submit(event: FormEvent) {
    event.preventDefault();
    if (words.trim().length >= 2) void search(words.trim());
  }

  const lines = found?.result.lines ?? [];
  const shown = all ? lines : lines.slice(0, SHOWN);
  const headings = [...new Set(lines.flatMap((line) => line.see_also))].slice(0, 6);

  return (
    <div className="space-y-3">
      <form onSubmit={submit} className="flex flex-wrap items-end gap-2">
        <label className="min-w-48 flex-1 text-sm">
          Tariff code or product words
          <input
            className="field mt-1"
            value={words}
            minLength={2}
            maxLength={80}
            placeholder="8205.51.30 or garlic press"
            onChange={(event) => setWords(event.target.value)}
          />
        </label>
        <button className="btn" disabled={busy || words.trim().length < 2}>
          {busy ? "Searching…" : "Find duty rate"}
        </button>
      </form>
      {error && (
        <p role="alert" className="text-sm" style={{ color: "var(--critical)" }}>
          {error}
        </p>
      )}
      {found && lines.length === 0 && (
        <p className="text-sm">
          The tariff schedule has no line matching “{found.result.query}”. Try the name of the
          material or the kind of article, or a tariff code.
        </p>
      )}
      {found && lines.length > 0 && (
        <div className="space-y-3">
          <p className="text-sm">
            {found.result.total} line{found.result.total === 1 ? "" : "s"} for “
            {found.result.query}”
            {found.result.release && <span className="muted"> · {found.result.release}</span>}
          </p>
          {found.result.total > 20 && (
            <p className="muted text-sm">
              Many lines match. The schedule is searched by its own wording, so try the material
              and the type of article (for example “kitchen implements”), or a tariff code.
            </p>
          )}
          <div className="relative overflow-x-auto">
            <table className="w-full text-left text-sm">
              <caption className="sr-only">Tariff lines and their general duty rates</caption>
              <thead className="muted">
                <tr>
                  <th className="py-1 pr-3 font-normal">Tariff line</th>
                  <th className="pr-3 font-normal">General rate</th>
                  {onBase && (
                    <th className="font-normal">
                      <span className="sr-only">Use</span>
                    </th>
                  )}
                </tr>
              </thead>
              <tbody>
                {shown.map((line) => (
                  <tr
                    key={line.hts}
                    className="align-top"
                    style={{ borderTop: "1px solid var(--border)" }}
                  >
                    {/* Code and description share a cell so the table fits a narrow column. */}
                    <th scope="row" className="py-1.5 pr-3 font-normal">
                      <span className="block font-medium whitespace-nowrap">{line.hts}</span>
                      <span className="block break-words">{line.description}</span>
                    </th>
                    <td className="py-1.5 pr-3">
                      {line.general || <span className="muted">Not published</span>}
                      {line.inherited_from && (
                        <span className="muted">
                          <br />
                          from {line.inherited_from}
                        </span>
                      )}
                      {line.general && line.general_rate === null && (
                        <span className="muted">
                          <br />
                          Not a plain percentage
                        </span>
                      )}
                    </td>
                    {onBase && (
                      <td className="py-1.5 text-right">
                        {line.general_rate !== null && (
                          <button
                            type="button"
                            className="btn btn-small whitespace-nowrap"
                            aria-label={`Use ${line.general} from ${line.hts} as the base duty`}
                            onClick={() => {
                              onBase(line);
                              setUsed(line.hts);
                            }}
                          >
                            {used === line.hts ? "Used" : `Use ${line.general}`}
                          </button>
                        )}
                        {line.additional_rate !== null && onAdded && (
                          <button
                            type="button"
                            className="btn btn-small whitespace-nowrap"
                            aria-label={`Add ${rateToPercent(line.additional_rate)}% from ${line.hts} as an additional duty`}
                            onClick={() => {
                              onAdded(line);
                              setAdded(line.hts);
                            }}
                          >
                            {added === line.hts
                              ? "Added"
                              : `Add ${rateToPercent(line.additional_rate)}%`}
                          </button>
                        )}
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {lines.length > SHOWN && (
            <button type="button" className="btn btn-small" onClick={() => setAll((open) => !open)}>
              {all ? "Show fewer lines" : `Show all ${lines.length} lines`}
            </button>
          )}
          {found.result.total > lines.length && (
            <p className="muted text-sm">
              Only the first {lines.length} are listed. Search for a code to narrow it down.
            </p>
          )}
          {used && (
            <p role="status" className="text-sm font-medium">
              Base duty set from {used}. Check below whether additional duties apply.
            </p>
          )}
          {headings.length > 0 && (
            <div className="space-y-2">
              <p className="text-sm">
                These lines point to Chapter 99 headings, where additional duties are published:
              </p>
              {headings.map((code) => (
                <Heading key={code} orgId={orgId} code={code} onAdded={onAdded} />
              ))}
            </div>
          )}
          <SourceLine source={found.source} caveats={found.caveats} />
        </div>
      )}
    </div>
  );
}
