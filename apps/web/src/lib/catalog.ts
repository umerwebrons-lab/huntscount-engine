import { isAmount, units, usd } from "./decimal";
import { EMPTY, type LabForm } from "./profit-lab";
import type { Source } from "./sources";

export type FigureKey =
  | "price"
  | "rating"
  | "review_count"
  | "bsr"
  | "monthly_sales"
  | "monthly_revenue"
  | "seller_count";

/** Where the current value of one figure came from. */
export type FigureInfo = { on: string; source: string; label: string; data_class: string };

type Figures = {
  price: string | null;
  rating: string | null;
  review_count: number | null;
  bsr: number | null;
  monthly_sales: number | null;
  monthly_revenue: string | null;
  seller_count: number | null;
};

export type Product = Figures & {
  asin: string;
  marketplace: string;
  title: string;
  brand: string;
  category: string;
  note: string;
  weight_lb: string | null;
  length_in: string | null;
  width_in: string | null;
  height_in: string | null;
  revenue_per_review: string | null;
  figures: Partial<Record<FigureKey, FigureInfo>>;
  observed_on: string | null;
  watchlists: string[];
  updated_at: string;
};

export type Snapshot = Figures & {
  id: number;
  observed_on: string;
  source: string;
  source_label: string;
};

export type ProductDetail = { product: Product; history: Snapshot[] };
export type ProductPage = {
  items: Product[];
  total: number;
  limit: number;
  offset: number;
  categories: string[];
};
export type Watchlist = { id: string; name: string; count: number; created_at: string };

/** A product read through the workspace's own Amazon account, with what was and was not read. */
export type Refreshed = ProductDetail & { notes: string[] };
export type AmazonItem = {
  asin: string;
  title: string;
  brand: string;
  category: string;
  rank: number | null;
  rank_category: string;
  in_catalog: boolean;
};
export type AmazonSearch = {
  source: Source;
  data_class: string;
  caveats: string[];
  query: string;
  total: number;
  items: AmazonItem[];
};

export const AMAZON_KEY = "amazon_sp_api";

/** True once the workspace has stored credentials for its Amazon account. */
export function amazonConnected(providers: { key: string; state: string }[]): boolean {
  const amazon = providers.find((p) => p.key === AMAZON_KEY);
  return amazon !== undefined && amazon.state !== "awaiting_credentials";
}
export type Target = { key: string; label: string; required: boolean };
export type Preview = {
  headers: string[];
  row_count: number;
  sample: string[][];
  targets: Target[];
  suggested: Record<string, string | null>;
};
export type ImportRecord = {
  id: string;
  filename: string;
  source_label: string;
  observed_on: string;
  row_count: number;
  created_count: number;
  updated_count: number;
  skipped_count: number;
  problems: { line: number; message: string }[];
  created_at: string;
};

type Kind = "money" | "count" | "rating" | "rank";

export const FIGURES: { key: FigureKey; label: string; short: string; kind: Kind }[] = [
  { key: "price", label: "Price", short: "Price", kind: "money" },
  { key: "review_count", label: "Number of reviews", short: "Reviews", kind: "count" },
  { key: "rating", label: "Star rating", short: "Rating", kind: "rating" },
  { key: "bsr", label: "Best Sellers Rank", short: "Rank", kind: "rank" },
  { key: "monthly_sales", label: "Units sold a month (estimate)", short: "Units a month", kind: "count" },
  { key: "monthly_revenue", label: "Revenue a month (estimate)", short: "Revenue a month", kind: "money" },
  { key: "seller_count", label: "Number of sellers", short: "Sellers", kind: "count" },
];
const KINDS = Object.fromEntries(FIGURES.map((f) => [f.key, f.kind])) as Record<FigureKey, Kind>;

const MISSING = "—";

/** One figure as it is shown. A missing figure shows a dash, never a zero. */
export function show(key: FigureKey, value: string | number | null | undefined): string {
  if (value === null || value === undefined) return MISSING;
  const kind = KINDS[key];
  if (kind === "money") return usd(value);
  if (kind === "rank") return `#${units(value)}`;
  if (kind === "rating") return String(value);
  return units(value);
}

export const money = (value: string | null) => (value === null ? MISSING : usd(value));

/** What kind of figure this is, in plain words. */
export const DATA_CLASSES: Record<string, string> = {
  user_supplied: "from your file or entry",
  provider_estimate: "an estimate, not a measured figure",
  observed: "read from Amazon through your seller account",
};

const dayFormat = new Intl.DateTimeFormat("en-US", { dateStyle: "medium", timeZone: "UTC" });

/** A calendar date such as 2026-12-23, shown the same in every time zone. */
export function day(date: string): string {
  return dayFormat.format(new Date(`${date}T00:00:00Z`));
}

/** Today's date in UTC, which is the date the server compares against. */
export function todayUtc(now = new Date()): string {
  return now.toISOString().slice(0, 10);
}

/** Whole days from a date to today. */
export function age(date: string, today = todayUtc()): number {
  return Math.round((Date.parse(`${today}T00:00:00Z`) - Date.parse(`${date}T00:00:00Z`)) / 86_400_000);
}

/** Market figures drift; after this many days they are marked as old. */
export const OLD_AFTER_DAYS = 30;

export function figureNote(info: FigureInfo): string {
  return `${info.label}, ${day(info.on)}; ${DATA_CLASSES[info.data_class] ?? info.data_class}`;
}

// --- the explorer's filters --------------------------------------------------------------

export type SortKey =
  | "updated"
  | "asin"
  | "title"
  | "price"
  | "rating"
  | "reviews"
  | "bsr"
  | "sales"
  | "revenue"
  | "sellers"
  | "revenue_per_review";

export type FilterForm = {
  q: string;
  category: string;
  watchlist: string;
  minPrice: string;
  maxPrice: string;
  minRating: string;
  maxRating: string;
  minReviews: string;
  maxReviews: string;
  maxBsr: string;
  minSales: string;
  minRevenue: string;
  maxSellers: string;
};

export const NO_FILTERS: FilterForm = {
  q: "",
  category: "",
  watchlist: "",
  minPrice: "",
  maxPrice: "",
  minRating: "",
  maxRating: "",
  minReviews: "",
  maxReviews: "",
  maxBsr: "",
  minSales: "",
  minRevenue: "",
  maxSellers: "",
};

const PARAMS: [keyof FilterForm, string, "text" | "amount" | "whole" | "rating"][] = [
  ["q", "q", "text"],
  ["category", "category", "text"],
  ["watchlist", "watchlist", "text"],
  ["minPrice", "min_price", "amount"],
  ["maxPrice", "max_price", "amount"],
  ["minRating", "min_rating", "rating"],
  ["maxRating", "max_rating", "rating"],
  ["minReviews", "min_reviews", "whole"],
  ["maxReviews", "max_reviews", "whole"],
  ["maxBsr", "max_bsr", "whole"],
  ["minSales", "min_sales", "whole"],
  ["minRevenue", "min_revenue", "amount"],
  ["maxSellers", "max_sellers", "whole"],
];

export type FilterProblems = Partial<Record<keyof FilterForm, string>>;

export function filterProblems(form: FilterForm): FilterProblems {
  const found: FilterProblems = {};
  for (const [key, , kind] of PARAMS) {
    const value = form[key].trim();
    if (!value || kind === "text") continue;
    if (kind === "whole" && !/^\d{1,10}$/.test(value)) found[key] = "Enter a whole number";
    if (kind === "amount" && !isAmount(value)) found[key] = "Enter a number";
    if (kind === "rating" && (!isAmount(value) || Number(value) > 5)) found[key] = "Enter 0 to 5";
  }
  if (!found.maxBsr && form.maxBsr.trim() === "0") found.maxBsr = "A rank starts at 1";
  return found;
}

export const isFiltered = (form: FilterForm) => PARAMS.some(([key]) => form[key].trim() !== "");

/** The query string for one page of the explorer. Call only when `filterProblems` found none. */
export function productQuery(
  form: FilterForm,
  sort: SortKey,
  dir: "asc" | "desc",
  limit: number,
  offset: number,
): string {
  const query = new URLSearchParams();
  for (const [key, param] of PARAMS) {
    const value = form[key].trim();
    if (value) query.set(param, value);
  }
  query.set("sort", sort);
  query.set("dir", dir);
  query.set("limit", String(limit));
  if (offset) query.set("offset", String(offset));
  return query.toString();
}

/** Starting points for a search. Each says exactly what it sets; none is a verdict. */
export const PRESETS: { name: string; sets: string; filters: Partial<FilterForm>; sort: SortKey }[] = [
  {
    name: "Few reviews, real revenue",
    sets: "at most 200 reviews, at least $5,000 a month",
    filters: { maxReviews: "200", minRevenue: "5000" },
    sort: "revenue_per_review",
  },
  {
    name: "Selling despite weak ratings",
    sets: "rated 4.2 or lower, at least 300 units a month",
    filters: { maxRating: "4.2", minSales: "300" },
    sort: "sales",
  },
  {
    name: "Few sellers, good rank",
    sets: "at most 3 sellers, rank within 50,000",
    filters: { maxSellers: "3", maxBsr: "50000" },
    sort: "bsr",
  },
];

/** The direction a column sorts in when first chosen: names upward, the rest best-first. */
export function firstDirection(sort: SortKey): "asc" | "desc" {
  return sort === "asin" || sort === "title" || sort === "bsr" || sort === "sellers" ? "asc" : "desc";
}

// --- history ------------------------------------------------------------------------------

export type Point = { date: string; value: number; label: string };

/** One value per date for a chart: where two sources gave a figure for a date, the later entry. */
export function series(history: Snapshot[], key: FigureKey): Point[] {
  const byDate = new Map<string, Point>();
  for (const snapshot of history) {
    const value = snapshot[key];
    if (value === null) continue;
    byDate.set(snapshot.observed_on, {
      date: snapshot.observed_on,
      value: Number(value),
      label: snapshot.source_label,
    });
  }
  return [...byDate.values()].sort((a, b) => a.date.localeCompare(b.date));
}

/** How a figure moved between its first and latest reading, in words. Nothing is calculated. */
export function movement(points: Point[], key: FigureKey): string {
  if (points.length < 2) return "";
  const first = points[0];
  const last = points[points.length - 1];
  const from = `${show(key, first.value)} on ${day(first.date)}`;
  const to = `${show(key, last.value)} on ${day(last.date)}`;
  if (first.value === last.value) return `Unchanged: ${from} and ${to}.`;
  return `${last.value > first.value ? "Up" : "Down"} from ${from} to ${to}.`;
}

// --- recording figures by hand ---------------------------------------------------------------

export type SnapshotForm = Record<FigureKey, string> & { date: string; label: string };
export type SnapshotProblems = Partial<Record<FigureKey | "any", string>>;

export const DEFAULT_LABEL = "Entered by hand";

export function blankSnapshot(today = todayUtc()): SnapshotForm {
  return {
    date: today,
    label: DEFAULT_LABEL,
    price: "",
    rating: "",
    review_count: "",
    bsr: "",
    monthly_sales: "",
    monthly_revenue: "",
    seller_count: "",
  };
}

const CENTS = /^\d{1,9}(\.\d{1,2})?$/;

export function snapshotProblems(form: SnapshotForm): SnapshotProblems {
  const found: SnapshotProblems = {};
  let filled = 0;
  for (const { key, kind } of FIGURES) {
    const value = form[key].trim();
    if (!value) continue;
    filled += 1;
    if (kind === "money" && !CENTS.test(value)) found[key] = "Enter an amount such as 19.99";
    if (kind === "rating" && (!CENTS.test(value) || Number(value) > 5)) found[key] = "Enter 0 to 5";
    if (kind === "count" && !/^\d{1,9}$/.test(value)) found[key] = "Enter a whole number";
    if (kind === "rank" && !/^[1-9]\d{0,8}$/.test(value)) found[key] = "Enter a whole number from 1";
  }
  if (!filled) found.any = "Enter at least one figure";
  return found;
}

/** The request for one dated reading: only the figures typed, money as text. */
export function snapshotBody(form: SnapshotForm): Record<string, string | number> {
  const body: Record<string, string | number> = {
    observed_on: form.date,
    source_label: form.label.trim() || DEFAULT_LABEL,
  };
  for (const { key, kind } of FIGURES) {
    const value = form[key].trim();
    if (value) body[key] = kind === "money" || kind === "rating" ? value : Number(value);
  }
  return body;
}

// --- handing a product to the Profit Lab ---------------------------------------------------

/** A fresh Profit Lab form carrying what the catalog knows. Costs stay empty: they are yours. */
export function labPrefill(product: Product): LabForm {
  return {
    ...EMPTY,
    product: (product.title || product.asin).slice(0, 120),
    price: product.price ?? "",
    lengthIn: product.length_in ?? "",
    widthIn: product.width_in ?? "",
    heightIn: product.height_in ?? "",
    weightLb: product.weight_lb ?? "",
  };
}

// --- reading a file in the browser ---------------------------------------------------------

export const MAX_FILE_BYTES = 3_000_000;

/**
 * The text of a file whatever a spreadsheet saved it as: UTF-8, UTF-16 with a byte-order
 * mark, or the Windows Latin code page that older exports still use.
 */
export function decodeFile(bytes: ArrayBuffer): string {
  const head = new Uint8Array(bytes.slice(0, 2));
  if (head[0] === 0xff && head[1] === 0xfe) return new TextDecoder("utf-16le").decode(bytes);
  if (head[0] === 0xfe && head[1] === 0xff) return new TextDecoder("utf-16be").decode(bytes);
  try {
    return new TextDecoder("utf-8", { fatal: true }).decode(bytes);
  } catch {
    return new TextDecoder("windows-1252").decode(bytes);
  }
}

export const COMPARE_LIMIT = 6;

/** The ASINs named in a compare link: well-formed ones only, each once, at most six. */
export function parseAsins(text: string): string[] {
  const found: string[] = [];
  for (const part of text.toUpperCase().split(",")) {
    const asin = part.trim();
    if (/^[A-Z0-9]{10}$/.test(asin) && !found.includes(asin)) found.push(asin);
  }
  return found.slice(0, COMPARE_LIMIT);
}
