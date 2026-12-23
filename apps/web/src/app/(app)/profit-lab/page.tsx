"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { FeeLookup } from "@/components/profit-lab/fee-lookup";
import { LabInputs } from "@/components/profit-lab/inputs";
import { LabResults, type Results } from "@/components/profit-lab/results";
import { useWorkspace } from "@/components/shell";
import { TariffLookup } from "@/components/sources/tariff-lookup";
import { Empty, ErrorState, Loading } from "@/components/states";
import { ApiError, api } from "@/lib/client";
import { percent, usd } from "@/lib/decimal";
import { withAddedDuty, withBaseDuty } from "@/lib/sources";
import {
  EMPTY,
  EXAMPLE,
  EXAMPLE_NAME,
  fromSavedState,
  isBlank,
  problems,
  toCalcInput,
  toCashflow,
  toSavedState,
  type CashflowOut,
  type Cases,
  type LabForm,
  type RiskOut,
  type SavedState,
  type Sensitivity,
  type TextField,
  type UnitOut,
} from "@/lib/profit-lab";
import type { Reference } from "@/lib/reference";

type Saved = {
  id: string;
  name: string;
  price: string;
  contribution_after_ad: string;
  margin_after_ad: string;
  updated_at: string;
};
type SavedDetail = Saved & { state: SavedState | null; state_error: string | null };

function restore(key: string): LabForm {
  try {
    const stored = JSON.parse(localStorage.getItem(key) ?? "null");
    return stored && typeof stored === "object" ? { ...EMPTY, ...stored } : EMPTY;
  } catch {
    return EMPTY;
  }
}

export default function ProfitLab() {
  const { org, role } = useWorkspace();
  const orgId = org.id;
  const canSave = role !== "viewer";
  const storageKey = `hs-lab-${orgId}`;

  const [form, setForm] = useState<LabForm>(() => restore(storageKey));
  const [results, setResults] = useState<(Results & { key: string }) | null>(null);
  const [failure, setFailure] = useState<ApiError | null>(null);
  const [risk, setRisk] = useState<{ key: string; value: RiskOut } | null>(null);
  const [riskBusy, setRiskBusy] = useState(false);
  const [riskError, setRiskError] = useState("");
  const [reference, setReference] = useState<Reference | null>(null);
  const [saved, setSaved] = useState<Saved[]>([]);
  const [current, setCurrent] = useState<{ id: string; name: string } | null>(null);
  const [name, setName] = useState("");
  const [notice, setNotice] = useState("");
  const [saveError, setSaveError] = useState("");

  const issues = useMemo(() => problems(form), [form]);
  const blank = isBlank(form);
  // One string identifies the inputs a result belongs to, so a stale result is never shown as current.
  const requestKey = useMemo(() => {
    if (Object.keys(issues).length) return "";
    return JSON.stringify({ calc: toCalcInput(form), flow: toCashflow(form) });
  }, [form, issues]);

  useEffect(() => {
    localStorage.setItem(storageKey, JSON.stringify(form));
  }, [form, storageKey]);

  const loadSaved = useCallback(
    () => api<Saved[]>("scenarios", { orgId }).then(setSaved, () => setSaved([])),
    [orgId],
  );

  useEffect(() => {
    void loadSaved();
    api<Reference>("finance/reference", { orgId }).then(setReference, () => setReference(null));
  }, [loadSaved, orgId]);

  useEffect(() => {
    if (!requestKey) return;
    let cancelled = false;
    const timer = setTimeout(async () => {
      const { calc, flow } = JSON.parse(requestKey);
      const post = <T,>(path: string, body: unknown) => api<T>(path, { method: "POST", body, orgId });
      try {
        const [cases, sensitivity, cashflow] = await Promise.all([
          post<Cases<UnitOut>>("finance/scenarios", { input: calc }),
          post<Sensitivity>("finance/sensitivity", { input: calc }),
          flow ? post<CashflowOut>("finance/cashflow", { flow: { ...flow, calc } }) : null,
        ]);
        if (cancelled) return;
        setResults({ cases, sensitivity, cashflow, key: requestKey });
        setFailure(null);
      } catch (e) {
        if (!cancelled) setFailure(e as ApiError);
      }
    }, 250);
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [requestKey, orgId]);

  const change = useCallback((patch: Partial<LabForm>) => {
    setForm((previous) => ({ ...previous, ...patch }));
    setNotice("");
  }, []);
  const changeText = useCallback(
    (field: TextField, value: string) => change({ [field]: value } as Partial<LabForm>),
    [change],
  );

  function replace(next: LabForm, opened: { id: string; name: string } | null) {
    setForm(next);
    setCurrent(opened);
    setName(opened?.name ?? "");
    setNotice("");
    setSaveError("");
  }

  async function runRisk() {
    if (!requestKey) return;
    const { calc, flow } = JSON.parse(requestKey);
    setRiskBusy(true);
    setRiskError("");
    try {
      const value = await api<RiskOut>("finance/risk", {
        method: "POST",
        orgId,
        body: { calc, iterations: 2000, seed: 1, ...(flow ? { cashflow: { ...flow, calc } } : {}) },
      });
      setRisk({ key: requestKey, value });
    } catch (e) {
      setRiskError(e instanceof ApiError ? e.message : "The simulation failed.");
    } finally {
      setRiskBusy(false);
    }
  }

  async function save(asNew: boolean) {
    setSaveError("");
    setNotice("");
    const body = { name: name.trim(), state: toSavedState(form) };
    try {
      const updating = current && !asNew;
      const stored = await api<Saved>(updating ? `scenarios/${current.id}` : "scenarios", {
        method: updating ? "PUT" : "POST",
        orgId,
        body,
      });
      setCurrent({ id: stored.id, name: stored.name });
      setNotice(`Saved “${stored.name}”.`);
      await loadSaved();
    } catch (e) {
      setSaveError(e instanceof ApiError ? e.message : "Saving failed.");
    }
  }

  async function open(id: string) {
    setSaveError("");
    try {
      const detail = await api<SavedDetail>(`scenarios/${id}`, { orgId });
      if (!detail.state) {
        setSaveError(detail.state_error ?? "This scenario cannot be reopened.");
        return;
      }
      replace(fromSavedState(detail.state), { id: detail.id, name: detail.name });
      window.scrollTo({ top: 0 });
    } catch (e) {
      setSaveError(e instanceof ApiError ? e.message : "Opening failed.");
    }
  }

  async function remove(item: Saved) {
    if (!confirm(`Delete the saved scenario “${item.name}”?`)) return;
    setSaveError("");
    try {
      await api(`scenarios/${item.id}`, { method: "DELETE", orgId });
      if (current?.id === item.id) setCurrent(null);
      await loadSaved();
    } catch (e) {
      setSaveError(e instanceof ApiError ? e.message : "Deleting failed.");
    }
  }

  const invalid = !blank && requestKey === "";
  const stale = results !== null && results.key !== requestKey;
  const tableWarnings = form.feeSource === "reference_tables" ? (reference?.warnings ?? []) : [];

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold">Profit Lab</h1>
          <p className="muted">
            {current ? `Editing “${current.name}”` : "Work out what a product really earns and how much cash it needs."}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button type="button" className="btn" onClick={() => replace(EXAMPLE, null)}>
            Fill in an example
          </button>
          <button type="button" className="btn" disabled={blank && !form.product} onClick={() => replace(EMPTY, null)}>
            Clear
          </button>
        </div>
      </div>

      {form.product === EXAMPLE_NAME && (
        <p className="panel" style={{ padding: "0.75rem 1rem" }}>
          <strong>Example values.</strong> These numbers are made up to show how the screen works.
          Replace them with your own quotes before relying on any result.
        </p>
      )}

      <div className="grid grid-cols-[minmax(0,1fr)] items-start gap-5 xl:grid-cols-[minmax(21rem,28rem)_minmax(0,1fr)]">
        <LabInputs
          form={form}
          issues={issues}
          onText={changeText}
          onChange={change}
          lookup={
            <FeeLookup
              form={form}
              issues={issues}
              orgId={orgId}
              reference={reference}
              onText={changeText}
              onChange={change}
            />
          }
          dutyLookup={
            role !== "viewer" && (
              <details className="rounded-md border p-3" style={{ borderColor: "var(--border)" }}>
                <summary className="cursor-pointer text-sm font-medium">
                  Look up the duty rate in the US tariff schedule
                </summary>
                <div className="mt-3">
                  <TariffLookup
                    orgId={orgId}
                    onBase={(line) => change({ duties: withBaseDuty(form.duties, line) })}
                    onAdded={(line) => change({ duties: withAddedDuty(form.duties, line) })}
                  />
                </div>
              </details>
            )
          }
        />

        <div className="min-w-0 space-y-4">
          {failure && (
            <ErrorState message={failure.message} requestId={failure.requestId} />
          )}
          {invalid && (
            <p role="status" className="panel" style={{ padding: "0.75rem 1rem" }}>
              Some inputs need fixing before the results can update. They are marked in the form.
            </p>
          )}
          {results ? (
            <div style={{ opacity: stale ? 0.55 : 1 }} aria-busy={stale}>
              <LabResults
                results={results}
                extraWarnings={tableWarnings}
                risk={risk && risk.key === requestKey ? risk.value : null}
                riskBusy={riskBusy}
                riskError={riskError}
                onRunRisk={runRisk}
              />
            </div>
          ) : blank ? (
            <Empty title="Nothing to calculate yet">
              Enter a selling price, an order quantity and a manufacturing cost to see the results,
              or fill in an example to look around.
            </Empty>
          ) : (
            !invalid && !failure && <Loading label="Calculating" />
          )}

          <section className="panel space-y-3">
            <h2 className="font-semibold">Saved scenarios</h2>
            {canSave ? (
              <form
                className="flex flex-wrap items-end gap-2"
                onSubmit={(event) => {
                  event.preventDefault();
                  void save(false);
                }}
              >
                <label className="min-w-48 flex-1 text-sm">
                  Scenario name
                  <input
                    className="field mt-1"
                    required
                    maxLength={120}
                    value={name}
                    onChange={(event) => setName(event.target.value)}
                  />
                </label>
                <button className="btn btn-primary" disabled={requestKey === "" || !name.trim()}>
                  {current ? "Save changes" : "Save"}
                </button>
                {current && (
                  <button
                    type="button"
                    className="btn"
                    disabled={requestKey === "" || !name.trim()}
                    onClick={() => void save(true)}
                  >
                    Save as new
                  </button>
                )}
              </form>
            ) : (
              <p className="muted text-sm">Your role can view scenarios but not save them.</p>
            )}
            {notice && <p role="status">{notice}</p>}
            {saveError && (
              <p role="alert" style={{ color: "var(--critical)" }}>
                {saveError}
              </p>
            )}
            {saved.length === 0 ? (
              <p className="muted text-sm">No scenarios saved in this workspace yet.</p>
            ) : (
              <div className="relative overflow-x-auto">
                <table className="numbers w-full text-sm">
                  <thead>
                    <tr>
                      <th>Name</th>
                      <th style={{ textAlign: "right" }}>Price</th>
                      <th style={{ textAlign: "right" }}>After ads, per unit</th>
                      <th style={{ textAlign: "right" }}>Margin</th>
                      <th style={{ textAlign: "right" }}>Saved</th>
                      <th>
                        <span className="sr-only">Actions</span>
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {saved.map((item) => (
                      <tr key={item.id}>
                        <th scope="row" className="min-w-32 break-words">
                          {item.name}
                        </th>
                        <td>{usd(item.price)}</td>
                        <td>{usd(item.contribution_after_ad)}</td>
                        <td>{percent(item.margin_after_ad)}</td>
                        <td className="whitespace-nowrap">
                          {new Date(item.updated_at).toLocaleDateString()}
                        </td>
                        <td className="whitespace-nowrap">
                          <button type="button" className="btn btn-small" onClick={() => void open(item.id)}>
                            Open<span className="sr-only"> {item.name}</span>
                          </button>{" "}
                          {canSave && (
                            <button type="button" className="btn btn-small" onClick={() => void remove(item)}>
                              Delete<span className="sr-only"> {item.name}</span>
                            </button>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        </div>
      </div>
    </div>
  );
}
