import { TONES, type Meter } from "@/lib/research";

type Shown = { label: string; mark: string; tone: keyof typeof TONES };

/** A status as a mark and words together. The colour only repeats what the words say. */
export function StatusBadge({ shown, live = false }: { shown: Shown; live?: boolean }) {
  return (
    <span
      className="inline-flex items-center gap-1.5 rounded border px-2 py-0.5 text-sm font-medium whitespace-nowrap"
      style={{ borderColor: TONES[shown.tone] }}
    >
      <span aria-hidden="true" className={live ? "motion-safe:animate-pulse" : undefined}>
        {shown.mark}
      </span>
      <span>{shown.label}</span>
    </span>
  );
}

/** How much of one limit a run has used: the words carry the figure, the bar the proportion. */
export function LimitMeter({ meter }: { meter: Meter }) {
  const share = meter.limit > 0 ? Math.min(1, meter.used / meter.limit) : 0;
  const reached = meter.limit > 0 && meter.used >= meter.limit;
  return (
    <div>
      <div className="flex flex-wrap justify-between gap-x-3 text-sm">
        <span>{meter.name}</span>
        <span className="muted">
          {meter.label}
          {reached && <span> · limit reached</span>}
        </span>
      </div>
      <div
        role="meter"
        aria-label={meter.name}
        aria-valuemin={0}
        aria-valuemax={Math.max(meter.limit, 1)}
        aria-valuenow={Math.min(meter.used, Math.max(meter.limit, 1))}
        aria-valuetext={meter.label}
        className="mt-1 h-1.5 overflow-hidden rounded-full"
        style={{ background: "var(--viz-grid)" }}
      >
        <div
          className="h-full rounded-full"
          style={{ width: `${share * 100}%`, background: "var(--viz-1)" }}
        />
      </div>
    </div>
  );
}
