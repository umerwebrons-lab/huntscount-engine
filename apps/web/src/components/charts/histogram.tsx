"use client";

import { useState } from "react";
import { usd } from "@/lib/decimal";
import type { Histogram } from "@/lib/profit-lab";
import { column, linear, niceAxis, useWidth } from "./chart";

const HEIGHT = 220;
const BOX = { left: 44, right: 12, top: 24, bottom: 30 };

/** How often each per-unit result came up across the simulation runs. */
export function RiskHistogram({ histogram, runs }: { histogram: Histogram; runs: number }) {
  const [ref, width] = useWidth<HTMLDivElement>();
  const [hover, setHover] = useState<number | null>(null);

  const { counts } = histogram;
  const start = Number(histogram.start);
  const step = Number(histogram.width);
  const end = start + step * counts.length;
  const plot = Math.max(40, width - BOX.left - BOX.right);
  const slot = plot / counts.length;
  const bar = Math.max(1, Math.min(24, slot - 2));
  const axis = niceAxis(0, Math.max(...counts, 1) / runs, 3);
  const y = linear(0, axis.max, HEIGHT - BOX.bottom, BOX.top);
  const x = linear(start, end, BOX.left, BOX.left + plot);
  const edges = [0, 0.25, 0.5, 0.75, 1].map((share) => start + (end - start) * share);
  const range = (i: number) => `${usd(start + step * i)} to ${usd(start + step * (i + 1))}`;

  return (
    <div ref={ref} className="relative">
      <svg
        width={width}
        height={HEIGHT}
        role="img"
        aria-label={`Histogram of contribution after ads per unit across ${runs} runs, from ${usd(start)} to ${usd(end)}`}
      >
        {axis.ticks.map((tick) => (
          <g key={tick}>
            <line
              x1={BOX.left}
              x2={BOX.left + plot}
              y1={y(tick)}
              y2={y(tick)}
              stroke={tick === 0 ? "var(--viz-axis)" : "var(--viz-grid)"}
            />
            <text
              x={BOX.left - 8}
              y={y(tick)}
              dy="0.32em"
              textAnchor="end"
              fontSize="12"
              fill="var(--muted)"
            >
              {`${Number((tick * 100).toPrecision(6))}%`}
            </text>
          </g>
        ))}
        {edges.map((edge, i) => (
          <text
            key={edge}
            x={x(edge)}
            y={HEIGHT - 10}
            textAnchor={i === 0 ? "start" : i === edges.length - 1 ? "end" : "middle"}
            fontSize="12"
            fill="var(--muted)"
          >
            {usd(edge)}
          </text>
        ))}
        {counts.map((count, i) => {
          const top = y(count / runs);
          return (
            count > 0 && (
              <path
                key={i}
                d={column(BOX.left + i * slot + (slot - bar) / 2, top, bar, y(0) - top)}
                fill="var(--viz-1)"
                opacity={hover === null || hover === i ? 1 : 0.55}
              />
            )
          );
        })}
        {start < 0 && end > 0 && (
          <g pointerEvents="none">
            <line
              x1={x(0)}
              x2={x(0)}
              y1={BOX.top - 6}
              y2={y(0)}
              stroke="var(--muted)"
              strokeWidth="1.5"
              strokeDasharray="5 4"
            />
            <text
              x={x(0)}
              y={BOX.top - 11}
              textAnchor={x(0) > BOX.left + plot / 2 ? "end" : "start"}
              fontSize="12"
              fill="var(--muted)"
            >
              Break-even $0.00
            </text>
          </g>
        )}
        {counts.map((_, i) => (
          <rect
            key={i}
            x={BOX.left + i * slot}
            y={BOX.top}
            width={slot}
            height={HEIGHT - BOX.top - BOX.bottom}
            fill="transparent"
            onPointerEnter={() => setHover(i)}
            onPointerLeave={() => setHover((current) => (current === i ? null : current))}
          />
        ))}
      </svg>
      {hover !== null && (
        <div
          role="status"
          className="panel pointer-events-none absolute top-0 z-10 text-sm whitespace-nowrap shadow-md"
          style={{
            padding: "0.5rem 0.75rem",
            ...(hover > counts.length / 2
              ? { right: width - (BOX.left + hover * slot) + 8 }
              : { left: BOX.left + (hover + 1) * slot + 8 }),
          }}
        >
          <p className="font-semibold">{range(hover)} a unit</p>
          <p className="muted">
            {counts[hover].toLocaleString("en-US")} of {runs.toLocaleString("en-US")} runs (
            {((counts[hover] / runs) * 100).toFixed(1)}%)
          </p>
        </div>
      )}
      <details className="mt-2 text-sm">
        <summary className="cursor-pointer">Show the numbers</summary>
        <table className="numbers mt-2">
          <caption className="sr-only">Runs in each range of contribution after ads per unit</caption>
          <thead>
            <tr>
              <th>Contribution after ads, per unit</th>
              <th style={{ textAlign: "right" }}>Runs</th>
            </tr>
          </thead>
          <tbody>
            {counts.map(
              (count, i) =>
                count > 0 && (
                  <tr key={i}>
                    <th scope="row">{range(i)}</th>
                    <td>{count.toLocaleString("en-US")}</td>
                  </tr>
                ),
            )}
          </tbody>
        </table>
      </details>
    </div>
  );
}
