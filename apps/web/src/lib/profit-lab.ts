import { add, isAmount, percentToRate, rateToPercent, usdUnit } from "./decimal";

export type DutyKind = "base" | "section_301" | "section_232" | "ad_cvd" | "reciprocal" | "other";
export type DutyRow = { kind: DutyKind; label: string; percent: string };
export type TierRow = { up_to: string | null; rate: string };

export const DUTY_KINDS: Record<DutyKind, string> = {
  base: "Base duty (general rate)",
  section_301: "Section 301",
  section_232: "Section 232",
  ad_cvd: "Antidumping or countervailing",
  reciprocal: "Reciprocal tariff",
  other: "Other",
};

/** Every input on the screen, as typed. Percent fields hold percent, not rates. */
export type LabForm = {
  product: string;
  fulfilment: "FBA" | "FBM";
  price: string;
  orderQty: string;
  manufacturing: string;
  packaging: string;
  prep: string;
  otherVariable: string;
  freight: string;
  brokerage: string;
  inspection: string;
  drayage: string;
  shipmentOther: string;
  mpf: string;
  hmf: string;
  duties: DutyRow[];
  dutySpecific: string;
  lengthIn: string;
  widthIn: string;
  heightIn: string;
  weightLb: string;
  category: string;
  productType: string;
  monthsStored: string;
  referralPercent: string;
  referralTiers: TierRow[];
  referralBasis: "whole" | "portion";
  referralMin: string;
  fulfilmentFee: string;
  storagePerUnit: string;
  inboundPerUnit: string;
  otherPerUnit: string;
  feeSource: string;
  feeTableVersion: string;
  fbmPickPack: string;
  fbmShipping: string;
  fbmStorage: string;
  returnPercent: string;
  resellablePercent: string;
  returnFee: string;
  tacosPercent: string;
  unitsPerMonth: string;
  fixedMonthly: string;
  launchFixed: string;
  horizon: string;
  productionMonths: string;
  transitMonths: string;
  checkinMonths: string;
  depositPercent: string;
  payoutDelay: string;
  reorder: boolean;
  safetyStock: string;
  availableCapital: string;
  contingencyPercent: string;
};

/** The fields that hold free text: all of them except the lists and switches. */
export type TextField = {
  [K in keyof LabForm]: string extends LabForm[K] ? K : never;
}[keyof LabForm];

export const EMPTY: LabForm = {
  product: "",
  fulfilment: "FBA",
  price: "",
  orderQty: "",
  manufacturing: "",
  packaging: "",
  prep: "",
  otherVariable: "",
  freight: "",
  brokerage: "",
  inspection: "",
  drayage: "",
  shipmentOther: "",
  mpf: "",
  hmf: "",
  duties: [{ kind: "base", label: DUTY_KINDS.base, percent: "" }],
  dutySpecific: "",
  lengthIn: "",
  widthIn: "",
  heightIn: "",
  weightLb: "",
  category: "",
  productType: "standard",
  monthsStored: "1",
  referralPercent: "",
  referralTiers: [],
  referralBasis: "portion",
  referralMin: "",
  fulfilmentFee: "",
  storagePerUnit: "",
  inboundPerUnit: "",
  otherPerUnit: "",
  feeSource: "user_assumption",
  feeTableVersion: "",
  fbmPickPack: "",
  fbmShipping: "",
  fbmStorage: "",
  returnPercent: "",
  resellablePercent: "50",
  returnFee: "",
  tacosPercent: "",
  unitsPerMonth: "",
  fixedMonthly: "",
  launchFixed: "",
  horizon: "12",
  productionMonths: "1",
  transitMonths: "1",
  checkinMonths: "0",
  depositPercent: "30",
  payoutDelay: "1",
  reorder: false,
  safetyStock: "",
  availableCapital: "",
  contingencyPercent: "15",
};

export const EXAMPLE_NAME = "Example product";

/** The worked example from the financial specification. Illustrative, not real quotes. */
export const EXAMPLE: LabForm = {
  ...EMPTY,
  product: EXAMPLE_NAME,
  price: "29.99",
  orderQty: "1000",
  manufacturing: "5.00",
  packaging: "0.60",
  prep: "0.25",
  freight: "1100",
  brokerage: "150",
  inspection: "300",
  mpf: "33.58",
  hmf: "7.00",
  duties: [{ kind: "base", label: "Example duty", percent: "40" }],
  referralPercent: "15",
  referralMin: "0.30",
  fulfilmentFee: "5.00",
  storagePerUnit: "0.12",
  inboundPerUnit: "0.30",
  returnPercent: "5",
  tacosPercent: "12",
  unitsPerMonth: "300",
  launchFixed: "3000",
  availableCapital: "15000",
};

type Json = Record<string, unknown>;
export type Problems = Partial<Record<keyof LabForm, string>>;

const AMOUNTS: TextField[] = [
  "price",
  "manufacturing",
  "packaging",
  "prep",
  "otherVariable",
  "freight",
  "brokerage",
  "inspection",
  "drayage",
  "shipmentOther",
  "mpf",
  "hmf",
  "dutySpecific",
  "referralMin",
  "fulfilmentFee",
  "storagePerUnit",
  "inboundPerUnit",
  "otherPerUnit",
  "fbmPickPack",
  "fbmShipping",
  "fbmStorage",
  "returnFee",
  "unitsPerMonth",
  "fixedMonthly",
  "launchFixed",
  "safetyStock",
  "availableCapital",
];
const PERCENTS: TextField[] = [
  "referralPercent",
  "returnPercent",
  "resellablePercent",
  "tacosPercent",
  "depositPercent",
  "contingencyPercent",
];
const WHOLE: [TextField, number, number][] = [
  ["orderQty", 1, 10_000_000],
  ["horizon", 1, 104],
  ["productionMonths", 0, 24],
  ["transitMonths", 0, 24],
  ["checkinMonths", 0, 24],
  ["payoutDelay", 0, 6],
];
const REQUIRED: TextField[] = ["price", "orderQty", "manufacturing"];

/** Problems that would make the request invalid, by field. Empty optional fields are fine. */
export function problems(form: LabForm): Problems {
  const found: Problems = {};
  for (const key of AMOUNTS) {
    const value = form[key].trim();
    if (value && !isAmount(value)) found[key] = "Enter a number, for example 12.50";
  }
  for (const key of PERCENTS) {
    const value = form[key].trim();
    if (value && (!isAmount(value) || Number(value) > 100)) found[key] = "Enter 0 to 100";
  }
  for (const [key, low, high] of WHOLE) {
    const value = form[key].trim();
    if (!value) continue;
    if (!/^\d+$/.test(value) || Number(value) < low || Number(value) > high) {
      found[key] = `Enter a whole number from ${low} to ${high}`;
    }
  }
  for (const key of REQUIRED) {
    if (!form[key].trim()) found[key] = "Required";
  }
  if (!found.price && Number(form.price) === 0) found.price = "Must be above zero";
  const badDuty = form.duties.some(
    (d) => d.percent.trim() && (!isAmount(d.percent) || Number(d.percent) > 1000),
  );
  if (badDuty) found.duties = "Each duty rate is a percentage from 0 to 1000";
  return found;
}

/** True when nothing needed for a calculation has been entered yet. */
export function isBlank(form: LabForm): boolean {
  return REQUIRED.every((key) => !form[key].trim());
}

const amount = (value: string) => value.trim() || "0";
const rate = (percent: string) => percentToRate(percent.trim() || "0");

/** The engine's input. Call only when `problems` found none. */
export function toCalcInput(form: LabForm): Json {
  const duties = form.duties.filter((d) => d.percent.trim());
  const amazon: Json = {
    referral_min: amount(form.referralMin),
    fulfilment_fee: amount(form.fulfilmentFee),
    storage_per_unit: amount(form.storagePerUnit),
    inbound_per_unit: amount(form.inboundPerUnit),
    other_per_unit: amount(form.otherPerUnit),
    source: form.feeSource,
  };
  if (form.referralTiers.length) {
    amazon.referral_tiers = form.referralTiers;
    amazon.referral_tier_basis = form.referralBasis;
  } else {
    amazon.referral_rate = rate(form.referralPercent);
  }
  const shipment: Json = {
    freight_insurance: amount(form.freight),
    brokerage: amount(form.brokerage),
    inspection: amount(form.inspection),
    drayage: amount(form.drayage),
    other: amount(form.shipmentOther),
  };
  if (form.mpf.trim()) shipment.mpf = form.mpf.trim();
  if (form.hmf.trim()) shipment.hmf = form.hmf.trim();
  const input: Json = {
    fulfilment: form.fulfilment,
    price: form.price.trim(),
    order_qty: Number(form.orderQty),
    unit: {
      manufacturing: form.manufacturing.trim(),
      packaging: amount(form.packaging),
      prep: amount(form.prep),
      other_variable: amount(form.otherVariable),
    },
    shipment,
    duty: {
      components: duties.map((d) => ({
        kind: d.kind,
        label: d.label.trim() || DUTY_KINDS[d.kind],
        rate: percentToRate(d.percent.trim()),
      })),
      specific_per_unit: amount(form.dutySpecific),
    },
    amazon,
    fbm: {
      pick_pack: amount(form.fbmPickPack),
      shipping: amount(form.fbmShipping),
      storage_per_unit: amount(form.fbmStorage),
    },
    returns: {
      rate: rate(form.returnPercent),
      resellable_share: rate(form.resellablePercent),
      processing_fee: amount(form.returnFee),
    },
    ads: { tacos: rate(form.tacosPercent) },
    launch_fixed: amount(form.launchFixed),
  };
  if (form.unitsPerMonth.trim()) {
    input.period = { units: form.unitsPerMonth.trim(), fixed_operating: amount(form.fixedMonthly) };
  }
  if (form.feeTableVersion) input.fee_table_version = form.feeTableVersion;
  return input;
}

/** Cash-flow settings, or null when no monthly volume is entered. */
export function toCashflow(form: LabForm): Json | null {
  if (!form.unitsPerMonth.trim() || Number(form.unitsPerMonth) === 0) return null;
  const params: Json = {
    period: "month",
    horizon: Number(form.horizon || "12"),
    units_per_period: form.unitsPerMonth.trim(),
    production_periods: Number(form.productionMonths || "0"),
    transit_periods: Number(form.transitMonths || "0"),
    checkin_periods: Number(form.checkinMonths || "0"),
    deposit_share: rate(form.depositPercent),
    payout_delay_periods: Number(form.payoutDelay || "0"),
    fixed_per_period: amount(form.fixedMonthly),
    reorder: { enabled: form.reorder, safety_stock: amount(form.safetyStock) },
    contingency_share: rate(form.contingencyPercent),
  };
  if (form.availableCapital.trim()) params.available_capital = form.availableCapital.trim();
  return params;
}

/** Fields that exist only on the screen and are saved beside the engine input. */
const SCREEN_ONLY = [
  "product",
  "lengthIn",
  "widthIn",
  "heightIn",
  "weightLb",
  "category",
  "productType",
  "monthsStored",
] as const;

export function toSavedState(form: LabForm): Json {
  const state: Json = {
    calc: toCalcInput(form),
    form: Object.fromEntries(SCREEN_ONLY.map((key) => [key, form[key]])),
  };
  const flow = toCashflow(form);
  if (flow) state.cashflow = flow;
  return state;
}

type Text = string | number | null;
type SavedCalc = {
  fulfilment?: "FBA" | "FBM";
  price?: Text;
  order_qty?: Text;
  unit?: { manufacturing?: Text; packaging?: Text; prep?: Text; other_variable?: Text };
  shipment?: {
    freight_insurance?: Text;
    freight?: Text;
    insurance?: Text;
    brokerage?: Text;
    inspection?: Text;
    drayage?: Text;
    other?: Text;
    mpf?: Text;
    hmf?: Text;
  };
  duty?: {
    ad_valorem_rate?: string | null;
    components?: { kind: DutyKind; label: string; rate: string }[];
    specific_per_unit?: Text;
  };
  amazon?: {
    referral_rate?: Text;
    referral_tiers?: TierRow[];
    referral_tier_basis?: "whole" | "portion";
    referral_min?: Text;
    fulfilment_fee?: Text;
    storage_per_unit?: Text;
    inbound_per_unit?: Text;
    other_per_unit?: Text;
    source?: string;
  };
  fbm?: { pick_pack?: Text; shipping?: Text; storage_per_unit?: Text };
  returns?: { rate?: Text; resellable_share?: Text; processing_fee?: Text };
  ads?: { tacos?: Text };
  period?: { units?: Text; fixed_operating?: Text } | null;
  launch_fixed?: Text;
  fee_table_version?: string | null;
};
type SavedCashflow = {
  horizon?: number;
  production_periods?: number;
  transit_periods?: number;
  checkin_periods?: number;
  deposit_share?: Text;
  payout_delay_periods?: number;
  reorder?: { enabled?: boolean; safety_stock?: Text };
  available_capital?: Text;
  contingency_share?: Text;
};
export type SavedState = {
  calc: SavedCalc;
  cashflow?: SavedCashflow | null;
  form?: Record<string, string>;
};

const text = (value: Text | undefined): string => (value == null ? "" : String(value));
/** A saved zero shows as an empty field, the way it was typed. */
const shown = (value: Text | undefined): string => {
  const string = text(value);
  return /^0(\.0+)?$/.test(string) ? "" : string;
};
const shownPercent = (value: Text | undefined): string => {
  const string = shown(value);
  return string ? rateToPercent(string) : "";
};
const percentOr = (value: Text | undefined, fallback: string): string =>
  value == null ? fallback : rateToPercent(String(value));

/** Rebuilds the screen from a saved scenario, so it reopens as it was saved. */
export function fromSavedState(saved: SavedState): LabForm {
  const { calc, cashflow } = saved;
  const amazon = calc.amazon ?? {};
  const shipment = calc.shipment ?? {};
  const returns = calc.returns ?? {};
  const duty = calc.duty ?? {};
  const components = duty.components?.length
    ? duty.components
    : duty.ad_valorem_rate
      ? [{ kind: "base" as const, label: DUTY_KINDS.base, rate: duty.ad_valorem_rate }]
      : [];
  const form: LabForm = {
    ...EMPTY,
    fulfilment: calc.fulfilment ?? "FBA",
    price: shown(calc.price),
    orderQty: shown(calc.order_qty),
    manufacturing: shown(calc.unit?.manufacturing),
    packaging: shown(calc.unit?.packaging),
    prep: shown(calc.unit?.prep),
    otherVariable: shown(calc.unit?.other_variable),
    // Three freight fields on the wire, one on the screen.
    freight: shown(
      add(
        text(shipment.freight_insurance) || "0",
        text(shipment.freight) || "0",
        text(shipment.insurance) || "0",
      ),
    ),
    brokerage: shown(shipment.brokerage),
    inspection: shown(shipment.inspection),
    drayage: shown(shipment.drayage),
    shipmentOther: shown(shipment.other),
    mpf: text(shipment.mpf),
    hmf: text(shipment.hmf),
    duties: components.length
      ? components.map((c) => ({ kind: c.kind, label: c.label, percent: rateToPercent(c.rate) }))
      : EMPTY.duties,
    dutySpecific: shown(duty.specific_per_unit),
    referralPercent: shownPercent(amazon.referral_rate),
    referralTiers: amazon.referral_tiers ?? [],
    referralBasis: amazon.referral_tier_basis ?? "portion",
    referralMin: shown(amazon.referral_min),
    fulfilmentFee: shown(amazon.fulfilment_fee),
    storagePerUnit: shown(amazon.storage_per_unit),
    inboundPerUnit: shown(amazon.inbound_per_unit),
    otherPerUnit: shown(amazon.other_per_unit),
    feeSource: amazon.source ?? "user_assumption",
    feeTableVersion: calc.fee_table_version ?? "",
    fbmPickPack: shown(calc.fbm?.pick_pack),
    fbmShipping: shown(calc.fbm?.shipping),
    fbmStorage: shown(calc.fbm?.storage_per_unit),
    returnPercent: shownPercent(returns.rate),
    resellablePercent: percentOr(returns.resellable_share, "50"),
    returnFee: shown(returns.processing_fee),
    tacosPercent: shownPercent(calc.ads?.tacos),
    unitsPerMonth: shown(calc.period?.units),
    fixedMonthly: shown(calc.period?.fixed_operating),
    launchFixed: shown(calc.launch_fixed),
  };
  if (cashflow) {
    form.horizon = String(cashflow.horizon ?? 12);
    form.productionMonths = String(cashflow.production_periods ?? 1);
    form.transitMonths = String(cashflow.transit_periods ?? 1);
    form.checkinMonths = String(cashflow.checkin_periods ?? 0);
    form.depositPercent = percentOr(cashflow.deposit_share, "30");
    form.payoutDelay = String(cashflow.payout_delay_periods ?? 1);
    form.reorder = Boolean(cashflow.reorder?.enabled);
    form.safetyStock = shown(cashflow.reorder?.safety_stock);
    form.availableCapital = text(cashflow.available_capital);
    form.contingencyPercent = percentOr(cashflow.contingency_share, "15");
  }
  const screen: Partial<Record<(typeof SCREEN_ONLY)[number], string>> = {};
  for (const key of SCREEN_ONLY) {
    const value = saved.form?.[key];
    if (typeof value === "string") screen[key] = value;
  }
  return { ...form, ...screen };
}

export type Warning = { code: string; message: string };
export type Line = {
  key: string;
  label: string;
  group: string;
  amount: string;
  share_of_price: string;
};
export type UnitOut = {
  engine_version: string;
  fee_table_version: string | null;
  tariff_set_version: string | null;
  price: string;
  landed_unit_cost: string;
  contribution_pre_ad: string;
  contribution_after_ad: string;
  ad_per_unit: string;
  tacos: string;
  margin_after_ad: string;
  breakeven_tacos: string;
  unit_roi: string | null;
  breakeven_units: number | null;
  order_cost: string;
  precise: Record<string, string>;
  period: {
    units: string;
    revenue: string;
    contribution: string;
    operating_profit: string;
    net_profit: string;
  } | null;
  breakdown: Line[];
  warnings: Warning[];
};
export type CaseName = "conservative" | "base" | "optimistic";
export type Cases<T> = Record<CaseName, T>;
export type Bar = {
  driver: string;
  low_delta: string;
  high_delta: string;
  cm2_low: string;
  cm2_high: string;
  profit_low: string | null;
  profit_high: string | null;
};
export type Crossing = { driver: string; delta: string; level: string };
export type Sensitivity = { tornado: Bar[]; crossings: Crossing[] };
export type FlowRow = {
  index: number;
  units_sold: string;
  lost_sales: string;
  units_on_hand: string;
  cash_in: string;
  cash_out: string;
  net: string;
  cumulative: string;
  low_point: string;
};
export type Flow = {
  rows: FlowRow[];
  initial_capital: string;
  peak_capital: string;
  trough_period: number | null;
  recovery_period: number | null;
  ending_cash: string;
  cash_roi: string | null;
  units_sold: string;
  lost_sales: string;
  orders_placed: number;
};
export type Gate = { available: string; limit: string; peak_conservative: string; passes: boolean };
export type CashflowOut = Cases<Flow> & { budget_gate: Gate | null };
export type Spread = { mean: string; p5: string; p25: string; p50: string; p75: string; p95: string };
export type Histogram = { start: string; width: string; counts: number[] };
export type RiskOut = {
  iterations: number;
  seed: number;
  cm2: Spread;
  margin: Spread;
  profit: Spread | null;
  probability_of_loss: string;
  histogram: Histogram;
  capital: {
    iterations: number;
    peak_capital: Spread;
    probability_over_budget: string | null;
    probability_not_recovered: string;
  } | null;
};

export const CASES: { key: CaseName; label: string }[] = [
  { key: "conservative", label: "Conservative" },
  { key: "base", label: "Base" },
  { key: "optimistic", label: "Optimistic" },
];

export const DRIVER_LABELS: Record<string, string> = {
  price_pct: "Price",
  volume_pct: "Sales volume",
  manufacturing_pct: "Manufacturing cost",
  freight_pct: "Freight",
  tacos_points: "Ad spend (TACoS)",
  duty_points: "Duty rate",
  return_points: "Return rate",
};

/** How a driver's change reads: "−10%" for a percentage, "+5 pts" for a rate. Exact, not rounded. */
export function driverChange(driver: string, delta: string): string {
  const value = rateToPercent(delta);
  const label = `${value.replace("-", "")}${driver.endsWith("_points") ? " pts" : "%"}`;
  return value.startsWith("-") ? `\u2212${label}` : /[1-9]/.test(value) ? `+${label}` : label;
}

/** What a break-even point means in words, for one driver. Figures are the server's, unrounded. */
export function crossingText(crossing: Crossing): string {
  const { driver, level, delta } = crossing;
  const change = driverChange(driver, delta);
  const dollars = usdUnit(level);
  const rateText = `${rateToPercent(level)}%`;
  switch (driver) {
    case "price_pct":
      return `Price of ${dollars} (${change})`;
    case "manufacturing_pct":
      return `Manufacturing cost of ${dollars} a unit (${change})`;
    case "freight_pct":
      return `Freight of ${dollars} an order (${change})`;
    case "tacos_points":
      return `Ad spend of ${rateText} of sales (${change})`;
    case "duty_points":
      return `Total duty rate of ${rateText} (${change})`;
    case "return_points":
      return `Return rate of ${rateText} (${change})`;
    default:
      return `${Math.ceil(Number(level)).toLocaleString("en-US")} units a month (${change})`;
  }
}
