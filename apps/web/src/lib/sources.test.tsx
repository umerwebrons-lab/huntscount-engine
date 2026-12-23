import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { InterestChart, SeasonChart } from "@/components/charts/interest";
import { SourceLine } from "@/components/sources/source-line";
import type { DutyRow } from "./profit-lab";
import {
  STATES,
  chapter99Kind,
  leftOutText,
  monthLabel,
  retrieved,
  withAddedDuty,
  withBaseDuty,
  type Month,
  type TariffLine,
} from "./sources";

afterEach(cleanup);

const line = (patch: Partial<TariffLine>): TariffLine => ({
  hts: "8205.51.30",
  indent: 4,
  description: "Other (including parts)",
  general: "3.7%",
  inherited_from: null,
  general_rate: "0.037",
  additional_rate: null,
  special: "",
  other: "40%",
  units: [],
  footnotes: [],
  see_also: [],
  ...patch,
});
const CHAPTER_99 = line({
  hts: "9903.88.03",
  general: "The duty provided in the applicable subheading + 25%",
  general_rate: null,
  additional_rate: "0.25",
});
const BLANK: DutyRow[] = [{ kind: "base", label: "Base duty (general rate)", percent: "" }];

describe("duty rows from a tariff line", () => {
  it("puts the published general rate in the base row, exactly", () => {
    expect(withBaseDuty(BLANK, line({}))).toEqual([
      { kind: "base", label: "Base duty, HTS 8205.51.30", percent: "3.7" },
    ]);
    expect(withBaseDuty(BLANK, line({ general: "Free", general_rate: "0" }))[0].percent).toBe("0");
  });

  it("names the line the rate was inherited from", () => {
    const child = line({ hts: "8205.51.30.30", inherited_from: "8205.51.30" });
    expect(withBaseDuty(BLANK, child)[0].label).toBe("Base duty, HTS 8205.51.30");
  });

  it("replaces only the base row and keeps stacked duties", () => {
    const rows: DutyRow[] = [
      { kind: "section_301", label: "Section 301", percent: "25" },
      { kind: "base", label: "Old", percent: "40" },
    ];
    expect(withBaseDuty(rows, line({}))).toEqual([
      rows[0],
      { kind: "base", label: "Base duty, HTS 8205.51.30", percent: "3.7" },
    ]);
    const noBase: DutyRow[] = [{ kind: "other", label: "Other", percent: "5" }];
    expect(withBaseDuty(noBase, line({})).map((row) => row.kind)).toEqual(["base", "other"]);
  });

  it("never invents a rate for a line that has no plain percentage", () => {
    const copper = line({ general: "$1.509/kg", general_rate: null });
    expect(withBaseDuty(BLANK, copper)).toBe(BLANK);
    expect(withAddedDuty(BLANK, line({}))).toBe(BLANK);
  });

  it("adds a Chapter 99 duty once, however often it is chosen", () => {
    const once = withAddedDuty(withBaseDuty(BLANK, line({})), CHAPTER_99);
    expect(once).toEqual([
      { kind: "base", label: "Base duty, HTS 8205.51.30", percent: "3.7" },
      { kind: "section_301", label: "HTS 9903.88.03", percent: "25" },
    ]);
    expect(withAddedDuty(once, CHAPTER_99)).toEqual(once);
  });

  it("names a duty type only where the heading range is well established", () => {
    expect(chapter99Kind("9903.88.15")).toBe("section_301");
    expect(chapter99Kind("9903.80.01")).toBe("section_232");
    expect(chapter99Kind("9903.85.03")).toBe("section_232");
    expect(chapter99Kind("9903.01.25")).toBe("other");
    expect(chapter99Kind("9902.11.95")).toBe("other");
  });
});

describe("source labels", () => {
  it("gives every status a mark and words, so colour is never the only signal", () => {
    for (const state of Object.values(STATES)) {
      expect(state.label.length).toBeGreaterThan(1);
      expect(state.mark.length).toBeGreaterThan(0);
    }
    expect(STATES.unverified.label).toBe("Not checked yet");
  });

  it("says when an answer is a saved one", () => {
    const source = {
      provider: "usitc_hts",
      name: "US tariff schedule (USITC)",
      url: "https://hts.usitc.gov/search?query=8205.51.30",
      retrieved_at: "2026-12-23T15:08:21Z",
      cached: true,
    };
    expect(retrieved(source)).toMatch(/\(saved answer\)$/);
    expect(retrieved({ ...source, cached: false })).not.toMatch(/saved/);
    render(<SourceLine source={source} caveats={["Not legal advice."]} />);
    const link = screen.getByRole("link", { name: "US tariff schedule (USITC)" });
    expect(link.getAttribute("href")).toBe(source.url);
    expect(link.getAttribute("rel")).toContain("noopener");
    expect(screen.getByText("Not legal advice.")).toBeTruthy();
  });

  it("writes a month as words", () => {
    expect(monthLabel("2026-11")).toBe("Nov 2026");
    expect(monthLabel("2024-01")).toBe("Jan 2024");
  });
});

const MONTHS: Month[] = Array.from({ length: 36 }, (_, i) => {
  const month = ((i + 11) % 12) + 1;
  const year = 2023 + Math.floor((i + 11) / 12);
  return { month: `${year}-${String(month).padStart(2, "0")}`, views: month === 12 ? 2000 : 1000 };
});

describe("interest charts", () => {
  it("draws the months with a year under each January and a table of the numbers", () => {
    render(<InterestChart months={MONTHS} />);
    const chart = screen.getByRole("img", { name: "Line chart of monthly page views" });
    for (const year of ["2024", "2025", "2026"]) expect(within(chart).getByText(year)).toBeTruthy();
    expect(within(chart).queryByText("2023")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Show the numbers" }));
    const table = screen.getByRole("table");
    expect(within(table).getAllByRole("row")).toHaveLength(37);
    expect(within(table).getByRole("row", { name: "Dec 2023 2,000" })).toBeTruthy();
  });

  it("reads out a month from the keyboard", () => {
    render(<InterestChart months={MONTHS} />);
    const group = screen.getByRole("group");
    fireEvent.keyDown(group, { key: "ArrowRight" });
    expect(screen.getByRole("status").textContent).toBe("Dec 20232,000 views");
    fireEvent.keyDown(group, { key: "Escape" });
    expect(screen.queryByRole("status")).toBeNull();
  });

  it("shows each calendar month against a typical month", () => {
    const seasons = Array.from({ length: 12 }, (_, i) => ({
      month: i + 1,
      index: i === 11 ? "1.85" : "0.92",
    }));
    render(<SeasonChart seasons={seasons} />);
    const chart = screen.getByRole("img", { name: /compared with a typical month/ });
    expect(screen.getByText("Typical month (1.0)")).toBeTruthy();
    expect(within(chart).getByText("Dec")).toBeTruthy();
    expect(screen.getByRole("row", { name: "December 1.85" })).toBeTruthy();
  });
});

describe("a month the source had not finished counting", () => {
  it("is named with the few views counted for it", () => {
    expect(leftOutText({ month: "2026-11", views: 10 })).toBe(
      "Nov 2026 is left out: the source had counted only 10 views for it when it was read.",
    );
    expect(leftOutText({ month: "2026-11", views: 1 })).toMatch(/only 1 view for it/);
  });

  it("says nothing when no month was left out", () => {
    expect(leftOutText(null)).toBeNull();
    expect(leftOutText(undefined)).toBeNull();
  });
});
