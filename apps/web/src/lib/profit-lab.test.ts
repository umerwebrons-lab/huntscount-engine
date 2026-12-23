import { describe, expect, it } from "vitest";
import { add, isAmount, percentToRate, rateToPercent, shift, usd, usdUnit } from "./decimal";
import {
  EMPTY,
  EXAMPLE,
  crossingText,
  driverChange,
  fromSavedState,
  isBlank,
  problems,
  toCalcInput,
  toCashflow,
  toSavedState,
  type SavedState,
} from "./profit-lab";
import { period, tierText } from "./reference";

describe("decimal text", () => {
  it("moves the decimal point without floating point", () => {
    expect(shift("12.5", -2)).toBe("0.125");
    expect(shift("5", -2)).toBe("0.05");
    expect(shift("0.125", 2)).toBe("12.5");
    expect(shift("0.30", 2)).toBe("30");
    expect(shift("1", 2)).toBe("100");
    expect(shift("0", -2)).toBe("0");
    expect(shift("-0.07", 2)).toBe("-7");
    // 0.07 * 100 is 7.000000000000001 in floating point.
    expect(rateToPercent("0.07")).toBe("7");
    expect(percentToRate("33.33")).toBe("0.3333");
  });

  it("adds exactly", () => {
    expect(add("0.1", "0.2")).toBe("0.3");
    expect(add("1100", "0", "0.05")).toBe("1100.05");
    expect(add("0", "0", "0")).toBe("0");
  });

  it("accepts only plain non-negative numbers", () => {
    expect(["12", "0.35", " 7 "].every(isAmount)).toBe(true);
    expect(["", "-1", "1e3", "1,000", "abc", ".5", "5."].some(isAmount)).toBe(false);
  });

  it("shows unit amounts at the server's precision, never re-rounded", () => {
    expect(usdUnit("5.0000")).toBe("$5.00");
    expect(usdUnit("-1.0775")).toBe("\u2212$1.0775");
    expect(usdUnit("-0.0000")).toBe("$0.00");
    expect(usdUnit("1234.5000")).toBe("$1,234.50");
    expect(usdUnit("5.1410")).toBe("$5.1410");
    expect(usdUnit("21.66")).toBe("$21.66");
    expect(usd("-9700.00", true)).toBe("\u2212$9,700");
  });
});

describe("Profit Lab form", () => {
  it("turns the worked example into the engine's input", () => {
    expect(problems(EXAMPLE)).toEqual({});
    expect(toCalcInput(EXAMPLE)).toEqual({
      fulfilment: "FBA",
      price: "29.99",
      order_qty: 1000,
      unit: { manufacturing: "5.00", packaging: "0.60", prep: "0.25", other_variable: "0" },
      shipment: {
        freight_insurance: "1100",
        brokerage: "150",
        inspection: "300",
        drayage: "0",
        other: "0",
        mpf: "33.58",
        hmf: "7.00",
      },
      duty: {
        components: [{ kind: "base", label: "Example duty", rate: "0.4" }],
        specific_per_unit: "0",
      },
      amazon: {
        referral_rate: "0.15",
        referral_min: "0.30",
        fulfilment_fee: "5.00",
        storage_per_unit: "0.12",
        inbound_per_unit: "0.30",
        other_per_unit: "0",
        source: "user_assumption",
      },
      fbm: { pick_pack: "0", shipping: "0", storage_per_unit: "0" },
      returns: { rate: "0.05", resellable_share: "0.5", processing_fee: "0" },
      ads: { tacos: "0.12" },
      launch_fixed: "3000",
      period: { units: "300", fixed_operating: "0" },
    });
  });

  it("sends looked-up referral tiers instead of a flat rate", () => {
    const input = toCalcInput({
      ...EXAMPLE,
      referralTiers: [
        { up_to: "15.00", rate: "0.0500" },
        { up_to: null, rate: "0.1700" },
      ],
      referralBasis: "whole",
      feeSource: "reference_tables",
      feeTableVersion: "2026-12",
    }) as { amazon: Record<string, unknown>; fee_table_version: string };
    expect(input.amazon.referral_rate).toBeUndefined();
    expect(input.amazon.referral_tier_basis).toBe("whole");
    expect(input.amazon.source).toBe("reference_tables");
    expect(input.fee_table_version).toBe("2026-12");
  });

  it("leaves customs fees out when they are not entered, so the engine can warn", () => {
    const input = toCalcInput({ ...EXAMPLE, mpf: "", hmf: "", duties: EMPTY.duties }) as {
      shipment: Record<string, unknown>;
      duty: { components: unknown[] };
    };
    expect("mpf" in input.shipment).toBe(false);
    expect(input.duty.components).toEqual([]);
  });

  it("reports problems by field and nothing for empty optional fields", () => {
    expect(isBlank(EMPTY)).toBe(true);
    expect(problems(EMPTY)).toEqual({
      price: "Required",
      orderQty: "Required",
      manufacturing: "Required",
    });
    const found = problems({
      ...EXAMPLE,
      price: "0",
      packaging: "1,5",
      tacosPercent: "120",
      orderQty: "10.5",
      horizon: "200",
      duties: [{ kind: "base", label: "Duty", percent: "abc" }],
    });
    expect(Object.keys(found).sort()).toEqual(
      ["duties", "horizon", "orderQty", "packaging", "price", "tacosPercent"].sort(),
    );
    expect(found.price).toBe("Must be above zero");
  });

  it("has no cash timeline without monthly sales", () => {
    expect(toCashflow({ ...EXAMPLE, unitsPerMonth: "" })).toBeNull();
    expect(toCashflow(EXAMPLE)).toMatchObject({
      horizon: 12,
      units_per_period: "300",
      deposit_share: "0.3",
      contingency_share: "0.15",
      available_capital: "15000",
      reorder: { enabled: false, safety_stock: "0" },
    });
  });

  it("reopens a saved scenario as it was saved", () => {
    const form = {
      ...EXAMPLE,
      product: "Garlic press",
      lengthIn: "10",
      widthIn: "6",
      heightIn: "2",
      weightLb: "1.2",
      category: "home_kitchen",
      reorder: true,
      safetyStock: "50",
      depositPercent: "40",
      duties: [
        { kind: "base" as const, label: "Base duty", percent: "3.4" },
        { kind: "section_301" as const, label: "Section 301", percent: "25" },
      ],
    };
    const saved = toSavedState(form) as SavedState;
    const reopened = fromSavedState(saved);
    expect(toSavedState(reopened)).toEqual(saved);
    expect(reopened.product).toBe("Garlic press");
    expect(reopened.duties).toEqual(form.duties);
    expect(reopened.depositPercent).toBe("40");
  });

  it("reopens what the server sends back: zeros, defaults and split freight", () => {
    const reopened = fromSavedState({
      calc: {
        price: "19.99",
        order_qty: 500,
        unit: { manufacturing: "4.10", packaging: "0", prep: "0.00" },
        shipment: { freight_insurance: "0", freight: "800.50", insurance: "24.5", mpf: null },
        duty: { ad_valorem_rate: "0.075", components: [] },
        amazon: { referral_rate: "0.15", fulfilment_fee: "3.50" },
        returns: { rate: "0.03", resellable_share: "0.5" },
        ads: { tacos: "0.07" },
        period: null,
      },
      cashflow: null,
    });
    expect(reopened.packaging).toBe("");
    expect(reopened.freight).toBe("825");
    expect(reopened.mpf).toBe("");
    expect(reopened.duties).toEqual([
      { kind: "base", label: "Base duty (general rate)", percent: "7.5" },
    ]);
    expect(reopened.tacosPercent).toBe("7");
    expect(reopened.resellablePercent).toBe("50");
    expect(reopened.unitsPerMonth).toBe("");
    expect(problems(reopened)).toEqual({});
  });
});

describe("wording", () => {
  it("describes a driver's change", () => {
    expect(driverChange("price_pct", "-0.1000")).toBe("\u221210%");
    expect(driverChange("tacos_points", "0.0500")).toBe("+5 pts");
    expect(driverChange("duty_points", "0.0000")).toBe("0 pts");
    expect(driverChange("freight_pct", "0.1250")).toBe("+12.5%");
    expect(crossingText({ driver: "tacos_points", delta: "0.1905", level: "0.3105" })).toBe(
      "Ad spend of 31.05% of sales (+19.05 pts)",
    );
  });

  it("describes where profit runs out", () => {
    expect(crossingText({ driver: "price_pct", delta: "-0.1905", level: "24.28" })).toBe(
      "Price of $24.28 (\u221219.05%)",
    );
    expect(crossingText({ driver: "volume_pct", delta: "-0.6000", level: "119.20" })).toBe(
      "120 units a month (\u221260%)",
    );
  });

  it("describes referral rules and table dates", () => {
    expect(tierText([{ up_to: null, rate: "0.1500" }], "portion")).toBe("15%");
    expect(
      tierText(
        [
          { up_to: "15.00", rate: "0.0800" },
          { up_to: null, rate: "0.1500" },
        ],
        "portion",
      ),
    ).toBe("8% up to $15.00, then 15% (each rate on its part of the price)");
    expect(period("2026-10-15", "2027-01-14")).toBe("15 Oct 2026 to 14 Jan 2027");
    expect(period("2027-02-01", null)).toBe("From 1 Feb 2027");
  });
});
