const CLASS_LABELS = {
  observed: "Observed",
  provider_estimate: "Provider estimate",
  platform_estimate: "Our estimate",
  user_supplied: "Your data",
  assumption: "Assumption",
  ai_inference: "AI inference",
  mock: "DEMO",
} as const;

export type MetricValue = {
  value: string | null;
  low?: string;
  high?: string;
  unit?: string;
  data_class: keyof typeof CLASS_LABELS;
  confidence?: number;
  unavailable_reason?: string;
  source?: { provider: string; retrieved_at: string };
};

export function confidenceBand(confidence: number): "High" | "Medium" | "Low" {
  return confidence >= 0.7 ? "High" : confidence >= 0.45 ? "Medium" : "Low";
}

/** A number is never shown without its class; a missing one is never shown as zero. */
export function Metric({ label, metric }: { label: string; metric: MetricValue }) {
  return (
    <dl className="panel">
      <dt className="muted text-sm">{label}</dt>
      {metric.value === null ? (
        <dd>
          — <span className="muted text-sm">{metric.unavailable_reason ?? "Not available"}</span>
        </dd>
      ) : (
        <>
          <dd className="text-2xl font-semibold">
            {metric.value} {metric.unit && <span className="muted text-sm">{metric.unit}</span>}
          </dd>
          {metric.low && metric.high && (
            <dd className="muted text-sm">
              Range {metric.low} to {metric.high}
            </dd>
          )}
          <dd className="muted text-sm">
            {CLASS_LABELS[metric.data_class]}
            {metric.confidence !== undefined &&
              ` · ${confidenceBand(metric.confidence)} confidence`}
          </dd>
          {metric.source && (
            <dd className="muted text-sm">
              {metric.source.provider}, retrieved {metric.source.retrieved_at}
            </dd>
          )}
        </>
      )}
    </dl>
  );
}
