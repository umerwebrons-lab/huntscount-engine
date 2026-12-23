"use client";

import Link from "next/link";
import { useState } from "react";
import { ApiError, api } from "@/lib/client";
import { isAmount, usdUnit } from "@/lib/decimal";
import type { LabForm, Problems, TextField } from "@/lib/profit-lab";
import { STATUS_LABELS, tierText, type Fees, type Reference, type TableRef } from "@/lib/reference";
import { Fields } from "./inputs";

type Props = {
  form: LabForm;
  issues: Problems;
  orgId: string;
  reference: Reference | null;
  onText: (name: TextField, value: string) => void;
  onChange: (patch: Partial<LabForm>) => void;
};

const positive = (value: string) => isAmount(value) && Number(value) > 0;

function Source({ table }: { table: TableRef }) {
  return (
    <span className="muted">
      {" "}
      · {table.name}, version {table.version} ({STATUS_LABELS[table.status]})
    </span>
  );
}

/** Looks the Amazon fees up in this workspace's fee tables and fills them in. */
export function FeeLookup({ form, issues, orgId, reference, onText, onChange }: Props) {
  const [fees, setFees] = useState<Fees | null>(null);
  const [lookedUp, setLookedUp] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const hasTables = (reference?.tables.length ?? 0) > 0;
  const ready =
    positive(form.price) &&
    [form.lengthIn, form.widthIn, form.heightIn, form.weightLb].every(positive) &&
    isAmount(form.monthsStored);
  const signature = [
    form.price,
    form.lengthIn,
    form.widthIn,
    form.heightIn,
    form.weightLb,
    form.category,
    form.productType,
    form.monthsStored,
  ].join("|");

  async function lookUp() {
    setBusy(true);
    setError("");
    try {
      const found = await api<Fees>("finance/fees", {
        method: "POST",
        orgId,
        body: {
          package: {
            length_in: form.lengthIn.trim(),
            width_in: form.widthIn.trim(),
            height_in: form.heightIn.trim(),
            weight_lb: form.weightLb.trim(),
          },
          price: form.price.trim(),
          category: form.category || null,
          product_type: form.productType || "standard",
          months_stored: form.monthsStored.trim(),
        },
      });
      setFees(found);
      setLookedUp(signature);
      const patch: Partial<LabForm> = {};
      const used: TableRef[] = [];
      if (found.referral) {
        patch.referralTiers = found.referral.tiers;
        patch.referralBasis = found.referral.tier_basis;
        patch.referralMin = found.referral.minimum;
        patch.referralPercent = "";
        used.push(found.referral.table);
      }
      if (form.fulfilment === "FBA") {
        if (found.fulfilment) {
          patch.fulfilmentFee = found.fulfilment.fee;
          used.push(found.fulfilment.table);
        }
        if (found.storage) {
          patch.storagePerUnit = found.storage.per_unit;
          used.push(found.storage.table);
        }
      }
      if (used.length) {
        patch.feeSource = "reference_tables";
        patch.feeTableVersion = [...new Set(used.map((t) => t.version))].join(", ").slice(0, 80);
        onChange(patch);
      }
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "The lookup failed.");
    } finally {
      setBusy(false);
    }
  }

  if (reference && !hasTables) {
    return (
      <p className="muted text-sm">
        No fee tables are set up in this workspace, so enter the fees yourself below, or{" "}
        <Link href="/reference-data" className="underline">
          add fee tables under Reference data
        </Link>{" "}
        to look them up from the package size.
      </p>
    );
  }

  return (
    <fieldset className="space-y-3 rounded-md border p-3" style={{ borderColor: "var(--border)" }}>
      <legend className="px-1 text-sm font-medium">Look up from the fee tables</legend>
      <Fields
        form={form}
        issues={issues}
        onText={onText}
        specs={[
          { name: "lengthIn", label: "Length", unit: "in" },
          { name: "widthIn", label: "Width", unit: "in" },
          { name: "heightIn", label: "Height", unit: "in" },
          { name: "weightLb", label: "Weight", unit: "lb" },
          { name: "monthsStored", label: "Time in storage", unit: "months" },
        ]}
      />
      <div className="grid grid-cols-2 gap-3">
        <label className="block text-sm">
          Fee category
          <select
            className="field mt-1"
            value={form.category}
            onChange={(event) => onText("category", event.target.value)}
          >
            <option value="">Choose a category</option>
            {reference?.categories.map((c) => (
              <option key={c.key} value={c.key}>
                {c.label}
              </option>
            ))}
          </select>
        </label>
        {(reference?.product_types.length ?? 0) > 1 && (
          <label className="block text-sm">
            Product type
            <select
              className="field mt-1"
              value={form.productType}
              onChange={(event) => onText("productType", event.target.value)}
            >
              {reference?.product_types.map((type) => (
                <option key={type} value={type}>
                  {type.replaceAll("_", " ")}
                </option>
              ))}
            </select>
          </label>
        )}
      </div>
      <div className="flex flex-wrap items-center gap-3">
        <button type="button" className="btn" disabled={!ready || busy} onClick={lookUp}>
          {busy ? "Looking up…" : "Look up fees"}
        </button>
        {!ready && (
          <span className="muted text-sm">Needs the selling price, three sides and the weight.</span>
        )}
      </div>
      {error && (
        <p role="alert" className="text-sm" style={{ color: "var(--critical)" }}>
          {error}
        </p>
      )}
      {fees && (
        <div role="status" className="space-y-1 text-sm">
          {lookedUp !== signature && (
            <p className="font-medium">
              The price or package changed since this lookup. Look the fees up again.
            </p>
          )}
          {fees.fulfilment ? (
            <p>
              Fulfilment {usdUnit(fees.fulfilment.fee)}: {fees.fulfilment.size_tier_label},
              shipping weight {Number(fees.fulfilment.shipping_weight_lb)} lb
              <Source table={fees.fulfilment.table} />
            </p>
          ) : (
            <p className="muted">Fulfilment fee not found. {fees.fulfilment_unavailable}</p>
          )}
          {fees.referral ? (
            <p>
              Referral {usdUnit(fees.referral.fee)} at this price: {fees.referral.category_label},{" "}
              {tierText(fees.referral.tiers, fees.referral.tier_basis)}
              <Source table={fees.referral.table} />
            </p>
          ) : (
            <p className="muted">Referral fee not found. {fees.referral_unavailable}</p>
          )}
          {fees.storage ? (
            <p>
              Storage {usdUnit(fees.storage.per_unit)} a unit for {Number(fees.storage.months_stored)}{" "}
              month{Number(fees.storage.months_stored) === 1 ? "" : "s"}
              <Source table={fees.storage.table} />
            </p>
          ) : (
            <p className="muted">Storage fee not found. {fees.storage_unavailable}</p>
          )}
          {form.fulfilment === "FBM" && (
            <p className="muted">
              You fulfil orders yourself, so only the referral fee was filled in.
            </p>
          )}
          {fees.warnings.map((warning) => (
            <p key={warning.code + warning.message} className="muted">
              {warning.message}
            </p>
          ))}
        </div>
      )}
    </fieldset>
  );
}
