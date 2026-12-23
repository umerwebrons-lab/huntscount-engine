import { MONTH_NAMES, type Month, type Season } from "@/lib/sources";

/** Public interest in the kind of product a result is: three years of page views of one article. */
export type InterestSeen = {
  /** The words the article was looked for with, worked out from the product's name. */
  words: string;
  /** Null when no article has exactly that name. */
  article: string | null;
  url?: string;
  source?: string;
  retrieved_on?: string | null;
  months?: Month[];
  seasonality?: Season[];
  peak_months?: number[];
  typical_views?: number;
  /** The newest month, when the source had not finished counting it. */
  left_out?: Month | null;
  /** Last twelve months over the twelve before, less one: "0.5000" is half as many again. */
  change?: string | null;
  evidence?: string;
};

/** "Busiest: December (1.85× a typical month)." or that no month stands out. */
export function busiestText(seen: InterestSeen): string | null {
  const seasons = seen.seasonality ?? [];
  if (seasons.length !== 12) return null;
  const peaks = seen.peak_months ?? [];
  if (peaks.length === 0)
    return "No month stands at least 15% above a typical month: interest is steady through the year.";
  const index = (month: number) => seasons.find((season) => season.month === month)?.index;
  return `Busiest: ${peaks.map((month) => `${MONTH_NAMES[month - 1]} (${index(month)}× a typical month)`).join(", ")}.`;
}

/** "50% more views in the last twelve months than in the twelve before." */
export function changeText(seen: InterestSeen): string | null {
  if (seen.change == null) return null;
  const share = Number(seen.change);
  if (!Number.isFinite(share)) return null;
  const percent = Math.round(Math.abs(share) * 100);
  if (percent === 0) return "About as many views in the last twelve months as in the twelve before.";
  return `${percent}% ${share > 0 ? "more" : "fewer"} views in the last twelve months than in the twelve before.`;
}

/** " · 7 readings of public interest", or nothing when a run made none. */
export function readText(counts: { interest_lookups?: number }): string {
  const made = counts.interest_lookups ?? 0;
  return made > 0 ? ` · ${made} ${made === 1 ? "reading" : "readings"} of public interest` : "";
}
