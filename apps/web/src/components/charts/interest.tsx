"use client";

import { useState, type KeyboardEvent, type PointerEvent } from "react";
import { units } from "@/lib/decimal";
import { MONTH_NAMES, monthLabel, type Month, type Season } from "@/lib/sources";
import { column, linear, niceAxis, useWidth } from "./chart";

const HEIGHT = 240;
const compact = new Intl.NumberFormat("en-US", { notation: "compact", maximumFractionDigits: 1 });

/** Monthly page views over three years: one series, so its title names it and no legend is drawn. */
export function InterestChart({ months }: { months: Month[] }) {
  const [ref, width] = useWidth<HTMLDivElement>();
  const [hover, setHover] = useState<number | null>(null);
  const [table, setTable] = useState(false);

  const count = months.length;
  const values = months.map((m) => m.views);
  const axis = niceAxis(0, Math.max(1, ...values), 4);
  const short = axis.max >= 10000;
  const box = { left: 52, right: 14, top: 12, bottom: 30 };
  const plot = Math.max(40, width - box.left - box.right);
  const x = (i: number) => box.left + (count > 1 ? (i * plot) / (count - 1) : plot / 2);
  const y = linear(axis.min, axis.max, HEIGHT - box.bottom, box.top);
  // A year label under each January; with few of those, under the first month too.
  const years = months.map((m, i) => ({ i, year: m.month.slice(0, 4), january: m.month.endsWith("-01") }));
  const ticks = years.filter((t) => t.january);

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
      <div
        ref={ref}
        className="relative"
        tabIndex={0}
        role="group"
        aria-label="Page views by month. Use the left and right arrow keys to read each month."
        onKeyDown={keys}
        onBlur={() => setHover(null)}
      >
        <svg width={width} height={HEIGHT} role="img" aria-label="Line chart of monthly page views">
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
                {short ? compact.format(tick) : units(tick)}
              </text>
            </g>
          ))}
          {ticks.map((tick) => (
            <g key={tick.i}>
              <line
                x1={x(tick.i)}
                x2={x(tick.i)}
                y1={HEIGHT - box.bottom}
                y2={HEIGHT - box.bottom + 4}
                stroke="var(--viz-axis)"
              />
              <text
                x={x(tick.i)}
                y={HEIGHT - 10}
                textAnchor={tick.i > count - 3 ? "end" : "middle"}
                fontSize="12"
                fill="var(--muted)"
              >
                {tick.year}
              </text>
            </g>
          ))}
          <path
            d={values.map((v, i) => `${i ? "L" : "M"}${x(i)},${y(v)}`).join("")}
            fill="none"
            stroke="var(--viz-1)"
            strokeWidth="2"
            strokeLinejoin="round"
            strokeLinecap="round"
          />
          {hover !== null && (
            <g pointerEvents="none">
              <line
                x1={x(hover)}
                x2={x(hover)}
                y1={box.top}
                y2={HEIGHT - box.bottom}
                stroke="var(--viz-axis)"
              />
              <circle
                cx={x(hover)}
                cy={y(values[hover])}
                r="4.5"
                fill="var(--viz-1)"
                stroke="var(--panel)"
                strokeWidth="2"
              />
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
            className="panel pointer-events-none absolute top-2 z-10 text-sm whitespace-nowrap shadow-md"
            style={{
              padding: "0.5rem 0.75rem",
              ...(x(hover) > width / 2 ? { right: width - x(hover) + 12 } : { left: x(hover) + 12 }),
            }}
          >
            <p className="muted">{monthLabel(months[hover].month)}</p>
            <p className="font-semibold">{units(values[hover])} views</p>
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
        <div className="relative mt-2 max-h-72 overflow-auto">
          <table className="numbers w-full text-sm">
            <caption className="sr-only">Page views in each month</caption>
            <thead>
              <tr>
                <th>Month</th>
                <th style={{ textAlign: "right" }}>Views</th>
              </tr>
            </thead>
            <tbody>
              {months.map((m) => (
                <tr key={m.month}>
                  <th scope="row">{monthLabel(m.month)}</th>
                  <td>{units(m.views)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

const SEASON_HEIGHT = 180;
const SEASON_BOX = { left: 40, right: 12, top: 20, bottom: 26 };

/** Each calendar month against a typical month (1.00), averaged over the same three years. */
export function SeasonChart({ seasons }: { seasons: Season[] }) {
  const [ref, width] = useWidth<HTMLDivElement>();
  const [hover, setHover] = useState<number | null>(null);

  const values = seasons.map((s) => Number(s.index));
  const axis = niceAxis(0, Math.max(1.2, ...values), 3);
  const plot = Math.max(40, width - SEASON_BOX.left - SEASON_BOX.right);
  const slot = plot / seasons.length;
  const bar = Math.max(2, Math.min(24, slot - 2));
  const y = linear(0, axis.max, SEASON_HEIGHT - SEASON_BOX.bottom, SEASON_BOX.top);
  const letters = width < 420;

  return (
    <div ref={ref} className="relative">
      <svg
        width={width}
        height={SEASON_HEIGHT}
        role="img"
        aria-label="Bar chart of each calendar month compared with a typical month"
      >
        {axis.ticks.map((tick) => (
          <g key={tick}>
            <line
              x1={SEASON_BOX.left}
              x2={SEASON_BOX.left + plot}
              y1={y(tick)}
              y2={y(tick)}
              stroke={tick === 0 ? "var(--viz-axis)" : "var(--viz-grid)"}
            />
            <text
              x={SEASON_BOX.left - 8}
              y={y(tick)}
              dy="0.32em"
              textAnchor="end"
              fontSize="12"
              fill="var(--muted)"
            >
              {tick.toFixed(1)}
            </text>
          </g>
        ))}
        {seasons.map((season, i) => {
          const top = y(values[i]);
          const left = SEASON_BOX.left + i * slot;
          return (
            <g key={season.month}>
              {values[i] > 0 && (
                <path
                  d={column(left + (slot - bar) / 2, top, bar, y(0) - top)}
                  fill="var(--viz-1)"
                  opacity={hover === null || hover === i ? 1 : 0.55}
                />
              )}
              <text
                x={left + slot / 2}
                y={SEASON_HEIGHT - 8}
                textAnchor="middle"
                fontSize="12"
                fill="var(--muted)"
              >
                {MONTH_NAMES[season.month - 1].slice(0, letters ? 1 : 3)}
              </text>
              <rect
                x={left}
                y={SEASON_BOX.top}
                width={slot}
                height={SEASON_HEIGHT - SEASON_BOX.top - SEASON_BOX.bottom}
                fill="transparent"
                onPointerEnter={() => setHover(i)}
                onPointerLeave={() => setHover(null)}
              />
            </g>
          );
        })}
        <line
          x1={SEASON_BOX.left}
          x2={SEASON_BOX.left + plot}
          y1={y(1)}
          y2={y(1)}
          stroke="var(--muted)"
          strokeWidth="1.5"
          strokeDasharray="5 4"
          pointerEvents="none"
        />
      </svg>
      {/* The reference line is named under the chart, where no bar can run into the words. */}
      <p className="muted flex items-center gap-2 text-sm">
        <svg width="28" height="4" aria-hidden="true">
          <line x1="0" x2="28" y1="2" y2="2" stroke="var(--muted)" strokeWidth="1.5" strokeDasharray="5 4" />
        </svg>
        Typical month (1.0)
      </p>
      {hover !== null && (
        <div
          role="status"
          className="panel pointer-events-none absolute top-0 z-10 text-sm whitespace-nowrap shadow-md"
          style={{
            padding: "0.5rem 0.75rem",
            ...(hover >= seasons.length / 2
              ? { right: width - (SEASON_BOX.left + hover * slot) + 6 }
              : { left: SEASON_BOX.left + (hover + 1) * slot + 6 }),
          }}
        >
          <p className="muted">{MONTH_NAMES[seasons[hover].month - 1]}</p>
          <p className="font-semibold">{seasons[hover].index} × a typical month</p>
        </div>
      )}
      {/* A table ignores a fixed width, so the clipping goes on a block around it. */}
      <div className="sr-only">
        <table>
          <caption>Each calendar month compared with a typical month</caption>
          <thead>
            <tr>
              <th>Month</th>
              <th>Index</th>
            </tr>
          </thead>
          <tbody>
            {seasons.map((season) => (
              <tr key={season.month}>
                <th scope="row">{MONTH_NAMES[season.month - 1]}</th>
                <td>{season.index}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
