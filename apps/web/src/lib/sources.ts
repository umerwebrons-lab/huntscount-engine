import { rateToPercent } from "./decimal";
import type { DutyKind, DutyRow } from "./profit-lab";

export type ProviderState =
  | "verified_live"
  | "unverified"
  | "failing"
  | "awaiting_credentials"
  | "manual_import"
  | "planned"
  | "disabled";

export type Provider = {
  key: string;
  name: string;
  gives: string;
  kind: string;
  state: ProviderState;
  cost: string;
  terms: string;
  docs_url: string;
  note: string;
  fields: { name: string; label: string; secret: boolean }[];
  has_credential: boolean;
  credential_set_at: string | null;
  last_check_at: string | null;
  last_check_detail: string | null;
  calls_30d: number;
  failed_30d: number;
};

export type Check = { ok: boolean; detail: string; provider: Provider };

type Tone = "good" | "warning" | "critical" | "neutral";

/** A status is always a mark and words together; colour is never the only signal. */
export const STATES: Record<ProviderState, { label: string; mark: string; tone: Tone }> = {
  verified_live: { label: "Working", mark: "✓", tone: "good" },
  unverified: { label: "Not checked yet", mark: "?", tone: "neutral" },
  failing: { label: "Failing", mark: "✕", tone: "critical" },
  awaiting_credentials: { label: "Needs your credentials", mark: "!", tone: "warning" },
  manual_import: { label: "Manual import", mark: "↥", tone: "neutral" },
  planned: { label: "Not built yet", mark: "…", tone: "neutral" },
  disabled: { label: "Off", mark: "–", tone: "neutral" },
};

export const TONE_COLORS: Record<Tone, string> = {
  good: "var(--good)",
  warning: "var(--warning)",
  critical: "var(--critical)",
  neutral: "var(--border)",
};

export type Source = {
  provider: string;
  name: string;
  url: string;
  retrieved_at: string;
  cached: boolean;
};

type Lookup<T> = { source: Source; data_class: string; caveats: string[]; result: T };

export type TariffLine = {
  hts: string;
  indent: number;
  description: string;
  general: string;
  inherited_from: string | null;
  general_rate: string | null;
  additional_rate: string | null;
  special: string;
  other: string;
  units: string[];
  footnotes: string[];
  see_also: string[];
};
export type Tariff = Lookup<{
  query: string;
  release: string | null;
  total: number;
  lines: TariffLine[];
}>;

export type Recall = {
  number: string;
  date: string | null;
  title: string;
  url: string | null;
  description: string;
  products: string[];
  hazards: string[];
  remedies: string[];
  made_in: string[];
  units: string | null;
};
export type Recalls = Lookup<{ query: string; total: number; recalls: Recall[] }>;

export type Fx = Lookup<{ base: string; quote: string; rate: string; date: string }>;

export type Month = { month: string; views: number };
export type Season = { month: number; index: string };
export type Interest = Lookup<{
  article: string;
  months: Month[];
  seasonality: Season[];
  peak_months: number[];
  /** The newest month, when the source had not finished counting it. It is not in `months`. */
  left_out?: Month | null;
}> & { alternatives: string[]; seasonality_class: string };

export const MONTH_NAMES = [
  "January",
  "February",
  "March",
  "April",
  "May",
  "June",
  "July",
  "August",
  "September",
  "October",
  "November",
  "December",
];

/** "2026-11" as "Nov 2026". */
export function monthLabel(month: string): string {
  const [year, number] = month.split("-");
  return `${MONTH_NAMES[Number(number) - 1]?.slice(0, 3) ?? number} ${year}`;
}

/** A newest month the source had not finished counting, in a sentence. */
export function leftOutText(month: Month | null | undefined): string | null {
  if (!month) return null;
  const views = `${month.views} ${month.views === 1 ? "view" : "views"}`;
  return `${monthLabel(month.month)} is left out: the source had counted only ${views} for it when it was read.`;
}

/** When an answer was fetched, in the reader's own time zone. */
export function retrieved(source: Source): string {
  const when = new Date(source.retrieved_at).toLocaleString(undefined, {
    dateStyle: "medium",
    timeStyle: "short",
  });
  return source.cached ? `${when} (saved answer)` : when;
}

/**
 * The kind of duty a Chapter 99 heading belongs to, where the heading range is well
 * established. Anything else is left as "other" for the importer to name.
 */
export function chapter99Kind(heading: string): DutyKind {
  if (heading.startsWith("9903.88.")) return "section_301";
  if (/^9903\.8[015]\./.test(heading)) return "section_232";
  return "other";
}

/** Puts the looked-up general rate in the base duty row, keeping every other row. */
export function withBaseDuty(rows: DutyRow[], line: TariffLine): DutyRow[] {
  if (line.general_rate === null) return rows;
  const base: DutyRow = {
    kind: "base",
    label: `Base duty, HTS ${line.inherited_from ?? line.hts}`,
    percent: rateToPercent(line.general_rate),
  };
  const index = rows.findIndex((row) => row.kind === "base");
  if (index >= 0) return rows.map((row, i) => (i === index ? base : row));
  // An untouched first row is replaced rather than left blank above the new one.
  const blank = rows.length === 1 && rows[0].percent.trim() === "";
  return blank ? [base] : [base, ...rows];
}

/** Adds a duty from a Chapter 99 heading, or updates it if that heading is already there. */
export function withAddedDuty(rows: DutyRow[], line: TariffLine): DutyRow[] {
  if (line.additional_rate === null) return rows;
  const label = `HTS ${line.hts}`;
  const added: DutyRow = {
    kind: chapter99Kind(line.hts),
    label,
    percent: rateToPercent(line.additional_rate),
  };
  const index = rows.findIndex((row) => row.label === label);
  return index >= 0 ? rows.map((row, i) => (i === index ? added : row)) : [...rows, added];
}
