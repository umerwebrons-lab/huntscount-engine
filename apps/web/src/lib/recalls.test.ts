import { describe, expect, it } from "vitest";
import { recallsText, searchedText, type Recalls } from "./recalls";

const found: Recalls = {
  words: "garlic press",
  since: "2021-12-24",
  count: 2,
  capped: false,
  retrieved_on: "2026-12-24",
  source: "US product recalls (CPSC)",
  url: "https://www.cpsc.gov/Recalls",
  latest: [],
  evidence: "recalls.count",
};

describe("what a search of the recalls found, in a sentence", () => {
  it("counts the recalls and names the words searched", () => {
    expect(recallsText(found)).toBe(
      "2 recalls that name “garlic press”, dated Dec 24, 2021 or later.",
    );
    expect(recallsText({ ...found, count: 1 })).toMatch(/^1 recall that names “garlic press”/);
  });

  it("says a count is a floor when the source listed only its newest", () => {
    expect(recallsText({ ...found, count: 50, capped: true })).toMatch(/^At least 50 recalls that name/);
  });

  it("reports a search that found nothing as a search, not as a verdict", () => {
    expect(recallsText({ ...found, count: 0 })).toBe(
      "No recall that names “garlic press”, dated Dec 24, 2021 or later, was found.",
    );
  });
});

describe("how many recall searches a run made", () => {
  it("is left out when there were none, or the run is from before recalls were searched", () => {
    expect(searchedText({})).toBe("");
    expect(searchedText({ recall_searches: 0 })).toBe("");
  });

  it("is counted otherwise", () => {
    expect(searchedText({ recall_searches: 1 })).toBe(" · 1 recall search");
    expect(searchedText({ recall_searches: 7 })).toBe(" · 7 recall searches");
  });
});
