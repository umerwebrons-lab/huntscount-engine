import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import type { Bar, UnitOut } from "@/lib/profit-lab";
import { column, linear, niceAxis, spread } from "./chart";
import { Tornado } from "./tornado";
import { Waterfall, steps } from "./waterfall";

afterEach(cleanup);

const line = (key: string, label: string, amount: string, share: string) => ({
  key,
  label,
  group: "x",
  amount,
  share_of_price: share,
});

// The worked example from docs/09, as the API returns it.
const UNIT = {
  price: "29.99",
  margin_after_ad: "0.1905",
  precise: { contribution_pre_ad: "9.3134", contribution_after_ad: "5.7146" },
  breakdown: [
    line("price", "Selling price", "29.9900", "1.0000"),
    line("manufacturing", "Manufacturing", "-5.0000", "-0.1667"),
    line("packaging", "Packaging", "-0.6000", "-0.0200"),
    line("prep", "Prep", "-0.2500", "-0.0083"),
    line("duty_0_base", "Example duty", "-2.2400", "-0.0747"),
    line("shipment", "Freight and customs fees", "-1.5906", "-0.0530"),
    line("referral", "Referral fee", "-4.4985", "-0.1500"),
    line("fulfilment", "FBA fulfilment", "-5.0000", "-0.1667"),
    line("storage", "Storage", "-0.1200", "-0.0040"),
    line("inbound", "Inbound", "-0.3000", "-0.0100"),
    line("other_fees", "Other Amazon fees", "0.0000", "0.0000"),
    line("returns", "Returns", "-1.0775", "-0.0359"),
    line("other_variable", "Other variable costs", "0.0000", "0.0000"),
    line("ads", "Advertising", "-3.5988", "-0.1200"),
  ],
} as unknown as UnitOut;

describe("chart helpers", () => {
  it("picks round ticks that cover the data", () => {
    expect(niceAxis(-9700, 21000)).toEqual({
      min: -10000,
      max: 25000,
      ticks: [-10000, -5000, 0, 5000, 10000, 15000, 20000, 25000],
    });
    expect(niceAxis(0, 0.106, 3).ticks).toEqual([0, 0.05, 0.1, 0.15]);
    expect(niceAxis(5, 5).ticks.length).toBeGreaterThan(1);
  });

  it("scales, rounds only the far end of a bar and separates labels", () => {
    expect(linear(0, 10, 100, 200)(2.5)).toBe(125);
    expect(column(0, 10, 20, 0)).not.toContain("NaN");
    expect(spread([50, 52, 100], 15, 0, 300)).toEqual([50, 65, 100]);
    expect(spread([290, 295, 299], 15, 0, 300)).toEqual([270, 285, 300]);
  });
});

describe("cost waterfall", () => {
  it("walks from the price down to the contribution, skipping empty lines", () => {
    const rows = steps(UNIT);
    expect(rows.map((r) => r.key)).toEqual([
      "price",
      "manufacturing",
      "packaging",
      "prep",
      "duty_0_base",
      "shipment",
      "referral",
      "fulfilment",
      "storage",
      "inbound",
      "returns",
      "cm1",
      "ads",
      "cm2",
    ]);
    const ads = rows.find((r) => r.key === "ads")!;
    // Each bar starts where the previous one ended; the last cost ends at the contribution.
    expect(ads.from).toBeCloseTo(9.3134, 4);
    expect(ads.to).toBeCloseTo(5.7146, 4);
    expect(rows.at(-1)).toMatchObject({ from: 0, amount: "5.7146", share: "0.1905", total: true });
  });

  it("shows every amount as text beside its bar", () => {
    render(<Waterfall unit={UNIT} />);
    const row = (name: string) => within(screen.getByRole("row", { name: new RegExp(name) }));
    expect(row("Referral fee").getByText("\u2212$4.4985")).toBeTruthy();
    expect(row("Referral fee").getByText("15.0%")).toBeTruthy();
    expect(row("Contribution after ads").getByText("$5.7146")).toBeTruthy();
    expect(row("Contribution after ads").getByText("19.1%")).toBeTruthy();
    expect(screen.queryByText("Other Amazon fees")).toBeNull();
  });
});

describe("sensitivity chart", () => {
  const bars: Bar[] = [
    {
      driver: "price_pct",
      low_delta: "-0.1000",
      high_delta: "0.0500",
      cm2_low: "3.5700",
      cm2_high: "6.7900",
      profit_low: "1071.00",
      profit_high: "2037.00",
    },
    {
      driver: "duty_points",
      low_delta: "0.1000",
      high_delta: "0.0000",
      cm2_low: "5.1500",
      cm2_high: "5.7146",
      profit_low: "1545.00",
      profit_high: "1714.37",
    },
  ];

  it("gives both ends of each range as numbers, per unit or per month", () => {
    const { rerender } = render(<Tornado bars={bars} base="5.7146" monthly={false} />);
    const price = within(screen.getByRole("row", { name: /Price/ }));
    expect(price.getByText("\u221210% to +5%")).toBeTruthy();
    expect(price.getByText("$3.57")).toBeTruthy();
    expect(price.getByText("$6.79")).toBeTruthy();
    expect(screen.getByText(/Base case \$5\.7146 a unit/)).toBeTruthy();

    rerender(<Tornado bars={bars} base="1714.37" monthly />);
    const duty = within(screen.getByRole("row", { name: /Duty rate/ }));
    expect(duty.getByText("+10 pts to 0 pts")).toBeTruthy();
    expect(duty.getByText("$1,545")).toBeTruthy();
    expect(screen.getByText(/Base case \$1,714 a month/)).toBeTruthy();
  });
});
