import { readOn } from "@/lib/rules";

/** What a search of the published recalls found for the kind of product a result is. */
export type Recalls = {
  /** The words searched, worked out from the product's name by rule. */
  words: string;
  /** Recalls dated on this day or later are counted. */
  since: string;
  count: number;
  /** True when there may be more than were counted. */
  capped: boolean;
  retrieved_on: string;
  source: string;
  url: string;
  latest: { number: string; date: string | null; title: string; url: string | null }[];
  evidence: string;
};

/** "2 recalls that name “garlic press”, dated Dec 24, 2021 or later." */
export function recallsText(found: Recalls): string {
  const since = `dated ${readOn(found.since)} or later`;
  if (found.count === 0) return `No recall that names “${found.words}”, ${since}, was found.`;
  const number = `${found.capped ? "At least " : ""}${found.count} ${found.count === 1 ? "recall" : "recalls"}`;
  const names = found.count === 1 && !found.capped ? "names" : "name";
  return `${number} that ${names} “${found.words}”, ${since}.`;
}

/** " · 7 recall searches", or nothing when a run made none. */
export function searchedText(counts: { recall_searches?: number }): string {
  const made = counts.recall_searches ?? 0;
  return made > 0 ? ` · ${made} recall ${made === 1 ? "search" : "searches"}` : "";
}
