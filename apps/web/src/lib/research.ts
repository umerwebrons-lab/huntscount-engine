import { isAmount, percentToRate, rateToPercent, units, usd } from "./decimal";

export type RunStatus =
  | "queued"
  | "planning"
  | "running"
  | "waiting_approval"
  | "waiting_provider"
  | "paused"
  | "validating"
  | "completed"
  | "completed_partial"
  | "failed"
  | "cancelling"
  | "cancelled";
export type Depth = "quick" | "standard" | "deep";
export type Risk = "low" | "medium" | "high";
type Tone = "good" | "warning" | "critical" | "neutral";
type Shown = { label: string; mark: string; tone: Tone };

/** A status is always a mark and words together; colour is never the only signal. */
export const STATUS: Record<RunStatus, Shown> = {
  queued: { label: "Queued", mark: "…", tone: "neutral" },
  planning: { label: "Planning", mark: "●", tone: "neutral" },
  running: { label: "Running", mark: "●", tone: "neutral" },
  validating: { label: "Checking results", mark: "●", tone: "neutral" },
  waiting_approval: { label: "Needs your answer", mark: "!", tone: "warning" },
  waiting_provider: { label: "Waiting for a data source", mark: "…", tone: "neutral" },
  paused: { label: "Paused at a limit", mark: "!", tone: "warning" },
  completed: { label: "Completed", mark: "✓", tone: "good" },
  completed_partial: { label: "Completed with gaps", mark: "!", tone: "warning" },
  failed: { label: "Failed", mark: "✕", tone: "critical" },
  cancelling: { label: "Cancelling", mark: "…", tone: "neutral" },
  cancelled: { label: "Cancelled", mark: "–", tone: "neutral" },
};

export const STEP_STATUS: Record<string, Shown> = {
  pending: { label: "Waiting", mark: "…", tone: "neutral" },
  running: { label: "In progress", mark: "●", tone: "neutral" },
  succeeded: { label: "Done", mark: "✓", tone: "good" },
  failed_final: { label: "Failed", mark: "✕", tone: "critical" },
  skipped: { label: "Skipped", mark: "–", tone: "neutral" },
  cancelled: { label: "Cancelled", mark: "–", tone: "neutral" },
};

export const TONES: Record<Tone, string> = {
  good: "var(--good)",
  warning: "var(--warning)",
  critical: "var(--critical)",
  neutral: "var(--border)",
};

export const STAGES: Record<string, string> = {
  plan: "Plan",
  discover: "Discover",
  screen: "Screen",
  refresh: "Refresh",
  analyse: "Score",
  recalls: "Recalls",
  interest: "Interest",
  validate: "Check",
};

const FINISHED: RunStatus[] = ["completed", "completed_partial", "failed", "cancelled"];
export const isFinished = (status: RunStatus) => FINISHED.includes(status);
/** A stopped run that a new attempt can pick up. */
export const canRestart = (status: RunStatus) =>
  status === "failed" || status === "cancelled" || status === "completed_partial";

export const DEPTHS: { key: Depth; label: string; detail: string }[] = [
  {
    key: "quick",
    label: "Quick",
    detail: "Uses what is in your catalog. Asks no data source and never stops to ask you.",
  },
  {
    key: "standard",
    label: "Standard",
    detail:
      "With your Amazon account connected: reads up to 10 products again and adds up to 5 new " +
      "items for each set of search words. Up to 40 calls. May ask you one question.",
  },
  {
    key: "deep",
    label: "Deep",
    detail:
      "With your Amazon account connected: reads up to 30 products again and adds up to 10 new " +
      "items for each set of search words. Up to 120 calls.",
  },
];

export type Fact = { label: string; value: string };
export type StepOutput = {
  summary: string;
  facts: Fact[];
  notes: string[];
  data: Record<string, unknown>;
};
export type Step = {
  id: string;
  position: number;
  stage: string;
  kind: string;
  title: string;
  critical: boolean;
  status: string;
  attempts: number;
  reused: boolean;
  output: StepOutput | null;
  error: string | null;
  started_at: string | null;
  finished_at: string | null;
};
export type Approval = {
  id: string;
  kind: string;
  title: string;
  reason: string;
  proposal: { constraints?: Record<string, unknown> };
  evidence: Record<string, unknown>;
  status: "pending" | "approved" | "rejected" | "expired";
  note: string;
  expires_at: string;
  decided_at: string | null;
  created_at: string;
};
export type Revision = {
  before: Record<string, unknown>;
  after: Record<string, unknown>;
  reason: string;
  approved: boolean;
  created_at: string;
};
export type Candidate = {
  asin: string;
  title: string;
  brand: string;
  category: string;
  price: string | null;
  rating: string | null;
  review_count: number | null;
  bsr: number | null;
  monthly_sales: number | null;
  monthly_revenue: string | null;
  observed_on: string | null;
};
export type RunResult = {
  summary: string;
  counts: { screened: number; candidates: number; added: number; read: number; recall_searches?: number; interest_lookups?: number };
  rejected: Record<string, number>;
  candidates: Candidate[];
  listed: number;
  notes: string[];
  failures: string[];
  /** Absent on runs made before results were scored. */
  ranking?: {
    profile: string;
    counts: Record<string, number>;
    kept: number;
    challenged: Record<string, number>;
  };
};
export type Budget = { steps: number; provider_calls: number; refinements: number; seconds: number };
export type Run = {
  id: string;
  mission_id: string;
  mission_name: string;
  depth: Depth;
  attempt: number;
  resumed_from: string | null;
  latest: boolean;
  status: RunStatus;
  status_reason: string;
  constraints: Record<string, unknown>;
  budget: Budget & { usd: string };
  spent: Budget & { usd: string };
  result: RunResult | null;
  version: number;
  last_seq: number;
  retry_at: string | null;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
  steps: Step[];
  approvals: Approval[];
  revisions: Revision[];
};
export type RunSummary = {
  id: string;
  attempt: number;
  status: RunStatus;
  status_reason: string;
  created_at: string;
  finished_at: string | null;
};
export type Mission = {
  id: string;
  name: string;
  depth: Depth;
  spend_cap_usd: string;
  constraints: Record<string, unknown>;
  limits: Record<string, number>;
  created_at: string;
  runs: RunSummary[];
};
type Range = { low: number; high: number };
export type Estimate = {
  blockers: string[];
  notes: string[];
  catalog_total: number;
  candidates_now: number;
  rejected: Record<string, number>;
  reasons: Record<string, string>;
  stages: { title: string; detail: string }[];
  steps: Range;
  provider_calls: Range;
  seconds: Range;
  cost_usd: string;
  budget: Budget;
  /** How many of the products that fit could be ranked with what is known today. */
  ranking: {
    counts: Record<string, number>;
    blocked_by: string[];
    defaults: string[];
    profile: string;
    calibrated: boolean;
    /** Regulated kinds that would be blocked, and how many products each holds back. */
    blocked_kinds?: { key: string; label: string; count: number }[] | null;
  } | null;
};

// --- the mission form ----------------------------------------------------------------------

export type MissionForm = {
  name: string;
  depth: Depth;
  capital: string;
  /** Target margin after ads, as a percentage. */
  margin: string;
  priceMin: string;
  priceMax: string;
  include: string[];
  exclude: string[];
  /** Search words, one set on each line. */
  keywords: string;
  maxCalls: string;
  maxMinutes: string;
  /** Planning figures, as percentages. Empty means the default is used and named. */
  adsShare: string;
  returnRate: string;
  firstOrderUnits: string;
  /** The user's own guess at the landed cost, as a percentage of the price. */
  landedShare: string;
  risk: Risk;
  /** Regulated kinds of product, by rule, that the mission may rank. */
  allow: string[];
};

export const BLANK_MISSION: MissionForm = {
  name: "",
  depth: "standard",
  capital: "",
  margin: "",
  priceMin: "",
  priceMax: "",
  include: [],
  exclude: [],
  keywords: "",
  maxCalls: "",
  maxMinutes: "",
  adsShare: "",
  returnRate: "",
  firstOrderUnits: "",
  landedShare: "",
  risk: "medium",
  allow: [],
};

export const RISKS: { key: Risk; label: string; detail: string }[] = [
  {
    key: "low",
    label: "Cautious",
    detail: "Results that rest on thin evidence fall furthest in the order.",
  },
  {
    key: "medium",
    label: "Balanced",
    detail: "Evidence counts for about a third of a result's place in the order.",
  },
  {
    key: "high",
    label: "Bold",
    detail: "The score decides the order almost alone; thin evidence costs little.",
  },
];

const WORDS = /^[\p{L}\p{N}_ .,'&/()%+-]+$/u;
const WHOLE = /^\d+$/;

export function splitWords(text: string): string[] {
  const seen = new Set<string>();
  const out: string[] = [];
  for (const line of text.split(/[\n;]/)) {
    const words = line.trim().replace(/\s+/g, " ");
    if (words && !seen.has(words.toLowerCase())) {
      seen.add(words.toLowerCase());
      out.push(words);
    }
  }
  return out;
}

export function missionProblems(form: MissionForm): Partial<Record<keyof MissionForm, string>> {
  const problems: Partial<Record<keyof MissionForm, string>> = {};
  const name = form.name.trim();
  if (!name) problems.name = "Give the mission a name.";
  else if (name.length > 120) problems.name = "At most 120 characters.";
  if (!isAmount(form.capital) || Number(form.capital) <= 0)
    problems.capital = "Enter the capital you can commit, above zero.";
  if (!isAmount(form.margin) || Number(form.margin) <= 0 || Number(form.margin) >= 100)
    problems.margin = "Enter a percentage above 0 and below 100.";
  for (const key of ["priceMin", "priceMax"] as const) {
    if (form[key].trim() && !isAmount(form[key])) problems[key] = "Enter a price, or leave it empty.";
  }
  if (
    !problems.priceMin &&
    !problems.priceMax &&
    form.priceMin.trim() &&
    form.priceMax.trim() &&
    Number(form.priceMin) >= Number(form.priceMax)
  )
    problems.priceMax = "The highest price must be above the lowest.";
  const words = splitWords(form.keywords);
  if (words.length > 5) problems.keywords = "At most 5 sets of search words.";
  else if (words.some((w) => w.length < 2 || w.length > 80 || !WORDS.test(w)))
    problems.keywords = "Use 2 to 80 letters, digits, spaces and ordinary punctuation on each line.";
  if (form.maxCalls.trim() && (!WHOLE.test(form.maxCalls.trim()) || Number(form.maxCalls) > 500))
    problems.maxCalls = "A whole number from 0 to 500, or leave it empty.";
  if (
    form.maxMinutes.trim() &&
    (!WHOLE.test(form.maxMinutes.trim()) || Number(form.maxMinutes) < 1 || Number(form.maxMinutes) > 120)
  )
    problems.maxMinutes = "A whole number from 1 to 120, or leave it empty.";
  for (const key of ["adsShare", "returnRate"] as const) {
    const value = form[key].trim();
    if (value && (!isAmount(value) || Number(value) >= 100))
      problems[key] = "A percentage from 0 to below 100, or leave it empty.";
  }
  const guess = form.landedShare.trim();
  if (guess && (!isAmount(guess) || Number(guess) <= 0 || Number(guess) >= 100))
    problems.landedShare = "A percentage above 0 and below 100, or leave it empty.";
  const order = form.firstOrderUnits.trim();
  if (order && (!WHOLE.test(order) || Number(order) < 1 || Number(order) > 1_000_000))
    problems.firstOrderUnits = "A whole number from 1 to 1,000,000, or leave it empty.";
  return problems;
}

/** The request body for a mission. Call only when `missionProblems` finds nothing. */
export function missionBody(form: MissionForm) {
  const limits: Record<string, number> = {};
  if (form.maxCalls.trim()) limits.provider_calls = Number(form.maxCalls);
  if (form.maxMinutes.trim()) limits.minutes = Number(form.maxMinutes);
  return {
    name: form.name.trim().replace(/\s+/g, " "),
    depth: form.depth,
    constraints: {
      capital_usd: form.capital.trim(),
      target_margin_after_ads: percentToRate(form.margin.trim()),
      price_min: form.priceMin.trim() || null,
      price_max: form.priceMax.trim() || null,
      categories_include: form.include,
      categories_exclude: form.exclude.filter((name) => !form.include.includes(name)),
      keywords: splitWords(form.keywords),
      risk_tolerance: form.risk,
      ads_share: form.adsShare.trim() ? percentToRate(form.adsShare.trim()) : null,
      return_rate: form.returnRate.trim() ? percentToRate(form.returnRate.trim()) : null,
      landed_cost_share: form.landedShare.trim() ? percentToRate(form.landedShare.trim()) : null,
      first_order_units: form.firstOrderUnits.trim() ? Number(form.firstOrderUnits) : null,
      allow_regulated: form.allow,
    },
    limits,
  };
}

// --- showing a run -------------------------------------------------------------------------

const text = (value: unknown) => (typeof value === "string" || typeof value === "number" ? String(value) : "");
const list = (value: unknown) => (Array.isArray(value) ? value.map(text).filter(Boolean) : []);
const dollars = (value: unknown) => (text(value) ? usd(text(value)) : "");

export function priceBand(low: unknown, high: unknown): string {
  if (text(low) && text(high)) return `${dollars(low)} to ${dollars(high)}`;
  if (text(low)) return `${dollars(low)} and above`;
  if (text(high)) return `Up to ${dollars(high)}`;
  return "Any price";
}

/**
 * The constraints of a run in the order a person thinks of them. `ruleLabels` names the
 * regulated kinds a mission allows; without it a kind is shown by its key.
 */
export function constraintLines(
  constraints: Record<string, unknown>,
  ruleLabels: Record<string, string> = {},
): Fact[] {
  const lines: Fact[] = [
    { label: "Capital available", value: dollars(constraints.capital_usd) },
    {
      label: "Target margin after ads",
      value: `${rateToPercent(text(constraints.target_margin_after_ads) || "0")}%`,
    },
    { label: "Price band", value: priceBand(constraints.price_min, constraints.price_max) },
  ];
  const include = list(constraints.categories_include);
  const exclude = list(constraints.categories_exclude);
  const words = list(constraints.keywords);
  lines.push({ label: "Categories", value: include.length ? include.join(", ") : "Any" });
  if (exclude.length) lines.push({ label: "Never these categories", value: exclude.join(", ") });
  if (words.length) lines.push({ label: "Search words", value: words.join("; ") });
  const percentage = (value: unknown) => `${rateToPercent(text(value))}%`;
  if (text(constraints.ads_share))
    lines.push({ label: "Advertising, as a share of sales", value: percentage(constraints.ads_share) });
  if (text(constraints.return_rate))
    lines.push({ label: "Units returned", value: percentage(constraints.return_rate) });
  if (text(constraints.first_order_units))
    lines.push({ label: "Units in a first order", value: units(text(constraints.first_order_units)) });
  if (text(constraints.landed_cost_share))
    lines.push({
      label: "Your guess at the landed cost",
      value: `${percentage(constraints.landed_cost_share)} of the price`,
    });
  const risk = RISKS.find((r) => r.key === text(constraints.risk_tolerance));
  if (risk && risk.key !== "medium") lines.push({ label: "Order of results", value: risk.label });
  const allowed = list(constraints.allow_regulated);
  if (allowed.length)
    lines.push({
      label: "Regulated kinds allowed",
      value: allowed.map((key) => ruleLabels[key] ?? key.replaceAll("_", " ")).join(", "),
    });
  return lines;
}

const CHANGE_LABELS: Record<string, string> = { price_min: "Lowest price", price_max: "Highest price" };

/** A proposed or approved change to the constraints, one line for each field. */
export function changeLines(before: Record<string, unknown>, after: Record<string, unknown>): string[] {
  return Object.keys(after).map((name) => {
    const label = CHANGE_LABELS[name] ?? name;
    const was = text(before[name]);
    const money = name.startsWith("price_");
    const show = (value: string) => (money ? usd(value) : value);
    return `${label}: ${was ? show(was) : "not set"} → ${show(text(after[name]))}`;
  });
}

export function duration(seconds: number): string {
  if (seconds < 60) return `${seconds} second${seconds === 1 ? "" : "s"}`;
  const minutes = Math.ceil(seconds / 60);
  return `${minutes} minute${minutes === 1 ? "" : "s"}`;
}

export function range(low: number, high: number, unit: (value: number) => string = String): string {
  return low === high ? unit(low) : `${unit(low)} to ${unit(high)}`;
}

export type Meter = { name: string; used: number; limit: number; label: string };

export function meters(run: Pick<Run, "budget" | "spent">): Meter[] {
  const { budget, spent } = run;
  return [
    { name: "Steps", used: spent.steps, limit: budget.steps, label: `${spent.steps} of ${budget.steps}` },
    {
      name: "Calls to data sources",
      used: spent.provider_calls,
      limit: budget.provider_calls,
      label: `${spent.provider_calls} of ${budget.provider_calls}`,
    },
    {
      name: "Working time",
      used: spent.seconds,
      limit: budget.seconds,
      label: `${duration(spent.seconds)} of ${duration(budget.seconds)}`,
    },
    {
      name: "Rounds of refinement",
      used: spent.refinements,
      limit: budget.refinements,
      label: `${spent.refinements} of ${budget.refinements}`,
    },
  ];
}

/** Steps in the order they were planned, grouped under the stage each belongs to. */
export function byStage(steps: Step[]): { stage: string; label: string; steps: Step[] }[] {
  const groups: { stage: string; label: string; steps: Step[] }[] = [];
  for (const step of steps) {
    const last = groups.at(-1);
    if (last && last.stage === step.stage) last.steps.push(step);
    else groups.push({ stage: step.stage, label: STAGES[step.stage] ?? step.stage, steps: [step] });
  }
  return groups;
}

// --- live events ---------------------------------------------------------------------------

export type RunEvent = { seq: number; type: string; at: string; payload: Record<string, unknown> };

/** Splits received text into whole server-sent events, keeping the unfinished tail. */
export function takeFrames(buffer: string): { frames: string[]; rest: string } {
  const parts = buffer.replace(/\r\n/g, "\n").split("\n\n");
  const rest = parts.pop() ?? "";
  return { frames: parts.filter((part) => part.trim() !== ""), rest };
}

export function parseFrame(frame: string): { event: string; data: string } | null {
  let event = "";
  const data: string[] = [];
  for (const line of frame.split("\n")) {
    if (line.startsWith("event:")) event = line.slice(6).trim();
    else if (line.startsWith("data:")) data.push(line.slice(5).trim());
  }
  return event ? { event, data: data.join("\n") } : null;
}

/** One line for the activity list, or null for an event not worth a line. */
export function describeEvent(event: RunEvent): string | null {
  const p = event.payload;
  const title = text(p.title);
  switch (event.type) {
    case "run.status": {
      const shown = STATUS[text(p.status) as RunStatus];
      const reason = text(p.reason);
      return `${shown ? shown.label : text(p.status)}${reason ? `: ${reason}` : ""}`;
    }
    case "step.started":
      return `Started: ${title}${Number(p.attempt) > 1 ? ` (attempt ${Number(p.attempt)})` : ""}`;
    case "step.completed":
      return `${p.reused ? "Taken from the earlier attempt" : "Done"}: ${title}. ${text(p.summary)}`.trim();
    case "step.failed":
      return p.retry
        ? `Failed, trying again in ${Math.ceil(Number(p.retry_in))} seconds: ${title}. ${text(p.reason)}`
        : `Failed: ${title}. ${text(p.reason)}`;
    case "approval.required":
      return `Question: ${title} ${text(p.reason)}`.trim();
    case "approval.decided":
      return `The request was ${text(p.decision) === "approved" ? "approved" : text(p.decision)}.`;
    case "strategy.revised":
      return "The constraints were changed with approval.";
    case "budget.updated":
      return p.hit ? "A limit was reached." : null;
    default:
      return null;
  }
}

/**
 * Follows a run's events until the run finishes or the signal aborts.
 * Reconnects from the last event seen, so nothing is missed or repeated.
 */
export async function followRun(
  orgId: string,
  runId: string,
  onEvent: (event: RunEvent) => void,
  signal: AbortSignal,
  pause = 1500,
): Promise<void> {
  let last = 0;
  while (!signal.aborted) {
    let ended = false;
    try {
      const response = await fetch(`/api/proxy/runs/${runId}/events`, {
        headers: { "X-Org-Id": orgId, "Last-Event-ID": String(last) },
        signal,
      });
      if (response.status === 401 || response.status === 403 || response.status === 404) return;
      if (response.ok && response.body) {
        const reader = response.body.getReader();
        const decoder = new TextDecoder();
        let buffer = "";
        for (;;) {
          const { done, value } = await reader.read();
          if (done) break;
          const taken = takeFrames(buffer + decoder.decode(value, { stream: true }));
          buffer = taken.rest;
          for (const frame of taken.frames) {
            const parsed = parseFrame(frame);
            if (!parsed) continue;
            if (parsed.event === "end") {
              ended = true;
              continue;
            }
            const data = JSON.parse(parsed.data) as Omit<RunEvent, "type">;
            if (data.seq > last) {
              last = data.seq;
              onEvent({ seq: data.seq, type: parsed.event, at: data.at, payload: data.payload });
            }
          }
        }
      }
    } catch {
      if (signal.aborted) return;
    }
    if (ended) return;
    await new Promise((resolve) => setTimeout(resolve, pause));
  }
}
