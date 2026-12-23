"use client";

import type { ReactNode } from "react";
import {
  DUTY_KINDS,
  type DutyKind,
  type DutyRow,
  type LabForm,
  type Problems,
  type TextField,
} from "@/lib/profit-lab";
import { tierText } from "@/lib/reference";

type Unit = "$" | "%" | "in" | "lb" | "months" | "units";
export type Spec = { name: TextField; label: string; unit?: Unit; hint?: string };

type FieldProps = {
  form: LabForm;
  issues: Problems;
  onText: (name: TextField, value: string) => void;
};

export function Field({ spec, form, issues, onText }: FieldProps & { spec: Spec }) {
  const id = `lab-${spec.name}`;
  const error = issues[spec.name];
  const money = spec.unit === "$";
  const suffix = spec.unit && !money ? spec.unit : null;
  const whole = spec.unit === "months" || spec.name === "orderQty";
  return (
    <div>
      <label htmlFor={id} className="block text-sm">
        {spec.label}
      </label>
      <div className="relative mt-1">
        {money && (
          <span className="muted pointer-events-none absolute inset-y-0 left-3 flex items-center">
            $
          </span>
        )}
        <input
          id={id}
          className="field"
          style={{
            paddingLeft: money ? "1.5rem" : undefined,
            paddingRight: suffix ? `${suffix.length * 0.55 + 1.5}rem` : undefined,
          }}
          inputMode={whole ? "numeric" : "decimal"}
          autoComplete="off"
          value={form[spec.name]}
          aria-invalid={error ? true : undefined}
          aria-describedby={error ? `${id}-error` : spec.hint ? `${id}-hint` : undefined}
          onChange={(event) => onText(spec.name, event.target.value)}
        />
        {suffix && (
          <span className="muted pointer-events-none absolute inset-y-0 right-3 flex items-center text-sm">
            {suffix}
          </span>
        )}
      </div>
      {error ? (
        <p id={`${id}-error`} className="mt-0.5 text-sm" style={{ color: "var(--critical)" }}>
          {error}
        </p>
      ) : (
        spec.hint && (
          <p id={`${id}-hint`} className="muted mt-0.5 text-sm">
            {spec.hint}
          </p>
        )
      )}
    </div>
  );
}

export function Fields({ specs, ...rest }: FieldProps & { specs: Spec[] }) {
  return (
    <div className="grid grid-cols-2 gap-3">
      {specs.map((spec) => (
        <Field key={spec.name} spec={spec} {...rest} />
      ))}
    </div>
  );
}

function Section({
  title,
  note,
  open = true,
  children,
}: {
  title: string;
  note?: string;
  open?: boolean;
  children: ReactNode;
}) {
  return (
    <details className="panel" open={open}>
      <summary className="cursor-pointer font-semibold">{title}</summary>
      <div className="mt-3 space-y-3">
        {note && <p className="muted text-sm">{note}</p>}
        {children}
      </div>
    </details>
  );
}

function Duties({
  rows,
  error,
  onChange,
}: {
  rows: DutyRow[];
  error?: string;
  onChange: (rows: DutyRow[]) => void;
}) {
  const update = (index: number, patch: Partial<DutyRow>) =>
    onChange(rows.map((row, i) => (i === index ? { ...row, ...patch } : row)));
  return (
    <fieldset className="space-y-2">
      <legend className="text-sm">Duty rates on the dutiable value</legend>
      {rows.map((row, index) => (
        <div key={index} className="flex flex-wrap items-end gap-2">
          <label className="min-w-40 flex-1 text-sm">
            <span className="sr-only">Duty {index + 1} type</span>
            <select
              className="field"
              value={row.kind}
              onChange={(event) => {
                const kind = event.target.value as DutyKind;
                // The label follows the type until it has been edited by hand.
                const untouched = !row.label || row.label === DUTY_KINDS[row.kind];
                update(index, { kind, label: untouched ? DUTY_KINDS[kind] : row.label });
              }}
            >
              {Object.entries(DUTY_KINDS).map(([kind, label]) => (
                <option key={kind} value={kind}>
                  {label}
                </option>
              ))}
            </select>
          </label>
          <label className="relative w-28 text-sm">
            <span className="sr-only">Duty {index + 1} rate, percent</span>
            <input
              className="field"
              style={{ paddingRight: "2rem" }}
              inputMode="decimal"
              autoComplete="off"
              value={row.percent}
              aria-invalid={error ? true : undefined}
              onChange={(event) => update(index, { percent: event.target.value })}
            />
            <span className="muted pointer-events-none absolute inset-y-0 right-3 flex items-center">
              %
            </span>
          </label>
          <button
            type="button"
            className="btn btn-small"
            aria-label={`Remove duty ${index + 1}`}
            disabled={rows.length === 1}
            onClick={() => onChange(rows.filter((_, i) => i !== index))}
          >
            Remove
          </button>
        </div>
      ))}
      {error && (
        <p className="text-sm" style={{ color: "var(--critical)" }}>
          {error}
        </p>
      )}
      <button
        type="button"
        className="btn btn-small"
        disabled={rows.length >= 12}
        onClick={() => onChange([...rows, { kind: "other", label: DUTY_KINDS.other, percent: "" }])}
      >
        Add another duty
      </button>
    </fieldset>
  );
}

type Props = FieldProps & {
  onChange: (patch: Partial<LabForm>) => void;
  /** The fee lookup, shown inside the Amazon fees section. */
  lookup: ReactNode;
  /** The tariff lookup, shown inside the duty section for roles that may run lookups. */
  dutyLookup?: ReactNode;
};

export function LabInputs({ form, issues, onText, onChange, lookup, dutyLookup }: Props) {
  const fields = (specs: Spec[]) => (
    <Fields specs={specs} form={form} issues={issues} onText={onText} />
  );
  const fba = form.fulfilment === "FBA";

  return (
    <div className="space-y-4">
      <Section title="Product and price">
        <label className="block text-sm">
          Product name
          <input
            className="field mt-1"
            maxLength={120}
            value={form.product}
            onChange={(event) => onText("product", event.target.value)}
          />
        </label>
        <label className="block text-sm">
          Fulfilment
          <select
            className="field mt-1"
            value={form.fulfilment}
            onChange={(event) => onChange({ fulfilment: event.target.value as "FBA" | "FBM" })}
          >
            <option value="FBA">Fulfilled by Amazon (FBA)</option>
            <option value="FBM">Fulfilled by you (FBM)</option>
          </select>
        </label>
        {fields([
          { name: "price", label: "Selling price", unit: "$" },
          { name: "orderQty", label: "First order quantity", unit: "units" },
        ])}
      </Section>

      <Section title="Product cost per unit">
        {fields([
          { name: "manufacturing", label: "Manufacturing", unit: "$" },
          { name: "packaging", label: "Packaging", unit: "$" },
          { name: "prep", label: "Prep and labelling", unit: "$" },
          { name: "otherVariable", label: "Other cost per unit", unit: "$" },
        ])}
      </Section>

      <Section title="Shipping, per order" note="Totals for the whole order. They are spread across its units.">
        {fields([
          { name: "freight", label: "Freight and insurance", unit: "$" },
          { name: "brokerage", label: "Customs broker", unit: "$" },
          { name: "inspection", label: "Inspection", unit: "$" },
          { name: "drayage", label: "Trucking to the warehouse", unit: "$" },
          { name: "shipmentOther", label: "Other order costs", unit: "$" },
        ])}
      </Section>

      <Section
        title="Duty and customs fees"
        note="Enter the rates for your product's tariff code and origin. Stacked duties are added together."
      >
        {dutyLookup}
        <Duties rows={form.duties} error={issues.duties} onChange={(duties) => onChange({ duties })} />
        {fields([
          { name: "dutySpecific", label: "Specific duty per unit", unit: "$" },
          { name: "mpf", label: "Merchandise processing fee", unit: "$", hint: "For the whole order" },
          { name: "hmf", label: "Harbor maintenance fee", unit: "$", hint: "Ocean freight only" },
        ])}
      </Section>

      <Section title="Amazon fees">
        {lookup}
        {form.referralTiers.length > 0 ? (
          <div className="text-sm">
            <p>
              Referral fee: {tierText(form.referralTiers, form.referralBasis)}
              <span className="muted"> · from the fee table</span>
            </p>
            <button
              type="button"
              className="btn btn-small mt-1"
              onClick={() => onChange({ referralTiers: [], feeSource: "user_assumption" })}
            >
              Enter a flat rate instead
            </button>
          </div>
        ) : (
          fields([{ name: "referralPercent", label: "Referral fee", unit: "%" }])
        )}
        {fields(
          fba
            ? [
                { name: "referralMin", label: "Minimum referral fee", unit: "$" },
                { name: "fulfilmentFee", label: "FBA fulfilment fee", unit: "$" },
                { name: "storagePerUnit", label: "Storage per unit sold", unit: "$" },
                { name: "inboundPerUnit", label: "Inbound placement per unit", unit: "$" },
                { name: "otherPerUnit", label: "Other fees per unit", unit: "$" },
              ]
            : [
                { name: "referralMin", label: "Minimum referral fee", unit: "$" },
                { name: "fbmPickPack", label: "Pick and pack", unit: "$" },
                { name: "fbmShipping", label: "Shipping to the customer", unit: "$" },
                { name: "fbmStorage", label: "Storage per unit sold", unit: "$" },
                { name: "otherPerUnit", label: "Other fees per unit", unit: "$" },
              ],
        )}
      </Section>

      <Section title="Returns and advertising">
        {fields([
          { name: "returnPercent", label: "Return rate", unit: "%" },
          { name: "resellablePercent", label: "Returns you can resell", unit: "%" },
          { name: "returnFee", label: "Fee per return", unit: "$" },
          {
            name: "tacosPercent",
            label: "Ad spend",
            unit: "%",
            hint: "Share of all sales (TACoS)",
          },
        ])}
      </Section>

      <Section
        title="Sales and fixed costs"
        note="Monthly sales turn on monthly profit, the cash timeline and the capital check."
      >
        {fields([
          { name: "unitsPerMonth", label: "Units sold a month", unit: "units" },
          { name: "fixedMonthly", label: "Fixed costs a month", unit: "$" },
          {
            name: "launchFixed",
            label: "One-off launch costs",
            unit: "$",
            hint: "Photos, samples, tooling",
          },
        ])}
      </Section>

      <Section title="Cash timing" open={false} note="When money leaves and when Amazon pays you.">
        {fields([
          { name: "horizon", label: "Months to plan", unit: "months" },
          { name: "depositPercent", label: "Supplier deposit", unit: "%" },
          { name: "productionMonths", label: "Production time", unit: "months" },
          { name: "transitMonths", label: "Shipping time", unit: "months" },
          { name: "checkinMonths", label: "Amazon check-in time", unit: "months" },
          { name: "payoutDelay", label: "Wait for Amazon payout", unit: "months" },
          { name: "availableCapital", label: "Cash you can commit", unit: "$" },
          {
            name: "contingencyPercent",
            label: "Reserve kept back",
            unit: "%",
            hint: "Not available to spend",
          },
        ])}
        <label className="flex items-center gap-2 text-sm">
          <input
            type="checkbox"
            checked={form.reorder}
            onChange={(event) => onChange({ reorder: event.target.checked })}
          />
          Reorder automatically before stock runs out
        </label>
        {form.reorder &&
          fields([{ name: "safetyStock", label: "Safety stock", unit: "units" }])}
      </Section>
    </div>
  );
}
