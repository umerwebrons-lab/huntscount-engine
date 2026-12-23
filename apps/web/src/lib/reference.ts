import { rateToPercent, usd } from "./decimal";
import type { TierRow, Warning } from "./profit-lab";

export type TableKind = "fba_fulfilment" | "referral" | "storage" | "tariff_set";
export type TableStatus = "draft" | "verified" | "retired";

export type TableRef = {
  id: string;
  kind: TableKind;
  name: string;
  version: string;
  status: TableStatus;
  effective_from: string;
  effective_to: string | null;
  source_url: string;
  verified_at: string | null;
};
export type TableRow = TableRef & { marketplace: string; note: string; created_at: string };
export type TableDetail = TableRow & { data: Record<string, unknown> };
export type Template = {
  slug: string;
  kind: TableKind;
  name: string;
  version: string;
  effective_from: string;
  effective_to: string | null;
  source_url: string;
  note: string;
};

export type Reference = {
  as_of: string;
  categories: { key: string; label: string }[];
  product_types: string[];
  tables: TableRef[];
  templates_available: number;
  warnings: Warning[];
};

export type Fees = {
  as_of: string;
  fulfilment: {
    fee: string;
    size_tier_label: string;
    shipping_weight_lb: string;
    dimensional_weight_lb: string;
    data_class: string;
    table: TableRef;
  } | null;
  fulfilment_unavailable: string | null;
  referral: {
    fee: string;
    category_label: string;
    tiers: TierRow[];
    tier_basis: "whole" | "portion";
    minimum: string;
    data_class: string;
    table: TableRef;
  } | null;
  referral_unavailable: string | null;
  storage: {
    per_unit: string;
    cubic_feet: string;
    months_stored: string;
    data_class: string;
    table: TableRef;
  } | null;
  storage_unavailable: string | null;
  warnings: Warning[];
};

export const KIND_LABELS: Record<TableKind, string> = {
  fba_fulfilment: "FBA fulfilment fees",
  referral: "Referral fees",
  storage: "Storage fees",
  tariff_set: "Customs fees and tariff programmes",
};

export const STATUS_LABELS: Record<TableStatus, string> = {
  draft: "Draft, not confirmed",
  verified: "Confirmed",
  retired: "Retired",
};

/** "From 15 Jan 2027" or "15 Oct 2026 to 14 Jan 2027". Dates are calendar dates, not instants. */
export function period(from: string, to: string | null): string {
  const show = (iso: string) =>
    new Date(`${iso}T00:00:00Z`).toLocaleDateString("en-GB", {
      day: "numeric",
      month: "short",
      year: "numeric",
      timeZone: "UTC",
    });
  return to ? `${show(from)} to ${show(to)}` : `From ${show(from)}`;
}

/** A referral rule in words: "15%" or "8% up to $15.00, then 15%". */
export function tierText(tiers: TierRow[], basis: "whole" | "portion"): string {
  if (tiers.length === 0) return "";
  const rate = (tier: TierRow) => rateToPercent(tier.rate) + "%";
  if (tiers.length === 1) return rate(tiers[0]);
  const parts = tiers.map((tier) =>
    tier.up_to === null ? `then ${rate(tier)}` : `${rate(tier)} up to ${usd(tier.up_to)}`,
  );
  const how =
    basis === "portion" ? "each rate on its part of the price" : "one rate on the whole price";
  return `${parts.join(", ")} (${how})`;
}
