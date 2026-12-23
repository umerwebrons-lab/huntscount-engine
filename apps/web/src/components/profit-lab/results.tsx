"use client";

import type { ReactNode } from "react";
import { CashCurve } from "@/components/charts/cash-curve";
import { RiskHistogram } from "@/components/charts/histogram";
import { Tornado } from "@/components/charts/tornado";
import { Waterfall } from "@/components/charts/waterfall";
import { percent, units, usd } from "@/lib/decimal";
import {
  CASES,
  DRIVER_LABELS,
  crossingText,
  driverChange,
  type CashflowOut,
  type Cases,
  type RiskOut,
  type Sensitivity,
  type Spread,
  type UnitOut,
  type Warning,
} from "@/lib/profit-lab";

export type Results = {
  cases: Cases<UnitOut>;
  sensitivity: Sensitivity;
  cashflow: CashflowOut | null;
};

const MISSING = "Not available";

function Tile({ label, value, note }: { label: string; value: string; note?: ReactNode }) {
  return (
    <div className="panel" style={{ padding: "0.875rem 1rem" }}>
      <dt className="muted text-sm">{label}</dt>
      <dd className="text-2xl font-semibold">{value}</dd>
      {note && <dd className="muted text-sm">{note}</dd>}
    </div>
  );
}

/** A status is never colour alone: the icon shape and the words carry it too. */
function Status({ kind, children }: { kind: "good" | "warning" | "bad"; children: ReactNode }) {
  const color = { good: "var(--good)", warning: "var(--warning)", bad: "var(--critical)" }[kind];
  return (
    <p className="flex items-start gap-2">
      <svg width="18" height="18" viewBox="0 0 18 18" aria-hidden="true" className="mt-0.5 flex-none">
        {kind === "good" ? (
          <>
            <circle cx="9" cy="9" r="8" fill={color} />
            <path d="M5 9.4l2.6 2.6L13 6.6" fill="none" stroke="var(--panel)" strokeWidth="2" />
          </>
        ) : kind === "warning" ? (
          <>
            <path d="M9 1.5l8 14.5H1z" fill={color} />
            <path d="M9 6.5v4.5M9 13v1.2" stroke="#16191d" strokeWidth="1.8" />
          </>
        ) : (
          <>
            <circle cx="9" cy="9" r="8" fill={color} />
            <path d="M6 6l6 6M12 6l-6 6" stroke="var(--panel)" strokeWidth="2" />
          </>
        )}
      </svg>
      <span>{children}</span>
    </p>
  );
}

function Panel({ title, note, children }: { title: string; note?: string; children: ReactNode }) {
  return (
    <section className="panel space-y-3">
      <div>
        <h2 className="font-semibold">{title}</h2>
        {note && <p className="muted text-sm">{note}</p>}
      </div>
      {children}
    </section>
  );
}

function Warnings({ warnings }: { warnings: Warning[] }) {
  const unique = warnings.filter((w, i) => warnings.findIndex((o) => o.message === w.message) === i);
  if (unique.length === 0) return null;
  return (
    <section className="panel space-y-1.5" aria-label="Things to check">
      {unique.map((warning) => (
        <Status key={warning.message} kind="warning">
          {warning.message}
        </Status>
      ))}
    </section>
  );
}

type Row = { label: string; value: (unit: UnitOut) => string; strong?: boolean };
const UNIT_ROWS: Row[] = [
  { label: "Selling price", value: (u) => usd(u.price) },
  { label: "Landed cost per unit", value: (u) => usd(u.landed_unit_cost) },
  { label: "Contribution before ads", value: (u) => usd(u.contribution_pre_ad) },
  { label: "Advertising per unit", value: (u) => usd(u.ad_per_unit) },
  { label: "Contribution after ads", value: (u) => usd(u.contribution_after_ad), strong: true },
  { label: "Margin after ads", value: (u) => percent(u.margin_after_ad) },
  {
    label: "Return on landed cost",
    value: (u) => (u.unit_roi === null ? MISSING : percent(u.unit_roi)),
  },
];
const MONTH_ROWS: Row[] = [
  { label: "Units a month", value: (u) => (u.period ? units(u.period.units) : MISSING) },
  { label: "Sales a month", value: (u) => (u.period ? usd(u.period.revenue, true) : MISSING) },
  {
    label: "Profit a month",
    value: (u) => (u.period ? usd(u.period.operating_profit, true) : MISSING),
    strong: true,
  },
];

function caseChanges(sensitivity: Sensitivity, side: "low_delta" | "high_delta"): string {
  return Object.keys(DRIVER_LABELS)
    .map((driver) => sensitivity.tornado.find((bar) => bar.driver === driver))
    .filter((bar) => bar !== undefined && Number(bar[side]) !== 0)
    .map((bar) => `${DRIVER_LABELS[bar!.driver].toLowerCase()} ${driverChange(bar!.driver, bar![side])}`)
    .join(", ");
}

function Scenarios({ cases, sensitivity }: Pick<Results, "cases" | "sensitivity">) {
  const rows = cases.base.period ? [...UNIT_ROWS, ...MONTH_ROWS] : UNIT_ROWS;
  return (
    <Panel title="Three cases side by side">
      <div className="relative overflow-x-auto">
        <table className="numbers w-full">
          <thead>
            <tr>
              <th>
                <span className="sr-only">Measure</span>
              </th>
              {CASES.map((c) => (
                <th key={c.key} scope="col" style={{ textAlign: "right" }}>
                  {c.label}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr
                key={row.label}
                className={row.strong ? "font-semibold" : ""}
                style={row === MONTH_ROWS[0] ? { borderTop: "1px solid var(--border)" } : undefined}
              >
                <th scope="row" className="font-[inherit]">
                  {row.label}
                </th>
                {CASES.map((c) => (
                  <td key={c.key}>{row.value(cases[c.key])}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="muted text-sm">
        Conservative changes every input against you at once: {caseChanges(sensitivity, "low_delta")}.
        Optimistic: {caseChanges(sensitivity, "high_delta")}.
      </p>
    </Panel>
  );
}

function Cash({ cashflow }: { cashflow: CashflowOut }) {
  const { base, conservative, budget_gate: gate } = cashflow;
  const months = base.rows.length;
  return (
    <Panel
      title="Cash timeline"
      note="Money out for stock, freight and duty, then money in as Amazon pays out."
    >
      <dl className="grid grid-cols-2 gap-3 2xl:grid-cols-4">
        <Tile
          label="Most cash tied up"
          value={usd(base.peak_capital, true)}
          note={`Conservative case ${usd(conservative.peak_capital, true)}`}
        />
        <Tile
          label="Cash is back by"
          value={base.recovery_period === null ? "Not yet" : `Month ${base.recovery_period + 1}`}
          note={
            base.recovery_period === null
              ? `Still negative after ${months} months`
              : conservative.recovery_period === null
                ? `Conservative case: not within ${months} months`
                : `Conservative case month ${conservative.recovery_period + 1}`
          }
        />
        <Tile
          label={`Cash after ${months} months`}
          value={usd(base.ending_cash, true)}
          note={`Conservative case ${usd(conservative.ending_cash, true)}`}
        />
        <Tile
          label="Return on cash tied up"
          value={base.cash_roi === null ? MISSING : percent(base.cash_roi, 0)}
          note="Ending cash over the most cash tied up"
        />
      </dl>
      {gate && (
        <Status kind={gate.passes ? "good" : "bad"}>
          <strong>{gate.passes ? "Within your budget." : "Over your budget."}</strong> The
          conservative case ties up {usd(gate.peak_conservative, true)}. Your limit is{" "}
          {usd(gate.limit, true)}: {usd(gate.available, true)} available, less the reserve you
          keep back.
        </Status>
      )}
      {Number(base.lost_sales) > 0 && (
        <Status kind="warning">
          Stock runs out in the base case: about {units(base.lost_sales)} units of demand go unserved.
          A larger first order or automatic reorders would cover it.
        </Status>
      )}
      <CashCurve flows={cashflow} limit={gate ? gate.limit : null} />
      <p className="muted text-sm">
        Lines show cash at the end of each month. The most cash tied up is measured inside the
        month, before that month&apos;s payout arrives, so it can sit below the line.
      </p>
    </Panel>
  );
}

const spreadText = (spread: Spread, show: (value: string) => string) =>
  `${show(spread.p5)} to ${show(spread.p95)}`;

function Risk({
  risk,
  busy,
  error,
  onRun,
}: {
  risk: RiskOut | null;
  busy: boolean;
  error: string;
  onRun: () => void;
}) {
  const dollars = (value: string) => usd(value);
  const whole = (value: string) => usd(value, true);
  return (
    <Panel
      title="Risk simulation"
      note="Runs the plan 2,000 times, drawing every input at random between its conservative and optimistic value, with the base case most likely."
    >
      <button type="button" className="btn" disabled={busy} onClick={onRun}>
        {busy ? "Running…" : risk ? "Run again" : "Run simulation"}
      </button>
      {error && (
        <p role="alert" className="text-sm" style={{ color: "var(--critical)" }}>
          {error}
        </p>
      )}
      {risk && (
        <>
          <dl className="grid grid-cols-2 gap-3 2xl:grid-cols-4">
            <Tile
              label="Chance a unit loses money"
              value={percent(risk.probability_of_loss)}
              note={`Across ${risk.iterations.toLocaleString("en-US")} runs`}
            />
            <Tile
              label="Typical contribution per unit"
              value={dollars(risk.cm2.p50)}
              note={`9 runs in 10: ${spreadText(risk.cm2, dollars)}`}
            />
            {risk.profit && (
              <Tile
                label="Typical profit a month"
                value={whole(risk.profit.p50)}
                note={`9 runs in 10: ${spreadText(risk.profit, whole)}`}
              />
            )}
            {risk.capital && (
              <Tile
                label="Cash tied up, bad case"
                value={whole(risk.capital.peak_capital.p95)}
                note={
                  risk.capital.probability_over_budget === null
                    ? `Only 1 run in 20 needs more. Typical ${whole(risk.capital.peak_capital.p50)}`
                    : `${percent(risk.capital.probability_over_budget)} of runs go over your budget`
                }
              />
            )}
          </dl>
          {risk.capital && Number(risk.capital.probability_not_recovered) > 0 && (
            <Status kind="warning">
              In {percent(risk.capital.probability_not_recovered)} of runs the cash is not back
              within the months planned.
            </Status>
          )}
          <div>
            <h3 className="text-sm font-medium">Contribution after ads per unit, share of runs</h3>
            <RiskHistogram histogram={risk.histogram} runs={risk.iterations} />
          </div>
        </>
      )}
    </Panel>
  );
}

type Props = {
  results: Results;
  extraWarnings: Warning[];
  risk: RiskOut | null;
  riskBusy: boolean;
  riskError: string;
  onRunRisk: () => void;
};

export function LabResults({ results, extraWarnings, risk, riskBusy, riskError, onRunRisk }: Props) {
  const { cases, sensitivity, cashflow } = results;
  const base = cases.base;
  const monthly = base.period !== null;
  const baseResult = monthly ? base.period!.operating_profit : base.precise.contribution_after_ad;

  return (
    <div className="space-y-4">
      <Warnings warnings={[...base.warnings, ...extraWarnings]} />
      <dl className="grid grid-cols-2 gap-3 2xl:grid-cols-4">
        <Tile
          label="Contribution after ads"
          value={usd(base.contribution_after_ad)}
          note={`Per unit · ${percent(base.margin_after_ad)} of the price`}
        />
        <Tile
          label="Landed cost"
          value={usd(base.landed_unit_cost)}
          note={`Per unit · first order ${usd(base.order_cost, true)}`}
        />
        <Tile
          label="Ads can rise to"
          value={percent(base.breakeven_tacos)}
          note={`Of sales before a unit loses money. Plan: ${percent(base.tacos)}`}
        />
        {monthly ? (
          <Tile
            label="Profit a month"
            value={usd(base.period!.operating_profit, true)}
            note={
              base.breakeven_units === null
                ? `On ${units(base.period!.units)} units`
                : `Launch costs repaid after ${units(base.breakeven_units)} units`
            }
          />
        ) : (
          <Tile
            label="Units to repay launch costs"
            value={base.breakeven_units === null ? MISSING : units(base.breakeven_units)}
            note={base.breakeven_units === null ? "No launch costs entered, or no profit per unit" : undefined}
          />
        )}
      </dl>

      <Scenarios cases={cases} sensitivity={sensitivity} />

      <Panel title="Where the price goes" note="Base case, per unit sold.">
        <Waterfall unit={base} />
      </Panel>

      <Panel
        title="What moves the result most"
        note={`One input changes at a time; the rest stay at the base case. Result: ${
          monthly ? "profit a month" : "contribution after ads per unit"
        }.`}
      >
        <Tornado bars={sensitivity.tornado} base={baseResult} monthly={monthly} />
        {sensitivity.crossings.length > 0 && (
          <div className="text-sm">
            <h3 className="font-medium">Where the profit runs out</h3>
            <p className="muted">
              With everything else at the base case, the result reaches zero at:
            </p>
            <ul className="mt-1 list-disc pl-5">
              {sensitivity.crossings.map((crossing) => (
                <li key={crossing.driver}>{crossingText(crossing)}</li>
              ))}
            </ul>
          </div>
        )}
      </Panel>

      {cashflow ? (
        <Cash cashflow={cashflow} />
      ) : (
        <Panel title="Cash timeline">
          <p className="muted">
            Enter the units you expect to sell a month to see when cash leaves, when it comes back
            and how much is tied up at the worst point.
          </p>
        </Panel>
      )}

      <Risk risk={risk} busy={riskBusy} error={riskError} onRun={onRunRisk} />
    </div>
  );
}
