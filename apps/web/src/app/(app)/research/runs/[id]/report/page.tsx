"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { useWorkspace } from "@/components/shell";
import { ErrorState, Loading } from "@/components/states";
import { ApiError, api } from "@/lib/client";
import {
  OPPORTUNITY_STATUS,
  SEVERITY,
  VERDICT,
  confidenceText,
  count,
  dollars,
  downloadReport,
  planLines,
  rangeText,
  sharedDoubts,
  type Report,
  type ReportItem,
} from "@/lib/opportunities";
import { constraintLines } from "@/lib/research";
import { ruleLabels } from "@/lib/rules";
import { useRuleSet } from "@/lib/use-rule-set";

const moment = new Intl.DateTimeFormat("en-US", { dateStyle: "long", timeStyle: "short" });

function DoubtLine({ doubt }: { doubt: { severity: string; text: string } }) {
  return (
    <li>
      {doubt.severity !== "note" && <strong>{(SEVERITY[doubt.severity] ?? SEVERITY.note).label}: </strong>}
      {doubt.text}
    </li>
  );
}

/** One ranked result. Doubts every result shares are said once above, not under each. */
function Result({ item, shared }: { item: ReportItem; shared: Set<string> }) {
  const verdict = item.verdict ? VERDICT[item.verdict] : undefined;
  const own = item.doubts.filter((doubt) => !shared.has(doubt.text));
  return (
    <article className="break-inside-avoid space-y-2 border-t pt-4" style={{ borderColor: "var(--border)" }}>
      <h3 className="font-semibold">
        {item.rank}. {item.title || item.asin}
      </h3>
      <p className="muted text-sm">
        {item.asin}
        {item.brand && ` · ${item.brand}`}
        {item.category && ` · ${item.category}`}
      </p>
      <p>
        Score {item.score} (could be {rangeText(item)}). Confidence: {confidenceText(item)}.
        {verdict && ` Evidence: ${verdict.label.toLowerCase()}.`}
        {item.ceiling &&
          ` Highest landed cost ${dollars(item.ceiling)}; at that cost a unit earns ${dollars(item.unit_profit)} and a first order costs ${dollars(item.first_order_cost)}.`}
      </p>
      {item.findings.length > 0 && (
        <ul className="list-disc space-y-1 pl-5 text-sm">
          {item.findings.map((text) => (
            <li key={text}>{text}</li>
          ))}
        </ul>
      )}
      {own.length > 0 && (
        <div className="text-sm">
          <h4 className="font-medium">
            {shared.size > 0 ? "The case against this one" : "The case against"}
          </h4>
          <ul className="list-disc space-y-1 pl-5">
            {own.map((doubt) => (
              <DoubtLine key={doubt.text} doubt={doubt} />
            ))}
          </ul>
        </div>
      )}
      {/* The doubts already name what could not be scored; this line is for a result without any. */}
      {item.doubts.length === 0 && item.unknown.length > 0 && (
        <p className="muted text-sm">Not scored for lack of evidence: {item.unknown.join(", ")}.</p>
      )}
    </article>
  );
}

export default function ReportPage() {
  const { org } = useWorkspace();
  const orgId = org.id;
  const labels = ruleLabels(useRuleSet(orgId));
  const { id } = useParams<{ id: string }>();
  const [report, setReport] = useState<Report | null>(null);
  const [failure, setFailure] = useState<ApiError | null>(null);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    try {
      setReport(await api<Report>(`runs/${id}/report`, { orgId }));
      setFailure(null);
    } catch (e) {
      setFailure(e as ApiError);
    }
  }, [id, orgId]);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- state is set after the fetch resolves
    void load();
  }, [load]);

  async function download() {
    setError("");
    try {
      await downloadReport(orgId, id);
    } catch (e) {
      setError(e instanceof Error ? e.message : "The file could not be made.");
    }
  }

  if (failure) {
    return (
      <div className="max-w-3xl space-y-3">
        <p className="text-sm">
          <Link href={`/research/runs/${id}`} className="underline">
            Back to the run
          </Link>
        </p>
        <ErrorState message={failure.message} requestId={failure.requestId} onRetry={load} />
      </div>
    );
  }
  if (!report) return <Loading label="Writing the report" />;

  const finished = report.run.finished_at ?? report.generated_at;
  const shared = sharedDoubts(report.ranked);
  const sharedTexts = new Set(shared.map((doubt) => doubt.text));
  return (
    <div className="max-w-4xl space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3 print:hidden">
        <p className="text-sm">
          <Link href={`/research/runs/${id}`} className="underline">
            Back to the run
          </Link>
        </p>
        <div className="flex flex-wrap gap-2">
          <button type="button" className="btn" onClick={() => void download()}>
            Download for a spreadsheet
          </button>
          <button type="button" className="btn btn-primary" onClick={() => window.print()}>
            Print or save as PDF
          </button>
        </div>
      </div>
      {error && (
        <p role="alert" className="print:hidden" style={{ color: "var(--critical)" }}>
          {error}
        </p>
      )}

      <header className="space-y-1">
        <p className="muted text-sm">Research report · {org.name}</p>
        <h1 className="text-2xl font-semibold break-words">{report.mission.name}</h1>
        <p className="muted text-sm">
          Run finished {moment.format(new Date(finished))} · attempt {report.run.attempt}
          {report.run.status === "completed_partial" && " · completed with gaps"}
        </p>
        <p className="pt-2">{report.run.summary}</p>
      </header>

      <section className="space-y-2" aria-labelledby="limits-heading">
        <h2 id="limits-heading" className="text-lg font-semibold">
          What this report is not
        </h2>
        <ul className="list-disc space-y-1 pl-5 text-sm">
          {report.limits.map((limit) => (
            <li key={limit}>{limit}</li>
          ))}
        </ul>
      </section>

      <section className="space-y-2" aria-labelledby="asked-heading">
        <h2 id="asked-heading" className="text-lg font-semibold">
          What was asked
        </h2>
        <table className="numbers w-full text-sm">
          <tbody>
            {constraintLines(report.constraints, labels).map((line) => (
              <tr key={line.label}>
                <th scope="row">{line.label}</th>
                <td>{line.value}</td>
              </tr>
            ))}
            {report.plan &&
              planLines(report.plan)
                .filter((line) => line.isDefault)
                .map((line) => (
                  <tr key={line.label}>
                    <th scope="row">{line.label}</th>
                    <td>
                      {line.value} <span className="muted">(default)</span>
                    </td>
                  </tr>
                ))}
          </tbody>
        </table>
      </section>

      <section className="space-y-3" aria-labelledby="ranked-heading">
        <h2 id="ranked-heading" className="text-lg font-semibold">
          Ranked results
        </h2>
        {report.ranked.length === 0 ? (
          <p>No result could be ranked. The list below says what each one is missing.</p>
        ) : (
          <>
            <div className="overflow-x-auto">
              <table className="numbers w-full text-sm">
                <caption className="sr-only">Ranked results, best first</caption>
                <thead>
                  <tr>
                    <th scope="col" className="text-right">
                      Rank
                    </th>
                    <th scope="col">Product</th>
                    <th scope="col" className="text-right">
                      Score
                    </th>
                    <th scope="col">Confidence</th>
                    <th scope="col">Evidence</th>
                    <th scope="col" className="text-right">
                      Highest landed cost
                    </th>
                    <th scope="col" className="text-right">
                      Price
                    </th>
                    <th scope="col" className="text-right">
                      Est. units a month
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {report.ranked.map((item) => (
                    <tr key={item.id} className="border-t align-top" style={{ borderColor: "var(--border)" }}>
                      <td>{item.rank}</td>
                      <th scope="row">
                        <span className="break-words">{item.title || item.asin}</span>
                        <span className="muted block text-xs">{item.asin}</span>
                      </th>
                      <td className="whitespace-nowrap">
                        {item.score}
                        <span className="muted block text-xs">{rangeText(item)}</span>
                      </td>
                      <td style={{ textAlign: "left" }}>{confidenceText(item)}</td>
                      <td style={{ textAlign: "left" }}>
                        {item.verdict ? (VERDICT[item.verdict]?.label ?? item.verdict) : "—"}
                      </td>
                      <td>{dollars(item.ceiling)}</td>
                      <td>{dollars(item.price)}</td>
                      <td>{count(item.monthly_units)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {shared.length > 0 && (
              <div className="break-inside-avoid space-y-1 text-sm">
                <h3 className="font-semibold">The case against every result above</h3>
                <p className="muted">
                  These doubts stand against each ranked result. They are said once here and not
                  repeated below.
                </p>
                <ul className="list-disc space-y-1 pl-5">
                  {shared.map((doubt) => (
                    <DoubtLine key={doubt.text} doubt={doubt} />
                  ))}
                </ul>
              </div>
            )}
            {report.ranked.map((item) => (
              <Result key={item.id} item={item} shared={sharedTexts} />
            ))}
          </>
        )}
      </section>

      {report.not_ranked.length > 0 && (
        <section className="space-y-2" aria-labelledby="unranked-heading">
          <h2 id="unranked-heading" className="text-lg font-semibold">
            Not ranked
          </h2>
          <ul className="space-y-2 text-sm">
            {report.not_ranked.map((item) => (
              <li key={item.id} className="break-inside-avoid">
                <strong>{item.title || item.asin}</strong> <span className="muted">({item.asin})</span>
                {" · "}
                {OPPORTUNITY_STATUS[item.status].label}. {item.reason}
              </li>
            ))}
          </ul>
        </section>
      )}

      {(report.notes.length > 0 || report.failures.length > 0) && (
        <section className="space-y-2" aria-labelledby="notes-heading">
          <h2 id="notes-heading" className="text-lg font-semibold">
            Notes from the run
          </h2>
          <ul className="list-disc space-y-1 pl-5 text-sm">
            {report.failures.map((failure) => (
              <li key={failure}>
                <strong>Could not be done: </strong>
                {failure}
              </li>
            ))}
            {report.notes.map((note) => (
              <li key={note}>{note}</li>
            ))}
          </ul>
        </section>
      )}

      <p className="muted text-xs">
        Written {moment.format(new Date(report.generated_at))} from what the run stored. Nothing was
        scored again.
      </p>
    </div>
  );
}
