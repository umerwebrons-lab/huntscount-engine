"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import { useWorkspace } from "@/components/shell";
import { ApiError, api } from "@/lib/client";
import { defaultsText } from "@/lib/opportunities";
import { kindsText } from "@/lib/rules";
import { useRuleSet } from "@/lib/use-rule-set";
import {
  BLANK_MISSION,
  DEPTHS,
  RISKS,
  duration,
  missionBody,
  missionProblems,
  range,
  type Estimate,
  type Mission,
  type MissionForm,
} from "@/lib/research";

type Problems = ReturnType<typeof missionProblems>;

function Field({
  label,
  hint,
  name,
  form,
  problems,
  show,
  onChange,
  inputMode,
  suffix,
}: {
  label: string;
  hint?: string;
  name:
    | "name"
    | "capital"
    | "margin"
    | "priceMin"
    | "priceMax"
    | "maxCalls"
    | "maxMinutes"
    | "adsShare"
    | "returnRate"
    | "firstOrderUnits"
    | "landedShare";
  form: MissionForm;
  problems: Problems;
  show: boolean;
  onChange: (name: keyof MissionForm, value: string) => void;
  inputMode?: "decimal" | "numeric";
  suffix?: string;
}) {
  const problem = show ? problems[name] : undefined;
  const describedBy = [hint && `${name}-hint`, problem && `${name}-problem`].filter(Boolean).join(" ");
  return (
    <div className="flex flex-col justify-end">
      <label htmlFor={`mission-${name}`}>{label}</label>
      <div className="mt-1 flex items-center gap-2">
        <input
          id={`mission-${name}`}
          className="field"
          value={form[name]}
          inputMode={inputMode}
          autoComplete="off"
          aria-invalid={problem ? true : undefined}
          aria-describedby={describedBy || undefined}
          onChange={(e) => onChange(name, e.target.value)}
        />
        {suffix && <span className="muted">{suffix}</span>}
      </div>
      {hint && (
        <p id={`${name}-hint`} className="muted mt-1 text-sm">
          {hint}
        </p>
      )}
      {problem && (
        <p id={`${name}-problem`} className="mt-1 text-sm" style={{ color: "var(--critical)" }}>
          {problem}
        </p>
      )}
    </div>
  );
}

function Categories({
  legend,
  hint,
  all,
  chosen,
  blocked,
  onToggle,
}: {
  legend: string;
  hint: string;
  all: string[];
  chosen: string[];
  blocked: string[];
  onToggle: (name: string) => void;
}) {
  return (
    <fieldset>
      <legend className="font-medium">{legend}</legend>
      <p className="muted text-sm">{hint}</p>
      <div className="mt-2 flex max-h-44 flex-col gap-1 overflow-y-auto">
        {all.map((name) => (
          <label key={name} className="flex items-center gap-2">
            <input
              type="checkbox"
              checked={chosen.includes(name)}
              disabled={blocked.includes(name)}
              onChange={() => onToggle(name)}
            />
            <span className={blocked.includes(name) ? "muted" : undefined}>{name}</span>
          </label>
        ))}
      </div>
    </fieldset>
  );
}

function EstimatePanel({ estimate, failure }: { estimate: Estimate | null; failure: string }) {
  if (failure)
    return (
      <p role="alert" style={{ color: "var(--critical)" }}>
        {failure}
      </p>
    );
  if (!estimate)
    return (
      <p className="muted">
        Fill in the capital and the target margin to see what this mission would do.
      </p>
    );
  const rejected = Object.entries(estimate.rejected);
  return (
    <div className="space-y-4">
      {estimate.blockers.map((blocker) => (
        <p key={blocker} role="alert" className="rounded border p-3" style={{ borderColor: "var(--critical)" }}>
          <span aria-hidden="true">✕ </span>
          {blocker}{" "}
          <Link href="/products/import" className="underline">
            Import a file
          </Link>
        </p>
      ))}
      <p>
        <strong>
          {estimate.candidates_now} of {estimate.catalog_total}
        </strong>{" "}
        product{estimate.catalog_total === 1 ? "" : "s"} in your catalog fit{estimate.candidates_now === 1 ? "s" : ""}{" "}
        the categories and price band today.
      </p>
      {rejected.length > 0 && (
        <table className="numbers w-full text-sm">
          <caption className="muted text-left text-sm">Left out, and why</caption>
          <tbody>
            {rejected.map(([reason, count]) => (
              <tr key={reason}>
                <th scope="row">{estimate.reasons[reason] ?? reason}</th>
                <td>{count}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      <div>
        <h3 className="font-medium">What it will do</h3>
        <ol className="mt-1 list-decimal space-y-1 pl-5 text-sm">
          {estimate.stages.map((stage) => (
            <li key={stage.title}>
              <strong>{stage.title}.</strong> {stage.detail}
            </li>
          ))}
        </ol>
      </div>
      <dl className="grid grid-cols-2 gap-x-4 gap-y-2 text-sm">
        <div>
          <dt className="muted">Steps</dt>
          <dd>{range(estimate.steps.low, estimate.steps.high)}</dd>
        </div>
        <div>
          <dt className="muted">Calls to data sources</dt>
          <dd>{range(estimate.provider_calls.low, estimate.provider_calls.high)}</dd>
        </div>
        <div>
          <dt className="muted">Time, roughly</dt>
          <dd>{range(estimate.seconds.low, estimate.seconds.high, duration)}</dd>
        </div>
        <div>
          <dt className="muted">Cost</dt>
          <dd>${estimate.cost_usd}</dd>
        </div>
      </dl>
      <p className="muted text-sm">
        Nothing in a mission is charged for. The time is an estimate; calls to your Amazon account
        are paced, which is what makes a larger run slower.
      </p>
      {estimate.notes.map((note) => (
        <p key={note} className="text-sm">
          <span aria-hidden="true">! </span>
          {note}
        </p>
      ))}
      {estimate.ranking?.blocked_by.map((stop) => (
        <p key={stop} className="text-sm">
          <span aria-hidden="true">! </span>
          Nothing can be ranked yet. {stop}
          {stop.includes("Reference data") && (
            <>
              {" "}
              <Link href="/reference-data" className="underline">
                Open Reference data
              </Link>
            </>
          )}
        </p>
      ))}
      {estimate.ranking?.blocked_kinds && estimate.ranking.blocked_kinds.length > 0 && (
        <p className="text-sm">
          <span aria-hidden="true">! </span>
          {estimate.ranking.counts.blocked} of the products that fit would be blocked, being of a
          regulated kind the mission does not allow: {kindsText(estimate.ranking.blocked_kinds)}.
          Tick a kind under “Regulated kinds of product to allow” to rank its products.
        </p>
      )}
      {estimate.ranking && estimate.ranking.defaults.length > 0 && (
        <p className="muted text-sm">
          Defaults will be used for {defaultsText(estimate.ranking.defaults)}. Your own figures
          go under Your plan.
        </p>
      )}
      {estimate.ranking && !estimate.ranking.calibrated && (
        <p className="muted text-sm">
          Scores use the profile {estimate.ranking.profile}. Its weights are judgement: they have
          not been checked against what products went on to earn.
        </p>
      )}
    </div>
  );
}

export default function NewMission() {
  const { org, role } = useWorkspace();
  const orgId = org.id;
  const router = useRouter();
  const [form, setForm] = useState<MissionForm>(BLANK_MISSION);
  const [categories, setCategories] = useState<string[]>([]);
  const gated = (useRuleSet(orgId)?.rules ?? []).filter((rule) => rule.gate);
  const [tried, setTried] = useState(false);
  const [estimate, setEstimate] = useState<Estimate | null>(null);
  const [estimateFailure, setEstimateFailure] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  // One key for this visit to the form, so a second press of the button starts nothing new.
  const key = useRef("");

  const problems = useMemo(() => missionProblems(form), [form]);
  const valid = Object.keys(problems).length === 0;
  const body = useMemo(() => (valid ? JSON.stringify(missionBody(form)) : ""), [form, valid]);

  useEffect(() => {
    api<{ categories: string[] }>("products?limit=1", { orgId }).then(
      (page) => setCategories(page.categories),
      () => setCategories([]),
    );
  }, [orgId]);

  useEffect(() => {
    if (!body || role === "viewer") return;
    let current = true;
    const timer = setTimeout(() => {
      api<Estimate>("missions/estimate", { method: "POST", orgId, body: JSON.parse(body) }).then(
        (found) => {
          if (!current) return;
          setEstimate(found);
          setEstimateFailure("");
        },
        (e: unknown) => {
          if (current) setEstimateFailure(e instanceof ApiError ? e.message : "The estimate failed.");
        },
      );
    }, 400);
    return () => {
      current = false;
      clearTimeout(timer);
    };
  }, [body, orgId, role]);

  function change(name: keyof MissionForm, value: string) {
    setForm((current) => ({ ...current, [name]: value }));
  }

  function toggle(field: "include" | "exclude" | "allow", name: string) {
    setForm((current) => {
      const has = current[field].includes(name);
      return { ...current, [field]: has ? current[field].filter((n) => n !== name) : [...current[field], name] };
    });
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setTried(true);
    if (!valid) return;
    setBusy(true);
    setError("");
    key.current ||= crypto.randomUUID();
    try {
      const response = await fetch("/api/proxy/missions", {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-Org-Id": orgId, "Idempotency-Key": key.current },
        body,
      });
      const data = await response.json().catch(() => ({}));
      if (!response.ok) throw new ApiError(response.status, data.detail ?? "Request failed.", data.request_id);
      router.push(`/research/runs/${(data as Mission).runs[0].id}`);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Starting the mission failed.");
      setBusy(false);
    }
  }

  if (role === "viewer") {
    return (
      <div className="max-w-2xl space-y-3">
        <h1 className="text-2xl font-semibold">New mission</h1>
        <p className="panel">Your role can follow missions but not start them.</p>
      </div>
    );
  }

  const shown = valid ? estimate : null;
  const blocked = (shown?.blockers.length ?? 0) > 0;
  return (
    <div className="max-w-6xl space-y-5">
      <div>
        <p className="text-sm">
          <Link href="/research" className="underline">
            Research missions
          </Link>
        </p>
        <h1 className="text-2xl font-semibold">New mission</h1>
        <p className="muted max-w-3xl">
          Say what you can commit and what you are looking for. The mission stays inside these
          constraints; a change to them is only made if you approve it.
        </p>
      </div>
      <div className="grid gap-5 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
        <form onSubmit={submit} className="panel space-y-5" noValidate>
          <Field label="Mission name" name="name" form={form} problems={problems} show={tried} onChange={change} />
          <div className="grid gap-4 sm:grid-cols-2">
            <Field
              label="Capital available (USD)"
              name="capital"
              hint="What you can commit to a first order and launch."
              inputMode="decimal"
              form={form}
              problems={problems}
              show={tried}
              onChange={change}
            />
            <Field
              label="Target margin after ads"
              name="margin"
              hint="Profit left from each sale after fees and advertising."
              inputMode="decimal"
              suffix="%"
              form={form}
              problems={problems}
              show={tried}
              onChange={change}
            />
            <Field
              label="Lowest price (USD)"
              name="priceMin"
              hint="Optional."
              inputMode="decimal"
              form={form}
              problems={problems}
              show={tried}
              onChange={change}
            />
            <Field
              label="Highest price (USD)"
              name="priceMax"
              hint="Optional."
              inputMode="decimal"
              form={form}
              problems={problems}
              show={tried}
              onChange={change}
            />
          </div>
          <p className="muted text-sm">
            Capital and the margin target decide the most each product may cost you to land. They
            do not change which products pass the screen.
          </p>

          <fieldset>
            <legend className="font-medium">Your plan</legend>
            <p className="muted text-sm">
              Used to work out what each product may cost. Leave a field empty and a default is
              used and named in every result.
            </p>
            <div className="mt-2 grid gap-4 sm:grid-cols-2">
              <Field
                label="Advertising, as a share of sales"
                name="adsShare"
                hint="Empty: 12%."
                inputMode="decimal"
                suffix="%"
                form={form}
                problems={problems}
                show={tried}
                onChange={change}
              />
              <Field
                label="Units returned"
                name="returnRate"
                hint="Empty: 5%."
                inputMode="decimal"
                suffix="%"
                form={form}
                problems={problems}
                show={tried}
                onChange={change}
              />
              <Field
                label="Units in a first order"
                name="firstOrderUnits"
                hint="Empty: 500. Your capital has to pay for them."
                inputMode="numeric"
                form={form}
                problems={problems}
                show={tried}
                onChange={change}
              />
              <Field
                label="Your guess at the landed cost"
                name="landedShare"
                hint="Optional, as a share of the price. Shown beside the limit; it never changes a score."
                inputMode="decimal"
                suffix="%"
                form={form}
                problems={problems}
                show={tried}
                onChange={change}
              />
            </div>
          </fieldset>

          <fieldset>
            <legend className="font-medium">How much thin evidence should cost a result</legend>
            <div className="mt-2 space-y-2">
              {RISKS.map((risk) => (
                <label key={risk.key} className="flex items-start gap-2">
                  <input
                    type="radio"
                    name="risk"
                    className="mt-1"
                    checked={form.risk === risk.key}
                    onChange={() => change("risk", risk.key)}
                  />
                  <span>
                    <span className="font-medium">{risk.label}</span>
                    <span className="muted block text-sm">{risk.detail}</span>
                  </span>
                </label>
              ))}
            </div>
          </fieldset>

          {gated.length > 0 && (
            <fieldset>
              <legend className="font-medium">Regulated kinds of product to allow</legend>
              <p className="muted text-sm">
                A product that looks like one of these is shown as blocked and is not ranked,
                unless its kind is ticked here. Each needs something a regulator asks for, and
                that is not in the sums.{" "}
                <Link href="/product-rules" className="underline">
                  What each rule covers
                </Link>
              </p>
              <div className="mt-2 grid gap-1 sm:grid-cols-2">
                {gated.map((rule) => (
                  <label key={rule.key} className="flex items-start gap-2">
                    <input
                      type="checkbox"
                      className="mt-1"
                      checked={form.allow.includes(rule.key)}
                      onChange={() => toggle("allow", rule.key)}
                    />
                    <span>{rule.label}</span>
                  </label>
                ))}
              </div>
            </fieldset>
          )}

          {categories.length > 0 ? (
            <div className="grid gap-4 sm:grid-cols-2">
              <Categories
                legend="Only these categories"
                hint="Leave all unticked to allow any category."
                all={categories}
                chosen={form.include}
                blocked={[]}
                onToggle={(name) => toggle("include", name)}
              />
              <Categories
                legend="Never these categories"
                hint="A category chosen on the left cannot also be left out."
                all={categories}
                chosen={form.exclude.filter((name) => !form.include.includes(name))}
                blocked={form.include}
                onToggle={(name) => toggle("exclude", name)}
              />
            </div>
          ) : (
            <p className="muted text-sm">
              No product in your catalog has a category yet, so there is none to choose from.
            </p>
          )}

          <fieldset>
            <legend className="font-medium">Depth</legend>
            <div className="mt-2 space-y-2">
              {DEPTHS.map((depth) => (
                <label key={depth.key} className="flex items-start gap-2">
                  <input
                    type="radio"
                    name="depth"
                    className="mt-1"
                    checked={form.depth === depth.key}
                    onChange={() => change("depth", depth.key)}
                  />
                  <span>
                    <span className="font-medium">{depth.label}</span>
                    <span className="muted block text-sm">{depth.detail}</span>
                  </span>
                </label>
              ))}
            </div>
          </fieldset>

          <div className="flex flex-col">
            <label htmlFor="mission-keywords">Search words for Amazon&apos;s catalog</label>
            <textarea
              id="mission-keywords"
              className="field mt-1"
              rows={3}
              value={form.keywords}
              aria-invalid={tried && problems.keywords ? true : undefined}
              aria-describedby="keywords-hint"
              onChange={(e) => change("keywords", e.target.value)}
            />
            <p id="keywords-hint" className="muted mt-1 text-sm">
              Optional. One set of words on each line, at most 5. Used only when your Amazon
              account is connected under Data sources and the depth is standard or deep.
            </p>
            {tried && problems.keywords && (
              <p className="mt-1 text-sm" style={{ color: "var(--critical)" }}>
                {problems.keywords}
              </p>
            )}
          </div>

          <details>
            <summary className="cursor-pointer font-medium">Limits</summary>
            <div className="mt-3 grid gap-4 sm:grid-cols-2">
              <Field
                label="Most calls to data sources"
                name="maxCalls"
                hint="Empty: the limit that comes with the depth."
                inputMode="numeric"
                form={form}
                problems={problems}
                show={tried}
                onChange={change}
              />
              <Field
                label="Most working time (minutes)"
                name="maxMinutes"
                hint="Empty: the limit that comes with the depth."
                inputMode="numeric"
                form={form}
                problems={problems}
                show={tried}
                onChange={change}
              />
            </div>
          </details>

          {tried && !valid && (
            <p role="alert" style={{ color: "var(--critical)" }}>
              Some fields need attention before the mission can start.
            </p>
          )}
          {error && (
            <p role="alert" style={{ color: "var(--critical)" }}>
              {error}
            </p>
          )}
          <button className="btn btn-primary" disabled={busy || blocked}>
            {busy ? "Starting…" : "Start mission"}
          </button>
        </form>

        <section className="panel h-fit space-y-3" aria-labelledby="estimate-heading" aria-live="polite">
          <h2 id="estimate-heading" className="font-semibold">
            Before you start
          </h2>
          <EstimatePanel estimate={shown} failure={valid ? estimateFailure : ""} />
        </section>
      </div>
    </div>
  );
}
