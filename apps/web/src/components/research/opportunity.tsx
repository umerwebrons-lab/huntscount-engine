import Link from "next/link";
import { Fragment } from "react";
import { linear } from "@/components/charts/chart";
import { StatusBadge } from "@/components/research/status";
import {
  DATA_CLASS,
  OPPORTUNITY_STATUS,
  SEVERITY,
  VERDICT,
  ageText,
  confidenceText,
  costSteps,
  count,
  dollars,
  doubtsText,
  rangeText,
  scoreMarks,
  share,
  type Dimension,
  type Doubt,
  type Economics,
  type Evidence,
  type Finding,
  type OpportunityRow,
} from "@/lib/opportunities";

type Scored = Pick<OpportunityRow, "score" | "score_low" | "score_high">;

/** Where the score sits from 0 to 100, with the band it could fall in. The words carry the figures. */
export function ScoreMeter({ row }: { row: Scored }) {
  const { low, high, score } = scoreMarks(row);
  return (
    <div>
      <div
        role="meter"
        aria-label="Score"
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={score}
        aria-valuetext={`${row.score} out of 100. Between ${row.score_low} and ${row.score_high} once what is not known becomes known.`}
        className="relative h-3 rounded-full"
        style={{ background: "var(--viz-grid)" }}
      >
        <div
          className="absolute inset-y-0 rounded-full"
          style={{
            left: `${low}%`,
            width: `max(4px, ${high - low}%)`,
            background: "var(--viz-1)",
            opacity: 0.35,
          }}
        />
        <div
          className="absolute -inset-y-1 w-1 rounded-sm"
          style={{ left: `calc(${score}% - 2px)`, background: "var(--viz-1)" }}
        />
      </div>
      <div className="muted mt-1 flex justify-between text-xs" aria-hidden="true">
        <span>0</span>
        <span>100</span>
      </div>
    </div>
  );
}

/**
 * Each part of the score beside its bar. The table is the chart: every bar sits next to its
 * numbers, and a part nothing is known about is drawn as an outline, never as a value.
 */
export function Dimensions({
  dimensions,
  unknownPoints,
  score,
}: {
  dimensions: Dimension[];
  unknownPoints: string;
  score: string;
}) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <caption className="sr-only">
          Each part of the score: its weight, its points out of 100, what it adds to the score, and
          how far its evidence can be trusted
        </caption>
        <thead className="muted text-left">
          <tr>
            <th scope="col" className="py-1 pr-3 font-normal">
              Part of the score
            </th>
            <th scope="col" className="hidden pr-3 text-right font-normal sm:table-cell">
              Weight
            </th>
            <th className="w-[30%] font-normal" aria-hidden="true" />
            <th scope="col" className="pl-3 text-right font-normal whitespace-nowrap">
              Points
            </th>
            <th scope="col" className="pl-3 text-right font-normal">
              Adds
            </th>
            <th scope="col" className="hidden pl-3 text-right font-normal sm:table-cell">
              Confidence
            </th>
          </tr>
        </thead>
        <tbody>
          {dimensions.map((d) => {
            const known = d.points !== null;
            const width = Math.min(100, Math.max(0, Number(known ? d.points : unknownPoints)));
            return (
              <tr key={d.key} className="hover:bg-[var(--surface)]">
                <th scope="row" className="py-1 pr-3 text-left font-normal">
                  {d.label}
                </th>
                <td className="muted hidden pr-3 text-right sm:table-cell">{share(d.weight)}</td>
                <td aria-hidden="true">
                  <div className="relative h-3.5">
                    <div
                      className="absolute inset-y-0 left-0 rounded-r-[4px]"
                      style={
                        known
                          ? { width: `max(2px, ${width}%)`, background: "var(--viz-1)" }
                          : { width: `${width}%`, border: "1px dashed var(--viz-total)" }
                      }
                    />
                  </div>
                </td>
                <td className="pl-3 text-right whitespace-nowrap">
                  {known ? d.points : <span className="muted">Not known</span>}
                </td>
                <td className="pl-3 text-right">{d.contribution}</td>
                <td className="hidden pl-3 text-right sm:table-cell">
                  {known && d.confidence !== null ? Number(d.confidence).toFixed(2) : "—"}
                </td>
              </tr>
            );
          })}
        </tbody>
        <tfoot>
          <tr className="font-semibold" style={{ borderTop: "1px solid var(--border)" }}>
            <th scope="row" className="py-1 pr-3 text-left">
              Score
            </th>
            <td className="hidden sm:table-cell" />
            <td aria-hidden="true" />
            <td />
            <td className="pl-3 text-right">{score}</td>
            <td className="hidden sm:table-cell" />
          </tr>
        </tfoot>
      </table>
    </div>
  );
}

/** The figures behind each part of the score, and what kind of figure each one is. */
export function Metrics({ dimensions }: { dimensions: Dimension[] }) {
  return (
    <div className="overflow-x-auto">
      <table className="numbers w-full text-sm">
        <caption className="sr-only">The figures each part of the score was worked out from</caption>
        <thead>
          <tr>
            <th scope="col">Figure</th>
            <th scope="col" className="text-right">
              Value
            </th>
            <th scope="col" className="text-right">
              Points
            </th>
            <th scope="col">Kind of figure</th>
            <th scope="col">Age</th>
            <th scope="col" className="text-right">
              Sources
            </th>
          </tr>
        </thead>
        {dimensions.map((d) => (
          <tbody key={d.key}>
            <tr style={{ borderTop: "1px solid var(--border)" }}>
              <th scope="rowgroup" colSpan={6} className="pt-2" style={{ fontWeight: 600 }}>
                {d.label}
              </th>
            </tr>
            {d.metrics.map((m) => (
              <tr key={m.key}>
                <th scope="row">{m.label}</th>
                <td>{m.shown}</td>
                <td>{m.points}</td>
                <td style={{ textAlign: "left" }}>{DATA_CLASS[m.data_class] ?? m.data_class}</td>
                <td style={{ textAlign: "left" }}>{ageText(m.age_days)}</td>
                <td>{m.sources}</td>
              </tr>
            ))}
            {(d.missing_labels ?? d.missing).map((name) => (
              <tr key={name} className="muted">
                <th scope="row">{name}</th>
                <td colSpan={5} style={{ textAlign: "left" }}>
                  Not known
                </td>
              </tr>
            ))}
          </tbody>
        ))}
      </table>
    </div>
  );
}

/** The price, each cost taken off it, the most the product may cost, and the profit left. */
export function CostWaterfall({ economics }: { economics: Economics }) {
  const rows = costSteps(economics.lines);
  const high = Math.max(...rows.flatMap((r) => [r.from, r.to]), 0.01);
  const low = Math.min(0, ...rows.flatMap((r) => [r.from, r.to]));
  const at = linear(low, high, 0, 100);
  return (
    <table className="w-full text-sm">
      <caption className="sr-only">
        The selling price, each cost taken off it for one unit, the most the product may cost to
        land, and the profit left after ads
      </caption>
      <thead className="muted text-left">
        <tr>
          <th scope="col" className="py-1 pr-3 font-normal">
            For one unit
          </th>
          <th className="w-[45%] font-normal" aria-hidden="true" />
          <th scope="col" className="pl-3 text-right font-normal">
            Amount
          </th>
        </tr>
      </thead>
      <tbody>
        {rows.map((row) => {
          const left = at(Math.min(row.from, row.to));
          const width = Math.abs(at(row.to) - at(row.from));
          const strong = row.total || row.key === "landed";
          return (
            <tr
              key={row.key}
              className={`hover:bg-[var(--surface)] ${strong ? "font-semibold" : ""}`}
              style={row.key === "profit" ? { borderTop: "1px solid var(--border)" } : undefined}
            >
              <th scope="row" className="py-1 pr-3 text-left font-[inherit]">
                {row.key === "landed" ? "The product, landed: at most" : row.label}
              </th>
              <td aria-hidden="true">
                <div className="relative h-3.5">
                  <div
                    className="absolute inset-y-0 rounded-[3px]"
                    style={{
                      left: `${left}%`,
                      width: `max(2px, ${width}%)`,
                      background:
                        row.total && row.to < 0
                          ? "var(--viz-worse)"
                          : row.total
                            ? "var(--viz-total)"
                            : "var(--viz-1)",
                    }}
                  />
                </div>
              </td>
              <td className="pl-3 text-right whitespace-nowrap">{dollars(row.amount)}</td>
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}

/** Links from a sentence to the rows of the evidence table it rests on. */
export function Cites({ keys, evidence }: { keys: string[]; evidence: Evidence[] }) {
  const known = keys
    .map((key) => evidence.find((fact) => fact.key === key))
    .filter((fact): fact is Evidence => fact !== undefined);
  if (known.length === 0) return null;
  return (
    <span className="muted text-xs">
      Rests on:{" "}
      {known.map((fact, index) => (
        <span key={fact.key}>
          {index > 0 && ", "}
          <a href={`#evidence-${fact.key}`} className="underline">
            {fact.label}
          </a>
        </span>
      ))}
    </span>
  );
}

export function Findings({
  findings,
  dimensions,
  evidence,
}: {
  findings: Finding[];
  dimensions: Dimension[];
  evidence: Evidence[];
}) {
  const groups = dimensions
    .map((d) => ({ label: d.label, found: findings.filter((f) => f.dimension === d.key) }))
    .filter((group) => group.found.length > 0);
  return (
    <div className="space-y-3">
      {groups.map((group) => (
        <div key={group.label}>
          <h3 className="muted text-sm font-medium uppercase">{group.label}</h3>
          <ul className="mt-1 space-y-2">
            {group.found.map((finding) => (
              <li key={finding.key}>
                <p>{finding.text}</p>
                <Cites keys={finding.evidence} evidence={evidence} />
              </li>
            ))}
          </ul>
        </div>
      ))}
    </div>
  );
}

export function Doubts({ doubts, evidence }: { doubts: Doubt[]; evidence: Evidence[] }) {
  return (
    <ul className="space-y-3">
      {doubts.map((doubt) => {
        const shown = SEVERITY[doubt.severity] ?? SEVERITY.note;
        return (
          <li key={doubt.key} className="flex flex-wrap items-start gap-x-3 gap-y-1 sm:flex-nowrap">
            <span className="w-24 flex-none">
              <StatusBadge shown={shown} />
            </span>
            <span className="min-w-0">
              <span className="block">{doubt.text}</span>
              <Cites keys={doubt.evidence} evidence={evidence} />
            </span>
          </li>
        );
      })}
    </ul>
  );
}

export function EvidenceTable({ evidence }: { evidence: Evidence[] }) {
  return (
    <div className="overflow-x-auto">
      <table className="numbers w-full text-sm">
        <caption className="sr-only">
          Every piece of evidence behind this result: its value, what kind of figure it is, where
          it came from and when it was true
        </caption>
        <thead>
          <tr>
            <th scope="col">Evidence</th>
            <th scope="col" className="text-right">
              Value
            </th>
            <th scope="col">Kind of figure</th>
            <th scope="col">Where it came from</th>
            <th scope="col">True on</th>
          </tr>
        </thead>
        <tbody>
          {evidence.map((fact) => (
            <tr
              key={fact.key}
              id={`evidence-${fact.key}`}
              className="border-t align-top target:bg-[var(--surface)]"
              style={{ borderColor: "var(--border)" }}
            >
              <th scope="row">{fact.label}</th>
              <td className="whitespace-nowrap">{fact.value || "—"}</td>
              <td style={{ textAlign: "left" }}>{DATA_CLASS[fact.data_class] ?? fact.data_class}</td>
              <td className="max-w-sm break-words" style={{ textAlign: "left" }}>
                {fact.source}
                {fact.method && <span className="muted block">{fact.method}</span>}
              </td>
              <td className="whitespace-nowrap" style={{ textAlign: "left" }}>
                {fact.observed_on ?? "—"}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** A run's ranked results, best first. Each row leads to the result's own page. */
export function RankedTable({ items }: { items: OpportunityRow[] }) {
  return (
    <div className="overflow-x-auto">
      <table className="numbers w-full text-sm">
        <caption className="sr-only">Ranked results, best first</caption>
        <thead>
          <tr>
            <th scope="col" className="text-right">
              {/* A narrow screen has no room for the word: it shows a sign and keeps the name. */}
              <span aria-hidden="true" className="sm:hidden">
                #
              </span>
              <span className="sr-only sm:not-sr-only">Rank</span>
            </th>
            <th scope="col">Product</th>
            <th scope="col" className="text-right">
              Score
            </th>
            <th scope="col" className="hidden sm:table-cell">
              Confidence
            </th>
            <th scope="col" className="hidden sm:table-cell">
              Evidence
            </th>
            <th scope="col" className="text-right">
              Highest landed cost
            </th>
            <th scope="col" className="hidden text-right sm:table-cell">
              Price
            </th>
            <th scope="col" className="hidden text-right sm:table-cell">
              Est. units a month
            </th>
          </tr>
        </thead>
        <tbody>
          {items.map((item) => {
            const verdict = item.verdict ? VERDICT[item.verdict] : undefined;
            return (
              <tr key={item.id} className="border-t align-top" style={{ borderColor: "var(--border)" }}>
                <td>{item.rank}</td>
                <th scope="row" className="max-w-xs [overflow-wrap:anywhere]">
                  <Link href={`/opportunities/${item.id}`} className="underline">
                    {item.title || item.asin}
                  </Link>
                  <span className="muted block text-xs">{item.asin}</span>
                  {/* On a narrow screen the two columns that are hidden are said here instead. */}
                  <span className="muted block text-xs sm:hidden">
                    {verdict ? `${verdict.label} · ` : ""}
                    {doubtsText(item.doubts_by)}
                  </span>
                </th>
                <td className="min-[360px]:whitespace-nowrap">
                  <span className="font-semibold">{item.score}</span>
                  <span className="muted block text-xs">{rangeText(item)}</span>
                </td>
                <td className="hidden whitespace-nowrap sm:table-cell" style={{ textAlign: "left" }}>
                  {confidenceText(item)}
                </td>
                <td className="hidden sm:table-cell" style={{ textAlign: "left" }}>
                  {verdict ? <StatusBadge shown={verdict} /> : "—"}
                  <span className="muted block text-xs">{doubtsText(item.doubts_by)}</span>
                </td>
                <td>{dollars(item.ceiling)}</td>
                <td className="hidden sm:table-cell">{dollars(item.price)}</td>
                <td className="hidden sm:table-cell">{count(item.monthly_units)}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

/** The results that have no place in the order, each with the reason. */
export function NotRankedTable({ items }: { items: OpportunityRow[] }) {
  return (
    <div className="overflow-x-auto">
      <table className="numbers w-full text-sm">
        <caption className="sr-only">Results that are not ranked, and why</caption>
        <thead>
          <tr>
            <th scope="col">Product</th>
            <th scope="col" className="hidden text-right sm:table-cell">
              Price
            </th>
            <th scope="col" className="hidden sm:table-cell">
              State
            </th>
            <th scope="col" className="hidden sm:table-cell">
              Why it is not ranked
            </th>
          </tr>
        </thead>
        <tbody>
          {items.map((item) => (
            <Fragment key={item.id}>
              <tr className="border-t align-top" style={{ borderColor: "var(--border)" }}>
                <th scope="row" className="max-w-xs [overflow-wrap:anywhere]">
                  <Link href={`/opportunities/${item.id}`} className="underline">
                    {item.title || item.asin}
                  </Link>
                  <span className="muted block text-xs">{item.asin}</span>
                  {item.price && <span className="muted block text-xs sm:hidden">{dollars(item.price)}</span>}
                </th>
                <td className="hidden sm:table-cell">{dollars(item.price)}</td>
                <td className="hidden sm:table-cell" style={{ textAlign: "left" }}>
                  <StatusBadge shown={OPPORTUNITY_STATUS[item.status]} />
                </td>
                <td className="hidden max-w-md sm:table-cell" style={{ textAlign: "left" }}>
                  {item.reason}
                </td>
              </tr>
              {/* On a narrow screen the state and the reason share a row of their own, the width
                  of the table, so one column is all there is to fit. */}
              <tr className="sm:hidden">
                <td className="pb-2" style={{ textAlign: "left" }}>
                  <StatusBadge shown={OPPORTUNITY_STATUS[item.status]} />
                  <span className="mt-1 block">{item.reason}</span>
                </td>
              </tr>
            </Fragment>
          ))}
        </tbody>
      </table>
    </div>
  );
}
