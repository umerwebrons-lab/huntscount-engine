/** What a run found, as the API returns it, and the words each state is shown with. */

import type { InterestSeen } from "@/lib/interest";
import type { Recalls } from "@/lib/recalls";
import type { Checked } from "@/lib/rules";

type Tone = "good" | "warning" | "critical" | "neutral";
type Shown = { label: string; mark: string; tone: Tone };

export type OpportunityStatus = "ranked" | "insufficient_evidence" | "excluded" | "blocked";

/** A state is always a mark and words together; colour is never the only signal. */
export const OPPORTUNITY_STATUS: Record<OpportunityStatus, Shown> = {
  ranked: { label: "Ranked", mark: "✓", tone: "good" },
  insufficient_evidence: { label: "Needs more evidence", mark: "…", tone: "neutral" },
  excluded: { label: "Left out", mark: "–", tone: "neutral" },
  blocked: { label: "Blocked", mark: "✕", tone: "critical" },
};

/** How a ranked result stood up to the case made against it. */
export const VERDICT: Record<string, Shown> = {
  holds: { label: "Holds up", mark: "✓", tone: "good" },
  weak: { label: "Thin evidence", mark: "!", tone: "warning" },
};

export const SEVERITY: Record<string, Shown> = {
  serious: { label: "Serious", mark: "✕", tone: "critical" },
  caution: { label: "Caution", mark: "!", tone: "warning" },
  note: { label: "Note", mark: "·", tone: "neutral" },
};

const BAND: Record<string, string> = { high: "High", medium: "Medium", low: "Low" };

/** What kind of figure a piece of evidence is. */
export const DATA_CLASS: Record<string, string> = {
  observed: "Observed",
  user_supplied: "Your figure",
  provider_estimate: "A tool's estimate",
  platform_estimate: "Our estimate",
  assumption: "Assumption",
  ai_inference: "A model's inference",
  derived: "Calculated",
  plan: "Your plan",
};

export type Profile = { version: string; calibrated: boolean };

export type OpportunityRow = {
  id: string;
  run_id: string;
  asin: string;
  title: string;
  brand: string;
  category: string;
  status: OpportunityStatus;
  rank: number | null;
  score: string;
  score_low: string;
  score_high: string;
  known_weight: string;
  confidence: string | null;
  band: string | null;
  verdict: string | null;
  /** The most one unit may cost to land, where it could be worked out. */
  ceiling: string | null;
  price: string | null;
  monthly_units: string | null;
  review_count: number | null;
  /** For a result that is not ranked: why. */
  reason: string | null;
  doubts: number | null;
  /** The same doubts by how much each one matters. Null until the result has been challenged. */
  doubts_by: { serious: number; caution: number; note: number } | null;
};

export type OpportunityList = {
  profile: Profile | null;
  counts: Record<OpportunityStatus, number>;
  items: OpportunityRow[];
};

export type Evidence = {
  key: string;
  label: string;
  value: string;
  kind: string;
  data_class: string;
  source: string;
  observed_on: string | null;
  method: string;
  inputs: string[];
};

export type MetricScore = {
  key: string;
  label: string;
  value: string;
  shown: string;
  points: string;
  share: string;
  confidence: string;
  data_class: string;
  age_days: number | null;
  sources: number;
  evidence: string[];
};

export type Dimension = {
  key: string;
  label: string;
  weight: string;
  /** Null when nothing is known about the dimension. */
  points: string | null;
  confidence: string | null;
  contribution: string;
  completeness: string;
  missing: string[];
  missing_labels?: string[];
  metrics: MetricScore[];
};

export type Line = { key: string; label: string; amount: string };

export type Economics = {
  price: string;
  feasible: boolean;
  margin_ceiling: string;
  capital_ceiling: string;
  ceiling: string;
  binding: "margin" | "capital";
  headroom: string;
  unit_profit: string;
  margin_at_ceiling: string;
  first_order_units: number;
  first_order_cost: string;
  first_order_share: string;
  lines: Line[];
  assumed: {
    landed: string;
    unit_profit: string;
    margin_after_ads: string;
    unit_roi: string | null;
    meets_target: boolean;
    first_order_cost: string;
    within_capital: boolean;
  } | null;
  fee_category: { key: string; label: string; how: "label" | "alias" | "fallback"; matched: string } | null;
  size_tier: string | null;
  oversize?: boolean;
  storage_included: boolean;
  draft_fees?: string[];
};

export type Finding = { key: string; dimension: string; text: string; evidence: string[] };
export type Doubt = { key: string; severity: string; text: string; evidence: string[] };
export type Lever = { dimension: string; text: string };

export type Plan = {
  capital: string;
  target_margin: string;
  ads_share: string;
  return_rate: string;
  first_order_units: number;
  landed_cost_share: string | null;
  defaults: string[];
};

export type Detail = {
  figures: Record<string, unknown>;
  dimensions: Dimension[];
  gates: { key: string; outcome: string; reason: string }[];
  economics: Economics | null;
  economics_unavailable: string | null;
  market: {
    category: string;
    products: number;
    with_revenue: number;
    top_brand: string | null;
    top_brand_share: string | null;
    median_reviews: number | null;
    median_price: string | null;
  } | null;
  findings: Finding[];
  levers: Lever[];
  plan: Plan;
  risk_tolerance: string;
  unknown_points: string;
  /** The rule check. Absent on results from before rules were checked. */
  compliance?: Checked | null;
  /** A search of the published recalls. Absent when the run made none for this product. */
  recalls?: Recalls | null;
  /** Public interest in this kind of product. Absent when the run did not read it. */
  interest?: InterestSeen | null;
  critique: {
    verdict: string | null;
    doubts: Doubt[];
    citations_checked: number;
    findings_dropped: number;
  } | null;
};

export type Opportunity = OpportunityRow & {
  mission_id: string;
  mission_name: string;
  run_attempt: number;
  profile: Profile;
  detail: Detail;
  evidence: Evidence[];
  created_at: string;
};

export type ReportItem = {
  id: string;
  rank: number | null;
  asin: string;
  title: string;
  brand: string;
  category: string;
  status: OpportunityStatus;
  score: string;
  score_low: string;
  score_high: string;
  confidence: string | null;
  band: string | null;
  verdict: string | null;
  price: string | null;
  monthly_units: string | null;
  ceiling: string | null;
  binding: string | null;
  headroom: string | null;
  unit_profit: string | null;
  first_order_cost: string | null;
  findings: string[];
  doubts: { severity: string; text: string }[];
  /** The kinds of product whose rules its name or category matched. */
  rules?: string[];
  unknown: string[];
  reason: string | null;
};

export type Report = {
  schema_version: number;
  generated_at: string;
  mission: { id: string; name: string; depth: string };
  run: {
    id: string;
    attempt: number;
    status: string;
    summary: string;
    started_at: string | null;
    finished_at: string | null;
  };
  constraints: Record<string, unknown>;
  plan: Plan | null;
  profile: Profile | null;
  counts: Record<OpportunityStatus, number>;
  notes: string[];
  failures: string[];
  ranked: ReportItem[];
  not_ranked: ReportItem[];
  limits: string[];
};

// --- words ---------------------------------------------------------------------------------

const money = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" });
const whole = new Intl.NumberFormat("en-US", { maximumFractionDigits: 0 });
const MINUS = "\u2212";

/** Display only: every amount was rounded by the server. */
export function dollars(value: string | null | undefined): string {
  if (value === null || value === undefined || value === "") return "—";
  return money.format(Number(value)).replace("-", MINUS);
}

/** A share such as "0.3525" as a whole percentage; one decimal below 10%. */
export function share(value: string | null | undefined): string {
  if (value === null || value === undefined || value === "") return "—";
  // Rounded to a tenth first, so 0.07 reads "7%" and not "7.0%".
  const hundred = Math.round(Number(value) * 1000) / 10;
  const text = Math.abs(hundred) < 10 && !Number.isInteger(hundred) ? hundred.toFixed(1) : hundred.toFixed(0);
  return `${text}%`.replace("-", MINUS);
}

export function count(value: string | number | null | undefined): string {
  if (value === null || value === undefined || value === "") return "—";
  return whole.format(Number(value));
}

/** "Medium (0.52)": the band in words, with the figure behind it. */
export function confidenceText(row: { band: string | null; confidence: string | null }): string {
  if (!row.band || row.confidence === null) return "—";
  return `${BAND[row.band] ?? row.band} (${Number(row.confidence).toFixed(2)})`;
}

/** "1 serious, 2 cautions, 5 notes": how many doubts stand against a result, heaviest first. */
export function doubtsText(by: { serious: number; caution: number; note: number } | null): string {
  if (!by) return "Not challenged yet";
  const parts = [
    by.serious > 0 && `${by.serious} serious`,
    by.caution > 0 && `${by.caution} caution${by.caution === 1 ? "" : "s"}`,
    by.note > 0 && `${by.note} note${by.note === 1 ? "" : "s"}`,
  ].filter(Boolean);
  return parts.length ? parts.join(", ") : "No doubts";
}

/** The range a score could fall in once what is unknown becomes known. */
export function rangeText(row: { score_low: string; score_high: string }): string {
  return `${row.score_low} to ${row.score_high}`;
}

/** How many days ago a figure was true, in words. */
export function ageText(days: number | null): string {
  if (days === null) return "Does not age";
  if (days === 0) return "Today";
  return days === 1 ? "1 day old" : `${whole.format(days)} days old`;
}

const PLAN_WORDS: Record<string, string> = {
  ads_share: "advertising",
  return_rate: "returns",
  first_order_units: "the first order",
};

/** The planning figures behind the sums, with the ones nobody chose marked as defaults. */
export function planLines(plan: Plan): { label: string; value: string; isDefault: boolean }[] {
  const isDefault = (name: string) => plan.defaults.includes(name);
  const lines = [
    { label: "Capital available", value: dollars(plan.capital), isDefault: false },
    { label: "Margin wanted after ads", value: share(plan.target_margin), isDefault: false },
    { label: "Advertising, as a share of sales", value: share(plan.ads_share), isDefault: isDefault("ads_share") },
    { label: "Units returned", value: share(plan.return_rate), isDefault: isDefault("return_rate") },
    {
      label: "Units in a first order",
      value: count(plan.first_order_units),
      isDefault: isDefault("first_order_units"),
    },
  ];
  if (plan.landed_cost_share !== null)
    lines.push({
      label: "Your guess at the landed cost",
      value: `${share(plan.landed_cost_share)} of the price`,
      isDefault: false,
    });
  return lines;
}

/** "advertising, returns and the first order", for the planning figures left to defaults. */
export function defaultsText(names: string[]): string {
  const words = names.map((name) => PLAN_WORDS[name] ?? name);
  if (words.length <= 1) return words.join("");
  return `${words.slice(0, -1).join(", ")} and ${words.at(-1)}`;
}

/**
 * The doubts every ranked result shares, so a report can say them once. Empty when there is
 * only one result: nothing is shared with nobody.
 */
export function sharedDoubts(items: { doubts: { severity: string; text: string }[] }[]) {
  if (items.length < 2) return [];
  const [first, ...rest] = items;
  return first.doubts.filter((doubt) =>
    rest.every((item) => item.doubts.some((other) => other.text === doubt.text)),
  );
}

// --- drawing -------------------------------------------------------------------------------

export type CostStep = {
  key: string;
  label: string;
  /** Where the bar starts and ends, in dollars a unit. For drawing only. */
  from: number;
  to: number;
  amount: string;
  total: boolean;
};

/**
 * The price, each cost taken off it in turn, and the profit left. Positions are for drawing
 * only: every amount shown is the server's.
 */
export function costSteps(lines: Line[]): CostStep[] {
  const out: CostStep[] = [];
  let running = 0;
  for (const line of lines) {
    const value = Number(line.amount);
    if (line.key === "price" || line.key === "profit") {
      out.push({ key: line.key, label: line.label, from: 0, to: value, amount: line.amount, total: true });
      if (line.key === "price") running = value;
      continue;
    }
    out.push({
      key: line.key,
      label: line.label,
      from: running,
      to: running + value,
      amount: line.amount,
      total: false,
    });
    running += value;
  }
  return out;
}

/** Where the score, and the range it could fall in, sit on a scale of 0 to 100. */
export function scoreMarks(row: { score: string; score_low: string; score_high: string }) {
  const clamp = (value: string) => Math.min(100, Math.max(0, Number(value)));
  return { low: clamp(row.score_low), high: clamp(row.score_high), score: clamp(row.score) };
}

// --- the report file -----------------------------------------------------------------------

/** The file name a download header names, or a fallback. */
export function downloadName(header: string | null, fallback: string): string {
  const found = /filename="([A-Za-z0-9._-]+)"/.exec(header ?? "");
  return found ? found[1] : fallback;
}

/** Fetches the run's results as a spreadsheet file and hands it to the browser to save. */
export async function downloadReport(orgId: string, runId: string): Promise<void> {
  const response = await fetch(`/api/proxy/runs/${runId}/report/csv`, { headers: { "X-Org-Id": orgId } });
  if (!response.ok) {
    const data = (await response.json().catch(() => ({}))) as { detail?: string };
    throw new Error(data.detail ?? "The file could not be made.");
  }
  const name = downloadName(response.headers.get("content-disposition"), "hunt-scout-report.csv");
  const url = URL.createObjectURL(await response.blob());
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  document.body.append(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}
