"use client";

import { useEffect, useRef, useState, type RefObject } from "react";

/** The rendered width of a container, so a chart draws at real pixels and text never scales. */
export function useWidth<T extends HTMLElement>(fallback = 640): [RefObject<T | null>, number] {
  const ref = useRef<T>(null);
  const [width, setWidth] = useState(fallback);
  useEffect(() => {
    const node = ref.current;
    if (!node || typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(([entry]) => {
      const next = Math.round(entry.contentRect.width);
      if (next > 0) setWidth(next);
    });
    observer.observe(node);
    return () => observer.disconnect();
  }, []);
  return [ref, width];
}

export type Axis = { min: number; max: number; ticks: number[] };

/** Round tick values covering min to max, with the range widened to the outer ticks. */
export function niceAxis(min: number, max: number, count = 5): Axis {
  if (!(max > min)) max = min + 1;
  const rough = (max - min) / count;
  const magnitude = 10 ** Math.floor(Math.log10(rough));
  const ratio = rough / magnitude;
  const step = magnitude * (ratio >= 7.5 ? 10 : ratio >= 3.5 ? 5 : ratio >= 1.5 ? 2 : 1);
  const first = Math.floor(min / step);
  const last = Math.ceil(max / step);
  const ticks = [];
  // Counting in whole steps avoids drift such as 0.30000000000000004.
  for (let i = first; i <= last; i++) ticks.push(Number((i * step).toPrecision(12)));
  return { min: first * step, max: last * step, ticks };
}

/** Maps a value in [d0, d1] to a position in [r0, r1]. */
export function linear(d0: number, d1: number, r0: number, r1: number): (value: number) => number {
  const span = d1 - d0 || 1;
  return (value) => r0 + ((value - d0) / span) * (r1 - r0);
}

/** A bar standing on its baseline with only the far end rounded. */
export function column(x: number, top: number, width: number, height: number, radius = 4): string {
  const r = Math.max(0, Math.min(radius, width / 2, height));
  return `M${x},${top + height}V${top + r}Q${x},${top} ${x + r},${top}H${x + width - r}Q${x + width},${top} ${x + width},${top + r}V${top + height}Z`;
}

/** Moves label positions apart so none sit closer than `gap`, keeping their order. */
export function spread(positions: number[], gap: number, min: number, max: number): number[] {
  const order = positions.map((y, i) => ({ y, i })).sort((a, b) => a.y - b.y);
  for (let k = 1; k < order.length; k++) {
    order[k].y = Math.max(order[k].y, order[k - 1].y + gap);
  }
  const overflow = order.length ? order[order.length - 1].y - max : 0;
  if (overflow > 0) {
    for (let k = order.length - 1; k >= 0; k--) {
      const ceiling = k === order.length - 1 ? max : order[k + 1].y - gap;
      order[k].y = Math.max(min, Math.min(order[k].y, ceiling));
    }
  }
  const out = new Array<number>(positions.length);
  for (const { y, i } of order) out[i] = y;
  return out;
}
