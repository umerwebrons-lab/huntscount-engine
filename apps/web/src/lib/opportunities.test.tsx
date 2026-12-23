import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import {
  CostWaterfall,
  Dimensions,
  Doubts,
  EvidenceTable,
  Findings,
  Metrics,
  NotRankedTable,
  RankedTable,
  ScoreMeter,
} from "@/components/research/opportunity";
import {
  ageText,
  confidenceText,
  costSteps,
  count,
  defaultsText,
  dollars,
  doubtsText,
  downloadName,
  downloadReport,
  planLines,
  rangeText,
  scoreMarks,
  share,
  sharedDoubts,
  type Dimension,
  type Economics,
  type Evidence,
  type Line,
  type OpportunityRow,
} from "./opportunities";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

const LINES: Line[] = [
  { key: "price", label: "Selling price", amount: "24.99" },
  { key: "referral", label: "Amazon referral fee", amount: "-3.75" },
  { key: "fulfilment", label: "FBA fulfilment fee", amount: "-3.86" },
  { key: "ads", label: "Advertising", amount: "-3.00" },
  { key: "landed", label: "Product, landed", amount: "-8.81" },
  { key: "profit", label: "Profit after ads", amount: "5.57" },
];

const row = (patch: Partial<OpportunityRow>): OpportunityRow => ({
  id: "o1",
  run_id: "r1",
  asin: "B0RANK0001",
  title: "Garlic Press",
  brand: "Acme",
  category: "Kitchen & Dining",
  status: "ranked",
  rank: 1,
  score: "61.4",
  score_low: "52.6",
  score_high: "68.9",
  known_weight: "0.75",
  confidence: "0.52",
  band: "medium",
  verdict: "weak",
  ceiling: "8.81",
  price: "24.99",
  monthly_units: "1200",
  review_count: 340,
  reason: null,
  doubts: 3,
  doubts_by: { serious: 0, caution: 3, note: 0 },
  ...patch,
});

const dimension = (patch: Partial<Dimension>): Dimension => ({
  key: "demand",
  label: "Demand",
  weight: "0.2",
  points: "72.0",
  confidence: "0.45",
  contribution: "14.4",
  completeness: "1",
  missing: [],
  metrics: [],
  ...patch,
});

const FACTS: Evidence[] = [
  {
    key: "price",
    label: "Selling price",
    value: "$24.99",
    kind: "money",
    data_class: "user_supplied",
    source: "Tool export, products.csv",
    observed_on: "2026-12-20",
    method: "",
    inputs: [],
  },
  {
    key: "ceiling",
    label: "Highest landed cost",
    value: "$8.81",
    kind: "money",
    data_class: "derived",
    source: "Calculated",
    observed_on: null,
    method: "The price less every fee and the margin you want.",
    inputs: ["price"],
  },
];

describe("words for a result", () => {
  it("shows money, shares and counts the way the server rounded them", () => {
    expect(dollars("8.81")).toBe("$8.81");
    expect(dollars("-1.5")).toBe("\u2212$1.50");
    expect(dollars(null)).toBe("—");
    expect(dollars("")).toBe("—");
    expect(share("0.3525")).toBe("35%");
    expect(share("0.075")).toBe("7.5%");
    expect(share("0.05")).toBe("5%");
    // 0.07 x 100 is 7.000000000000001 in floating point; it must still read as 7%.
    expect(share("0.07")).toBe("7%");
    expect(share("0.2937")).toBe("29%");
    expect(share("-0.04")).toBe("\u22124%");
    expect(share(undefined)).toBe("—");
    expect(count("1200")).toBe("1,200");
    expect(count(null)).toBe("—");
  });

  it("puts confidence, ranges and ages into words", () => {
    expect(confidenceText({ band: "medium", confidence: "0.52" })).toBe("Medium (0.52)");
    expect(confidenceText({ band: null, confidence: null })).toBe("—");
    expect(rangeText({ score_low: "52.6", score_high: "68.9" })).toBe("52.6 to 68.9");
    expect(doubtsText({ serious: 1, caution: 2, note: 5 })).toBe("1 serious, 2 cautions, 5 notes");
    expect(doubtsText({ serious: 0, caution: 1, note: 1 })).toBe("1 caution, 1 note");
    expect(doubtsText({ serious: 0, caution: 0, note: 0 })).toBe("No doubts");
    expect(doubtsText(null)).toBe("Not challenged yet");
    expect([ageText(null), ageText(0), ageText(1), ageText(1200)]).toEqual([
      "Does not age",
      "Today",
      "1 day old",
      "1,200 days old",
    ]);
  });

  it("names the planning figures nobody chose", () => {
    const lines = planLines({
      capital: "15000",
      target_margin: "0.18",
      ads_share: "0.12",
      return_rate: "0.05",
      first_order_units: 500,
      landed_cost_share: null,
      defaults: ["ads_share", "first_order_units"],
    });
    expect(lines.map((l) => [l.label, l.value, l.isDefault])).toEqual([
      ["Capital available", "$15,000.00", false],
      ["Margin wanted after ads", "18%", false],
      ["Advertising, as a share of sales", "12%", true],
      ["Units returned", "5%", false],
      ["Units in a first order", "500", true],
    ]);
    expect(
      planLines({
        capital: "1",
        target_margin: "0.2",
        ads_share: "0.1",
        return_rate: "0.05",
        first_order_units: 1,
        landed_cost_share: "0.3",
        defaults: [],
      }).at(-1),
    ).toEqual({ label: "Your guess at the landed cost", value: "30% of the price", isDefault: false });
    expect(defaultsText([])).toBe("");
    expect(defaultsText(["ads_share"])).toBe("advertising");
    expect(defaultsText(["ads_share", "return_rate", "first_order_units"])).toBe(
      "advertising, returns and the first order",
    );
  });
});

describe("a report", () => {
  const doubt = (text: string, severity = "note") => ({ severity, text });

  it("says once what stands against every result", () => {
    const drafts = doubt("The fees are drafts.", "caution");
    const one = doubt("One source.");
    const shared = sharedDoubts([
      { doubts: [drafts, one, doubt("Sales are falling.", "caution")] },
      { doubts: [one, drafts] },
      { doubts: [drafts, doubt("Many sellers."), one] },
    ]);
    expect(shared).toEqual([drafts, one]);
  });

  it("shares nothing when there is one result, or none", () => {
    expect(sharedDoubts([{ doubts: [doubt("One source.")] }])).toEqual([]);
    expect(sharedDoubts([])).toEqual([]);
    expect(sharedDoubts([{ doubts: [doubt("A")] }, { doubts: [doubt("B")] }])).toEqual([]);
  });
});

describe("positions for drawing", () => {
  it("steps down from the price through each cost to the profit", () => {
    const steps = costSteps(LINES);
    expect(steps.map((s) => s.key)).toEqual(["price", "referral", "fulfilment", "ads", "landed", "profit"]);
    expect(steps[0]).toMatchObject({ from: 0, to: 24.99, total: true });
    expect(steps[1]).toMatchObject({ from: 24.99, total: false, amount: "-3.75" });
    expect(steps[1].to).toBeCloseTo(21.24);
    // Each cost starts where the one before it ended.
    for (let i = 2; i < 5; i++) expect(steps[i].from).toBeCloseTo(steps[i - 1].to);
    expect(steps[4].to).toBeCloseTo(5.57);
    expect(steps[5]).toMatchObject({ from: 0, to: 5.57, total: true });
  });

  it("keeps a score and its range inside the scale", () => {
    expect(scoreMarks({ score: "61.4", score_low: "52.6", score_high: "68.9" })).toEqual({
      low: 52.6,
      high: 68.9,
      score: 61.4,
    });
    expect(scoreMarks({ score: "104", score_low: "-3", score_high: "120" })).toEqual({
      low: 0,
      high: 100,
      score: 100,
    });
  });
});

describe("the report file", () => {
  it("takes a plain file name from the header and nothing else", () => {
    expect(downloadName('attachment; filename="hunt-scout-report-2026-12-23-1a2b3c4d.csv"', "x.csv")).toBe(
      "hunt-scout-report-2026-12-23-1a2b3c4d.csv",
    );
    expect(downloadName('attachment; filename="../../evil.csv"', "x.csv")).toBe("x.csv");
    expect(downloadName(null, "x.csv")).toBe("x.csv");
  });

  it("asks for the file with the workspace and saves what came back", async () => {
    const fetcher = vi.fn(
      async () =>
        new Response("\ufeffRank,Product\r\n1,Garlic Press\r\n", {
          status: 200,
          headers: {
            "Content-Type": "text/csv; charset=utf-8",
            "Content-Disposition": 'attachment; filename="hunt-scout-report-2026-12-23-1a2b3c4d.csv"',
          },
        }),
    );
    vi.stubGlobal("fetch", fetcher);
    const made = vi.fn(() => "blob:made");
    const freed = vi.fn();
    vi.stubGlobal("URL", { createObjectURL: made, revokeObjectURL: freed });
    const saved: string[] = [];
    vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(function (this: HTMLAnchorElement) {
      saved.push(this.download);
    });

    await downloadReport("org-1", "run-1");

    expect(fetcher).toHaveBeenCalledWith("/api/proxy/runs/run-1/report/csv", { headers: { "X-Org-Id": "org-1" } });
    expect(saved).toEqual(["hunt-scout-report-2026-12-23-1a2b3c4d.csv"]);
    expect(freed).toHaveBeenCalledWith("blob:made");
    expect(document.querySelector("a[download]")).toBeNull();
  });

  it("says why when the file cannot be made", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => new Response(JSON.stringify({ detail: "The run has not finished." }), { status: 409 })),
    );
    await expect(downloadReport("org-1", "run-1")).rejects.toThrow("The run has not finished.");
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => new Response("not json", { status: 502 })),
    );
    await expect(downloadReport("org-1", "run-1")).rejects.toThrow("The file could not be made.");
  });
});

describe("a result on screen", () => {
  it("gives the score and its range in words", () => {
    render(<ScoreMeter row={row({})} />);
    const meter = screen.getByRole("meter", { name: "Score" });
    expect(meter.getAttribute("aria-valuenow")).toBe("61.4");
    expect(meter.getAttribute("aria-valuetext")).toBe(
      "61.4 out of 100. Between 52.6 and 68.9 once what is not known becomes known.",
    );
  });

  it("draws a part nothing is known about as an outline and never as a number", () => {
    render(
      <Dimensions
        score="61.4"
        unknownPoints="35"
        dimensions={[
          dimension({}),
          dimension({
            key: "sourcing",
            label: "Sourcing",
            weight: "0.1",
            points: null,
            confidence: null,
            contribution: "3.5",
          }),
        ]}
      />,
    );
    const known = screen.getByRole("row", { name: /Demand/ });
    expect(within(known).getByText("72.0")).toBeTruthy();
    expect(within(known).getByText("0.45")).toBeTruthy();
    const unknown = screen.getByRole("row", { name: /Sourcing/ });
    expect(within(unknown).getByText("Not known")).toBeTruthy();
    expect(within(unknown).getByText("3.5")).toBeTruthy();
    const bar = unknown.querySelector("td[aria-hidden] div div") as HTMLElement;
    expect(bar.style.border).toContain("dashed");
    expect(bar.style.width).toBe("35%");
    expect(bar.style.background).toBe("");
    expect(within(screen.getByRole("row", { name: /^Score/ })).getByText("61.4")).toBeTruthy();
  });

  it("lists the figures behind a part and names the ones that are missing", () => {
    render(
      <Metrics
        dimensions={[
          dimension({
            key: "stability",
            label: "Stability",
            missing: ["price_volatility"],
            missing_labels: ["How much the price moves"],
            metrics: [
              {
                key: "demand_trend",
                label: "Change in sales",
                value: "0.120000",
                shown: "+12%",
                points: "64.0",
                share: "1",
                confidence: "0.4",
                data_class: "provider_estimate",
                age_days: 3,
                sources: 1,
                evidence: ["trend"],
              },
            ],
          }),
        ]}
      />,
    );
    const figure = screen.getByRole("row", { name: /Change in sales/ });
    expect(figure.textContent).toContain("+12%");
    expect(figure.textContent).toContain("A tool's estimate");
    expect(figure.textContent).toContain("3 days old");
    expect(screen.getByRole("row", { name: /How much the price moves/ }).textContent).toContain("Not known");
    expect(screen.queryByText("price_volatility")).toBeNull();
  });

  it("shows the price, each cost and the most the product may cost", () => {
    render(<CostWaterfall economics={{ lines: LINES } as Economics} />);
    expect(screen.getAllByRole("row")).toHaveLength(LINES.length + 1);
    expect(screen.getByRole("row", { name: /The product, landed: at most/ }).textContent).toContain(
      "\u2212$8.81",
    );
    expect(screen.getByRole("row", { name: /Profit after ads/ }).textContent).toContain("$5.57");
    expect(screen.getByRole("row", { name: /Amazon referral fee/ }).textContent).toContain("\u2212$3.75");
  });

  it("ties each finding and doubt to the evidence it rests on", () => {
    render(
      <>
        <Findings
          dimensions={[dimension({ key: "profitability", label: "Profitability" })]}
          evidence={FACTS}
          findings={[
            {
              key: "ceiling",
              dimension: "profitability",
              text: "It may cost up to $8.81 to land.",
              evidence: ["ceiling", "gone"],
            },
          ]}
        />
        <Doubts
          evidence={FACTS}
          doubts={[
            { key: "one_source", severity: "serious", text: "Sales come from one file.", evidence: ["price"] },
            { key: "defaults", severity: "odd", text: "Defaults were used.", evidence: [] },
          ]}
        />
        <EvidenceTable evidence={FACTS} />
      </>,
    );
    expect(screen.getByText("It may cost up to $8.81 to land.")).toBeTruthy();
    const cited = screen.getByRole("link", { name: "Highest landed cost" });
    expect(cited.getAttribute("href")).toBe("#evidence-ceiling");
    // A key with no evidence behind it is never shown as a link.
    expect(screen.queryByRole("link", { name: "gone" })).toBeNull();
    expect(document.getElementById("evidence-ceiling")?.textContent).toContain("Calculated");
    expect(document.getElementById("evidence-price")?.textContent).toContain("Your figure");
    expect(screen.getByText("Serious")).toBeTruthy();
    // A severity this page does not know is shown as a note, not dropped.
    expect(screen.getByText("Note")).toBeTruthy();
  });

  it("lists ranked results with a link to each, and the others with the reason", () => {
    render(
      <>
        <RankedTable
          items={[
            row({}),
            row({
              id: "o2",
              rank: 2,
              title: "",
              verdict: "holds",
              doubts: 6,
              doubts_by: { serious: 0, caution: 1, note: 5 },
            }),
          ]}
        />
        <NotRankedTable
          items={[
            row({
              id: "o3",
              asin: "B0RANK0003",
              title: "Spatula Set",
              status: "insufficient_evidence",
              rank: null,
              verdict: null,
              ceiling: null,
              reason: "Nothing says how many it sells.",
            }),
          ]}
        />
      </>,
    );
    const first = screen.getByRole("row", { name: /Garlic Press/ });
    expect(within(first).getByRole("link", { name: "Garlic Press" }).getAttribute("href")).toBe(
      "/opportunities/o1",
    );
    for (const text of ["61.4", "52.6 to 68.9", "Medium (0.52)", "Thin evidence", "3 cautions", "$8.81", "1,200"])
      expect(first.textContent).toContain(text);
    // A product without a title is named by its ASIN.
    const second = screen.getAllByRole("row")[2];
    expect(within(second).getByRole("link", { name: "B0RANK0001" })).toBeTruthy();
    expect(second.textContent).toContain("Holds up");
    expect(second.textContent).toContain("1 caution, 5 notes");
    const other = screen.getByRole("row", { name: /Spatula Set/ });
    expect(other.textContent).toContain("Needs more evidence");
    expect(other.textContent).toContain("Nothing says how many it sells.");
    expect(within(other).getByRole("link", { name: "Spatula Set" }).getAttribute("href")).toBe(
      "/opportunities/o3",
    );
  });
});
