"use client";

import { useState, type KeyboardEvent, type PointerEvent } from "react";
import { day, type Point } from "@/lib/catalog";
import { linear, niceAxis, useWidth } from "./chart";

const HEIGHT = 190;
const BOX = { left: 56, right: 16, top: 12, bottom: 28 };
const MARKERS_UP_TO = 40;
const shortDay = new Intl.DateTimeFormat("en-US", { month: "short", day: "numeric", timeZone: "UTC" });
const time = (date: string) => Date.parse(`${date}T00:00:00Z`);

/**
 * One figure of one product over time, placed by its real dates. One series, so the heading
 * above the chart names it and no legend is drawn. The history table on the page is its table view.
 */
export function HistoryChart({
  name,
  points,
  format,
  tick,
}: {
  name: string;
  points: Point[];
  /** The full value, for the tooltip. */
  format: (value: number) => string;
  /** A short value, for the axis. */
  tick: (value: number) => string;
}) {
  const [ref, width] = useWidth<HTMLDivElement>(420);
  const [hover, setHover] = useState<number | null>(null);

  const values = points.map((p) => p.value);
  const low = Math.min(...values);
  const high = Math.max(...values);
  // A flat or single-reading line still needs a band to sit in.
  const pad = high === low ? Math.max(1, Math.abs(high) * 0.1) : 0;
  const axis = niceAxis(Math.max(0, low - pad), high + pad, 3);
  const plot = Math.max(40, width - BOX.left - BOX.right);
  const start = time(points[0].date);
  const end = time(points[points.length - 1].date);
  const x = (i: number) =>
    BOX.left + (end > start ? ((time(points[i].date) - start) / (end - start)) * plot : plot / 2);
  const y = linear(axis.min, axis.max, HEIGHT - BOX.bottom, BOX.top);
  const last = points.length - 1;

  function move(event: PointerEvent<SVGRectElement>) {
    const left = event.currentTarget.ownerSVGElement?.getBoundingClientRect().left ?? 0;
    const at = event.clientX - left;
    let nearest = 0;
    for (let i = 1; i < points.length; i++) {
      if (Math.abs(x(i) - at) < Math.abs(x(nearest) - at)) nearest = i;
    }
    setHover(nearest);
  }

  function keys(event: KeyboardEvent<HTMLDivElement>) {
    const step = event.key === "ArrowRight" ? 1 : event.key === "ArrowLeft" ? -1 : 0;
    if (event.key === "Escape") setHover(null);
    if (!step) return;
    event.preventDefault();
    setHover((current) => Math.max(0, Math.min(last, (current ?? -1) + step)));
  }

  return (
    <div
      ref={ref}
      className="relative"
      tabIndex={0}
      role="group"
      aria-label={`${name} over time. Use the left and right arrow keys to read each date.`}
      onKeyDown={keys}
      onBlur={() => setHover(null)}
    >
      <svg width={width} height={HEIGHT} role="img" aria-label={`Line chart of ${name} over time`}>
        {axis.ticks.map((value) => (
          <g key={value}>
            <line x1={BOX.left} x2={BOX.left + plot} y1={y(value)} y2={y(value)} stroke="var(--viz-grid)" />
            <text x={BOX.left - 8} y={y(value)} dy="0.32em" textAnchor="end" fontSize="12" fill="var(--muted)">
              {tick(value)}
            </text>
          </g>
        ))}
        <line
          x1={BOX.left}
          x2={BOX.left + plot}
          y1={HEIGHT - BOX.bottom}
          y2={HEIGHT - BOX.bottom}
          stroke="var(--viz-axis)"
        />
        {last === 0 ? (
          <text x={x(0)} y={HEIGHT - 9} textAnchor="middle" fontSize="12" fill="var(--muted)">
            {shortDay.format(start)}
          </text>
        ) : (
          <>
            <text x={BOX.left} y={HEIGHT - 9} textAnchor="start" fontSize="12" fill="var(--muted)">
              {shortDay.format(start)}
            </text>
            <text x={BOX.left + plot} y={HEIGHT - 9} textAnchor="end" fontSize="12" fill="var(--muted)">
              {shortDay.format(end)}
            </text>
          </>
        )}
        <path
          d={points.map((p, i) => `${i ? "L" : "M"}${x(i)},${y(p.value)}`).join("")}
          fill="none"
          stroke="var(--viz-1)"
          strokeWidth="2"
          strokeLinejoin="round"
          strokeLinecap="round"
        />
        {points.length <= MARKERS_UP_TO &&
          points.map((p, i) => (
            <circle
              key={p.date}
              cx={x(i)}
              cy={y(p.value)}
              r="4"
              fill="var(--viz-1)"
              stroke="var(--panel)"
              strokeWidth="2"
            />
          ))}
        {hover !== null && (
          <g pointerEvents="none">
            <line x1={x(hover)} x2={x(hover)} y1={BOX.top} y2={HEIGHT - BOX.bottom} stroke="var(--viz-axis)" />
            <circle
              cx={x(hover)}
              cy={y(points[hover].value)}
              r="5.5"
              fill="var(--viz-1)"
              stroke="var(--panel)"
              strokeWidth="2"
            />
          </g>
        )}
        <rect
          x={BOX.left - 8}
          y={BOX.top}
          width={plot + 16}
          height={HEIGHT - BOX.top - BOX.bottom}
          fill="transparent"
          onPointerMove={move}
          onPointerLeave={() => setHover(null)}
        />
      </svg>
      {hover !== null && (
        <div
          role="status"
          className="panel pointer-events-none absolute top-1 z-10 max-w-56 text-sm shadow-md"
          style={{
            padding: "0.5rem 0.75rem",
            ...(x(hover) > width / 2 ? { right: width - x(hover) + 12 } : { left: x(hover) + 12 }),
          }}
        >
          <p className="muted">{day(points[hover].date)}</p>
          <p className="font-semibold">{format(points[hover].value)}</p>
          <p className="muted break-words">{points[hover].label}</p>
        </div>
      )}
    </div>
  );
}
