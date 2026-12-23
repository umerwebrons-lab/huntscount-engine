import { describe, expect, it } from "vitest";
import { busiestText, changeText, readText, type InterestSeen } from "./interest";

const flat = Array.from({ length: 12 }, (_, i) => ({ month: i + 1, index: "0.92" }));
const seen: InterestSeen = {
  words: "garlic press",
  article: "Garlic press",
  seasonality: flat.map((season) => (season.month === 12 ? { month: 12, index: "1.85" } : season)),
  peak_months: [12],
  change: "0.5000",
};

describe("when interest is highest, in a sentence", () => {
  it("names the busy months with how far above a typical month each stands", () => {
    expect(busiestText(seen)).toBe("Busiest: December (1.85× a typical month).");
  });

  it("says so when no month stands out", () => {
    expect(busiestText({ ...seen, seasonality: flat, peak_months: [] })).toMatch(/^No month stands at least 15%/);
  });

  it("says nothing with under two years of views", () => {
    expect(busiestText({ ...seen, seasonality: [] })).toBeNull();
  });
});

describe("how views changed in a year, in a sentence", () => {
  it("gives the change as more or fewer views", () => {
    expect(changeText(seen)).toBe("50% more views in the last twelve months than in the twelve before.");
    expect(changeText({ ...seen, change: "-0.2040" })).toMatch(/^20% fewer views/);
  });

  it("calls a change under half a percent no change, and says nothing when there is no figure", () => {
    expect(changeText({ ...seen, change: "0.0020" })).toMatch(/^About as many views/);
    expect(changeText({ ...seen, change: null })).toBeNull();
    expect(changeText({ ...seen, change: "many" })).toBeNull();
  });
});

describe("how many readings of public interest a run made", () => {
  it("is left out when there were none and counted otherwise", () => {
    expect(readText({})).toBe("");
    expect(readText({ interest_lookups: 1 })).toBe(" · 1 reading of public interest");
    expect(readText({ interest_lookups: 7 })).toBe(" · 7 readings of public interest");
  });
});
