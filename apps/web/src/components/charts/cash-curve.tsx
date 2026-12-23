"use client";

import { useState, type KeyboardEvent, type PointerEvent } from "react";
import { usd, usdAxis } from "@/lib/decimal";
import type { CaseName, Cases, Flow } from "@/lib/profit-lab";
import { linear, niceAxis, spread, useWidth } from "./chart";

// Colour follows the case, in a fixed order, whichever cases are drawn.
const SERIES: { key: CaseName; label: string; color: string }[] = [
  { key: "base", label: "Base", color: "var(--viz-1)" },
  { key: "conservative", label: "Conservative", color: "var(--viz-2)" },
  { key: "optimistic", label: "Optimistic", color: "var(--viz-3)" },
];
const HEIGHT = 280;

type Props = {
  flows: Cases<Flow>;
  /** Spending limit after the contingency reserve, when available capital is entered. */
  limit: string | null;
};

/** Cumulative cash at the end of each month, for the three cases. */
export function CashCurve({ flows, limit }: Props) {
  const [ref, width] = useWidth<HTMLDivElement>();
  const [hover, setHover] = useState<number | null>(null);
  const [table, setTable] = useState(false);

  const count = flows.base.rows.length;
  const series = SERIES.map((s) => ({
    ...s,
    values: flows[s.key].rows.map((row) => Number(row.cumulative)),
  }));
  const floor = limit === null ? 0 : -Number(limit);
  const all = series.flatMap((s) => s.values);
  const axis = niceAxis(Math.min(0, floor, ...all), Math.max(0, ...all));

  // One format for the whole axis, so labels never mix $5,000 with $10K.
  const short = Math.max(-axis.min, axis.max) >= 10000;

  const labelled = width >= 520;
  const box = { left: 60, right: labelled ? 96 : 14, top: 14, bottom: 30 };
  const plot = Math.max(40, width - box.left - box.right);
  const x = (i: number) => box.left + (count > 1 ? (i * plot) / (count - 1) : plot / 2);
  const y = linear(axis.min, axis.max, HEIGHT - box.bottom, box.top);
  const every = Math.ceil(count / (plot < 360 ? 6 : 12));
  const ends = spread(
    series.map((s) => y(s.values[count - 1])),
    15,
    box.top + 5,
    HEIGHT - box.bottom,
  );

  // The limit's label goes at whichever end the lines stay further away from it.
  const clearance = (from: number, to: number) =>
    Math.min(...series.flatMap((s) => s.values.slice(from, to).map((v) => Math.abs(v - floor))));
  const third = Math.max(1, Math.ceil(count / 3));
  const limitAtEnd = clearance(count - third, count) > clearance(0, third);

  function move(event: PointerEvent<SVGRectElement>) {
    const left = event.currentTarget.ownerSVGElement?.getBoundingClientRect().left ?? 0;
    const position = ((event.clientX - left - box.left) / plot) * (count - 1);
    setHover(Math.max(0, Math.min(count - 1, Math.round(position))));
  }

  function keys(event: KeyboardEvent<HTMLDivElement>) {
    const step = event.key === "ArrowRight" ? 1 : event.key === "ArrowLeft" ? -1 : 0;
    if (event.key === "Escape") setHover(null);
    if (!step) return;
    event.preventDefault();
    setHover((current) => Math.max(0, Math.min(count - 1, (current ?? -1) + step)));
  }

  return (
    <div>
      <ul className="muted mb-2 flex flex-wrap gap-x-4 gap-y-1 text-sm">
        {series.map((s) => (
          <li key={s.key} className="flex items-center gap-1.5">
            <span className="swatch" style={{ background: s.color }} />
            {s.label}
          </li>
        ))}
      </ul>
      <div
        ref={ref}
        className="relative"
        tabIndex={0}
        role="group"
        aria-label="Cash position by month for the three cases. Use the left and right arrow keys to read each month."
        onKeyDown={keys}
        onBlur={() => setHover(null)}
      >
        <svg width={width} height={HEIGHT} role="img" aria-label="Line chart of cumulative cash">
          {axis.ticks.map((tick) => (
            <g key={tick}>
              <line
                x1={box.left}
                x2={box.left + plot}
                y1={y(tick)}
                y2={y(tick)}
                stroke={tick === 0 ? "var(--viz-axis)" : "var(--viz-grid)"}
              />
              <text
                x={box.left - 8}
                y={y(tick)}
                dy="0.32em"
                textAnchor="end"
                fontSize="12"
                fill="var(--muted)"
              >
                {usdAxis(tick, short)}
              </text>
            </g>
          ))}
          <text x={box.left - 8} y={HEIGHT - 10} textAnchor="end" fontSize="12" fill="var(--muted)">
            Month
          </text>
          {flows.base.rows.map(
            (row, i) =>
              i % every === 0 && (
                <text
                  key={row.index}
                  x={x(i)}
                  y={HEIGHT - 10}
                  textAnchor="middle"
                  fontSize="12"
                  fill="var(--muted)"
                >
                  {row.index + 1}
                </text>
              ),
          )}
          {limit !== null && (
            <g>
              <line
                x1={box.left}
                x2={box.left + plot}
                y1={y(floor)}
                y2={y(floor)}
                stroke="var(--muted)"
                strokeWidth="1.5"
                strokeDasharray="5 4"
              />
              <text
                x={limitAtEnd ? box.left + plot - 6 : box.left + 6}
                y={y(floor) - 6}
                textAnchor={limitAtEnd ? "end" : "start"}
                fontSize="12"
                fill="var(--muted)"
              >
                Budget limit {usd(floor, true)}
              </text>
            </g>
          )}
          {series.map((s) => (
            <path
              key={s.key}
              d={s.values.map((v, i) => `${i ? "L" : "M"}${x(i)},${y(v)}`).join("")}
              fill="none"
              stroke={s.color}
              strokeWidth="2"
              strokeLinejoin="round"
              strokeLinecap="round"
            />
          ))}
          {series.map((s, i) => (
            <g key={s.key}>
              <circle
                cx={x(count - 1)}
                cy={y(s.values[count - 1])}
                r="4"
                fill={s.color}
                stroke="var(--panel)"
                strokeWidth="2"
              />
              {labelled && (
                <text x={x(count - 1) + 10} y={ends[i]} dy="0.32em" fontSize="12" fill="var(--text)">
                  {s.label}
                </text>
              )}
            </g>
          ))}
          {hover !== null && (
            <g pointerEvents="none">
              <line
                x1={x(hover)}
                x2={x(hover)}
                y1={box.top}
                y2={HEIGHT - box.bottom}
                stroke="var(--viz-axis)"
              />
              {series.map((s) => (
                <circle
                  key={s.key}
                  cx={x(hover)}
                  cy={y(s.values[hover])}
                  r="4.5"
                  fill={s.color}
                  stroke="var(--panel)"
                  strokeWidth="2"
                />
              ))}
            </g>
          )}
          <rect
            x={box.left}
            y={box.top}
            width={plot}
            height={HEIGHT - box.top - box.bottom}
            fill="transparent"
            onPointerMove={move}
            onPointerLeave={() => setHover(null)}
          />
        </svg>
        {hover !== null && (
          <div
            role="status"
            className="panel pointer-events-none absolute top-2 z-10 space-y-0.5 text-sm shadow-md"
            style={{
              padding: "0.5rem 0.75rem",
              ...(x(hover) > width / 2
                ? { right: width - x(hover) + 12 }
                : { left: x(hover) + 12 }),
            }}
          >
            <p className="muted">Month {flows.base.rows[hover].index + 1}</p>
            {series.map((s) => (
              <p key={s.key} className="flex items-center gap-2 whitespace-nowrap">
                <span className="swatch" style={{ background: s.color }} />
                <span className="muted">{s.label}</span>
                <span className="ml-auto pl-3 font-semibold">
                  {usd(flows[s.key].rows[hover].cumulative, true)}
                </span>
              </p>
            ))}
          </div>
        )}
      </div>
      <button
        type="button"
        className="btn btn-small mt-2"
        aria-expanded={table}
        onClick={() => setTable((open) => !open)}
      >
        {table ? "Hide the numbers" : "Show the numbers"}
      </button>
      {table && (
        <div className="relative mt-2 overflow-x-auto">
          <table className="numbers w-full text-sm">
            <caption className="sr-only">Cumulative cash at the end of each month</caption>
            <thead>
              <tr>
                <th>Month</th>
                {series.map((s) => (
                  <th key={s.key} style={{ textAlign: "right" }}>
                    {s.label}
                  </th>
                ))}
                <th style={{ textAlign: "right" }}>Units sold (base)</th>
              </tr>
            </thead>
            <tbody>
              {flows.base.rows.map((row, i) => (
                <tr key={row.index}>
                  <th scope="row">{row.index + 1}</th>
                  {series.map((s) => (
                    <td key={s.key}>{usd(flows[s.key].rows[i].cumulative, true)}</td>
                  ))}
                  <td>{Math.round(Number(row.units_sold)).toLocaleString("en-US")}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
