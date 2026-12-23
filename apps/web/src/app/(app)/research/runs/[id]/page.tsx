"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { NotRankedTable, RankedTable } from "@/components/research/opportunity";
import { LimitMeter, StatusBadge } from "@/components/research/status";
import { useWorkspace } from "@/components/shell";
import { ErrorState, Loading } from "@/components/states";
import { ApiError, api } from "@/lib/client";
import { units, usd } from "@/lib/decimal";
import { downloadReport, type OpportunityList } from "@/lib/opportunities";
import { readText } from "@/lib/interest";
import { searchedText } from "@/lib/recalls";
import { ruleLabels } from "@/lib/rules";
import { useRuleSet } from "@/lib/use-rule-set";
import {
  STATUS,
  STEP_STATUS,
  byStage,
  canRestart,
  changeLines,
  constraintLines,
  describeEvent,
  followRun,
  isFinished,
  meters,
  type Approval,
  type Run,
  type RunEvent,
  type Step,
} from "@/lib/research";

const clock = new Intl.DateTimeFormat("en-US", { timeStyle: "medium" });
const moment = new Intl.DateTimeFormat("en-US", { dateStyle: "medium", timeStyle: "short" });
const MAX_LOG = 300;

function message(error: unknown, fallback: string): string {
  return error instanceof ApiError ? error.message : fallback;
}

function StepRow({ step, onRetry }: { step: Step; onRetry?: () => void }) {
  const shown = STEP_STATUS[step.status] ?? STEP_STATUS.pending;
  const output = step.output;
  const hasDetail = !!output && (output.facts.length > 0 || output.notes.length > 0);
  return (
    <li className="border-t py-3 first:border-t-0" style={{ borderColor: "var(--border)" }}>
      <div className="flex flex-wrap items-start justify-between gap-2">
        <p className="min-w-0 font-medium break-words">{step.title}</p>
        <StatusBadge shown={shown} live={step.status === "running"} />
      </div>
      {output && <p className="mt-1 text-sm">{output.summary}</p>}
      {step.error && (
        <p className="mt-1 text-sm" style={{ color: "var(--critical)" }}>
          {step.error}
        </p>
      )}
      <p className="muted mt-1 text-sm">
        {step.reused && "Result taken from the earlier attempt. "}
        {step.attempts > 1 && `${step.attempts} attempts. `}
        {!step.critical && step.status === "failed_final" && "The run went on without it. "}
      </p>
      {hasDetail && output && (
        <details className="mt-1 text-sm">
          <summary className="cursor-pointer">
            Details<span className="sr-only"> of {step.title}</span>
          </summary>
          {output.facts.length > 0 && (
            <table className="numbers mt-2">
              <tbody>
                {output.facts.map((fact) => (
                  <tr key={fact.label}>
                    <th scope="row">{fact.label}</th>
                    <td>{fact.value}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
          {output.notes.length > 0 && (
            <ul className="mt-2 list-disc space-y-1 pl-5">
              {output.notes.map((note) => (
                <li key={note}>{note}</li>
              ))}
            </ul>
          )}
        </details>
      )}
      {onRetry && (
        <button type="button" className="btn btn-small mt-2" onClick={onRetry}>
          Try again<span className="sr-only">: {step.title}</span>
        </button>
      )}
    </li>
  );
}

function ApprovalCard({
  approval,
  constraints,
  canEdit,
  onDecide,
}: {
  approval: Approval;
  constraints: Record<string, unknown>;
  canEdit: boolean;
  onDecide: (decision: "approve" | "reject", note: string) => Promise<void>;
}) {
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const change = approval.proposal.constraints ?? {};

  async function decide(decision: "approve" | "reject") {
    setBusy(true);
    await onDecide(decision, note);
    setBusy(false);
  }

  return (
    <section
      className="panel space-y-3"
      style={{ borderColor: "var(--warning)" }}
      aria-labelledby={`approval-${approval.id}`}
    >
      <h2 id={`approval-${approval.id}`} className="font-semibold">
        <span aria-hidden="true">! </span>
        {approval.title}
      </h2>
      <p>{approval.reason}</p>
      <ul className="list-disc pl-5">
        {changeLines(constraints, change).map((line) => (
          <li key={line}>{line}</li>
        ))}
      </ul>
      <p className="muted text-sm">
        The run waits for your answer until {moment.format(new Date(approval.expires_at))}. After
        that it finishes with the constraints as they are.
      </p>
      {canEdit ? (
        <div className="flex flex-wrap items-end gap-2">
          <label className="min-w-48 flex-1 text-sm">
            Note (optional)
            <input
              className="field mt-1"
              maxLength={500}
              value={note}
              onChange={(e) => setNote(e.target.value)}
            />
          </label>
          <button type="button" className="btn btn-primary" disabled={busy} onClick={() => void decide("approve")}>
            Approve the change
          </button>
          <button type="button" className="btn" disabled={busy} onClick={() => void decide("reject")}>
            Keep my constraints
          </button>
        </div>
      ) : (
        <p className="muted text-sm">Your role can follow this run but not answer for it.</p>
      )}
    </section>
  );
}

function RaiseLimits({ run, onResume }: { run: Run; onResume: (limits: Record<string, number>) => Promise<void> }) {
  const minutes = Math.ceil(run.budget.seconds / 60);
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    setBusy(true);
    await onResume({
      steps: Number(data.get("steps")),
      provider_calls: Number(data.get("provider_calls")),
      minutes: Number(data.get("minutes")),
    });
    setBusy(false);
  }

  return (
    <form onSubmit={submit} className="flex flex-wrap items-end gap-3">
      <label className="text-sm">
        Steps
        <input
          name="steps"
          type="number"
          className="field mt-1 w-28"
          min={run.budget.steps}
          max={500}
          defaultValue={Math.min(500, Math.max(run.budget.steps, run.spent.steps + 20))}
          required
        />
      </label>
      <label className="text-sm">
        Calls to data sources
        <input
          name="provider_calls"
          type="number"
          className="field mt-1 w-28"
          min={run.budget.provider_calls}
          max={500}
          defaultValue={Math.min(500, Math.max(run.budget.provider_calls, run.spent.provider_calls + 20))}
          required
        />
      </label>
      <label className="text-sm">
        Working time (minutes)
        <input
          name="minutes"
          type="number"
          className="field mt-1 w-28"
          min={minutes}
          max={120}
          defaultValue={Math.min(120, run.spent.seconds >= run.budget.seconds ? minutes + 5 : minutes)}
          required
        />
      </label>
      <button className="btn btn-primary" disabled={busy}>
        Raise the limits and continue
      </button>
    </form>
  );
}

export default function RunPage() {
  const { org, role } = useWorkspace();
  const orgId = org.id;
  const canEdit = role !== "viewer";
  const labels = ruleLabels(useRuleSet(orgId));
  const router = useRouter();
  const { id } = useParams<{ id: string }>();

  const [run, setRun] = useState<Run | null>(null);
  const [failure, setFailure] = useState<ApiError | null>(null);
  const [log, setLog] = useState<RunEvent[]>([]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [found, setFound] = useState<OpportunityList | null>(null);
  const [foundFailure, setFoundFailure] = useState("");
  const refresh = useRef<ReturnType<typeof setTimeout> | null>(null);

  const load = useCallback(async () => {
    try {
      setRun(await api<Run>(`runs/${id}`, { orgId }));
      setFailure(null);
    } catch (e) {
      setFailure(e as ApiError);
    }
  }, [id, orgId]);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- state is set after the fetch resolves
    void load();
  }, [load]);

  // Events arrive as they happen. Each one is a line in the activity list and a reason to
  // read the run again; several in a burst lead to one read.
  useEffect(() => {
    const stop = new AbortController();
    void followRun(
      orgId,
      id,
      (event) => {
        setLog((current) => [...current, event].slice(-MAX_LOG));
        if (refresh.current) clearTimeout(refresh.current);
        refresh.current = setTimeout(() => void load(), 120);
      },
      stop.signal,
    );
    return () => {
      stop.abort();
      if (refresh.current) clearTimeout(refresh.current);
    };
  }, [id, orgId, load]);

  // Scored results are read once the run has written its result.
  const scored = !!run?.result?.ranking;
  useEffect(() => {
    if (!scored) return;
    let current = true;
    api<OpportunityList>(`runs/${id}/opportunities`, { orgId }).then(
      (list) => {
        if (!current) return;
        setFound(list);
        setFoundFailure("");
      },
      (e: unknown) => {
        if (current) setFoundFailure(e instanceof ApiError ? e.message : "The results could not be read.");
      },
    );
    return () => {
      current = false;
    };
  }, [scored, id, orgId]);

  async function download() {
    setError("");
    try {
      await downloadReport(orgId, id);
    } catch (e) {
      setError(e instanceof Error ? e.message : "The file could not be made.");
    }
  }

  async function act(path: string, body: unknown, fallback: string): Promise<Run | null> {
    setError("");
    setBusy(true);
    try {
      const next = await api<Run>(path, { method: "POST", orgId, body });
      if (next.id === id) setRun(next);
      return next;
    } catch (e) {
      setError(message(e, fallback));
      return null;
    } finally {
      setBusy(false);
    }
  }

  async function cancel() {
    if (!confirm("Stop this run? What it has found so far is kept.")) return;
    await act(`runs/${id}/cancel`, undefined, "Cancelling the run failed.");
  }

  async function restart(path: string) {
    const next = await act(path, undefined, "Starting a new attempt failed.");
    if (next && next.id !== id) router.push(`/research/runs/${next.id}`);
  }

  if (failure) return <ErrorState message={failure.message} requestId={failure.requestId} onRetry={load} />;
  if (!run) return <Loading label="Loading the run" />;

  const shown = STATUS[run.status];
  const finished = isFinished(run.status);
  const pending = run.approvals.filter((a) => a.status === "pending");
  const answered = run.approvals.filter((a) => a.status !== "pending");
  const result = run.result;
  const ranked = found?.items.filter((item) => item.status === "ranked") ?? [];
  const unranked = found?.items.filter((item) => item.status !== "ranked") ?? [];
  const reportReady = run.status === "completed" || run.status === "completed_partial";
  const lines = log.map((event) => ({ event, text: describeEvent(event) })).filter((line) => line.text);

  return (
    <div className="max-w-5xl space-y-5">
      <div>
        <p className="text-sm">
          <Link href="/research" className="underline">
            Research missions
          </Link>
        </p>
        <div className="flex flex-wrap items-start justify-between gap-3">
          <h1 className="min-w-0 text-2xl font-semibold break-words">{run.mission_name}</h1>
          <StatusBadge shown={shown} live={!finished} />
        </div>
        <p className="muted text-sm">
          Attempt {run.attempt} · started {moment.format(new Date(run.created_at))}
          {run.finished_at && ` · finished ${moment.format(new Date(run.finished_at))}`}
          {!run.latest && " · a newer attempt exists"}
        </p>
        {/* Announced to screen readers when the run changes state. Not shown twice once the
            result panel carries the same sentence. */}
        <p role="status" className={result?.summary === run.status_reason ? "sr-only" : "mt-2"}>
          <span className="sr-only">{shown.label}. </span>
          {run.status_reason}
        </p>
      </div>

      {error && (
        <p role="alert" style={{ color: "var(--critical)" }}>
          {error}
        </p>
      )}

      {run.status === "waiting_approval" &&
        pending.map((approval) => (
          <ApprovalCard
            key={approval.id}
            approval={approval}
            constraints={run.constraints}
            canEdit={canEdit}
            onDecide={async (decision, note) => {
              await act(
                `runs/${id}/approvals/${approval.id}`,
                { decision, note },
                "Recording your answer failed.",
              );
            }}
          />
        ))}

      {run.status === "paused" && canEdit && (
        <section className="panel space-y-3" style={{ borderColor: "var(--warning)" }}>
          <h2 className="font-semibold">Raise a limit to continue</h2>
          <RaiseLimits
            run={run}
            onResume={async (limits) => {
              await act(`runs/${id}/resume`, { limits }, "Resuming the run failed.");
            }}
          />
        </section>
      )}

      {canEdit && (!finished || (run.latest && canRestart(run.status))) && (
        <div className="flex flex-wrap gap-2">
          {!finished && (
            <button type="button" className="btn" disabled={busy || run.status === "cancelling"} onClick={() => void cancel()}>
              Cancel the run
            </button>
          )}
          {finished && run.latest && canRestart(run.status) && (
            <button type="button" className="btn" disabled={busy} onClick={() => void restart(`runs/${id}/resume`)}>
              Start a new attempt
            </button>
          )}
        </div>
      )}

      {result && (
        <section className="panel space-y-3" aria-labelledby="result-heading">
          <h2 id="result-heading" className="font-semibold">
            Result
          </h2>
          <p>{result.summary}</p>
          <p className="muted text-sm">
            {result.counts.screened} screened · {result.counts.candidates} fit · {result.counts.added} added
            from Amazon · {result.counts.read} read from Amazon{searchedText(result.counts)}
            {readText(result.counts)}.
            {!result.ranking &&
              " This run was made before results were scored, so its products are listed by name."}
          </p>
          {result.failures.length > 0 && (
            <div>
              <h3 className="font-medium">
                <span aria-hidden="true">! </span>What could not be done
              </h3>
              <ul className="list-disc space-y-1 pl-5 text-sm">
                {result.failures.map((failure) => (
                  <li key={failure}>{failure}</li>
                ))}
              </ul>
            </div>
          )}
          {result.notes.length > 0 && (
            <ul className="list-disc space-y-1 pl-5 text-sm">
              {result.notes.map((note) => (
                <li key={note}>{note}</li>
              ))}
            </ul>
          )}
          {result.ranking && reportReady && (
            <p className="flex flex-wrap gap-2">
              <Link href={`/research/runs/${id}/report`} className="btn inline-block">
                Open the report
              </Link>
              <button type="button" className="btn" onClick={() => void download()}>
                Download for a spreadsheet
              </button>
            </p>
          )}
          {foundFailure && (
            <p role="alert" style={{ color: "var(--critical)" }}>
              The results could not be shown: {foundFailure}
            </p>
          )}
          {result.ranking && result.ranking.kept < result.counts.candidates && (
            <p className="muted text-sm">
              {units(result.ranking.kept)} of the {units(result.counts.candidates)} that fit are kept:
              the best-ranked first.
            </p>
          )}
          {ranked.length > 0 && (
            <div className="space-y-2">
              <h3 className="font-medium">Ranked, best first</h3>
              <RankedTable items={ranked} />
              <p className="muted text-sm">
                The highest landed cost is the most one unit may cost you, delivered to Amazon,
                and still leave your margin. Open a result for its evidence and the case against
                it.
              </p>
            </div>
          )}
          {unranked.length > 0 && (
            <div className="space-y-2">
              <h3 className="font-medium">Not ranked</h3>
              <NotRankedTable items={unranked} />
            </div>
          )}
          {!result.ranking && result.candidates.length > 0 && (
            <div className="overflow-x-auto">
              <table className="numbers w-full text-sm">
                <caption className="sr-only">Products that fit the constraints</caption>
                <thead>
                  <tr>
                    <th scope="col">Product</th>
                    <th scope="col">Category</th>
                    <th scope="col" className="text-right">Price</th>
                    <th scope="col" className="text-right">Rating</th>
                    <th scope="col" className="text-right">Reviews</th>
                    <th scope="col" className="text-right">Rank</th>
                    <th scope="col" className="text-right">Est. sales a month</th>
                    <th scope="col" className="text-right">Figures from</th>
                  </tr>
                </thead>
                <tbody>
                  {result.candidates.map((c) => (
                    <tr key={c.asin} className="border-t" style={{ borderColor: "var(--border)" }}>
                      <th scope="row" className="max-w-xs">
                        <Link href={`/products/${c.asin}`} className="underline break-words">
                          {c.title || c.asin}
                        </Link>
                        <span className="muted block text-xs">{c.asin}</span>
                      </th>
                      <td style={{ textAlign: "left" }}>{c.category || "—"}</td>
                      <td>{c.price ? usd(c.price) : "—"}</td>
                      <td>{c.rating ?? "—"}</td>
                      <td>{c.review_count === null ? "—" : units(c.review_count)}</td>
                      <td>{c.bsr === null ? "—" : `#${units(c.bsr)}`}</td>
                      <td>{c.monthly_sales === null ? "—" : units(c.monthly_sales)}</td>
                      <td>{c.observed_on ?? "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              {result.counts.candidates > result.listed && (
                <p className="muted mt-2 text-sm">
                  The first {result.listed} of {result.counts.candidates} are listed.
                </p>
              )}
            </div>
          )}
        </section>
      )}

      <div className="grid gap-5 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
        <section className="panel" aria-labelledby="steps-heading">
          <h2 id="steps-heading" className="font-semibold">
            Steps
          </h2>
          {byStage(run.steps).map((group, index) => (
            <div key={`${group.stage}-${index}`} className="mt-3">
              <h3 className="muted text-sm font-medium uppercase">{group.label}</h3>
              <ul>
                {group.steps.map((step) => (
                  <StepRow
                    key={step.id}
                    step={step}
                    onRetry={
                      canEdit && finished && run.latest && step.status === "failed_final" && run.status !== "cancelled"
                        ? () => void restart(`steps/${step.id}/retry`)
                        : undefined
                    }
                  />
                ))}
              </ul>
            </div>
          ))}
        </section>

        <div className="space-y-5">
          <section className="panel space-y-3" aria-labelledby="limits-heading">
            <h2 id="limits-heading" className="font-semibold">
              Limits
            </h2>
            {meters(run).map((meter) => (
              <LimitMeter key={meter.name} meter={meter} />
            ))}
            <p className="muted text-sm">Cost so far: ${run.spent.usd}. Nothing in a mission is charged for.</p>
          </section>

          <section className="panel" aria-labelledby="constraints-heading">
            <h2 id="constraints-heading" className="font-semibold">
              Constraints
            </h2>
            <table className="numbers mt-2 w-full text-sm">
              <tbody>
                {constraintLines(run.constraints, labels).map((line) => (
                  <tr key={line.label}>
                    <th scope="row">{line.label}</th>
                    <td>{line.value}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            {run.revisions.map((revision) => (
              <div key={revision.created_at} className="mt-3 text-sm">
                <p className="font-medium">
                  Changed {moment.format(new Date(revision.created_at))}
                  {revision.approved ? ", with approval" : ""}
                </p>
                <ul className="list-disc pl-5">
                  {changeLines(revision.before, revision.after).map((line) => (
                    <li key={line}>{line}</li>
                  ))}
                </ul>
                <p className="muted">{revision.reason}</p>
              </div>
            ))}
            {answered.map((approval) => (
              <p key={approval.id} className="muted mt-3 text-sm">
                {approval.title}{" "}
                {approval.status === "approved"
                  ? "Approved."
                  : approval.status === "rejected"
                    ? "Declined."
                    : "Not answered in time."}
                {approval.note && ` Note: ${approval.note}`}
              </p>
            ))}
          </section>

          <section className="panel" aria-labelledby="activity-heading">
            <h2 id="activity-heading" className="font-semibold">
              Activity
            </h2>
            {lines.length === 0 ? (
              <p className="muted mt-2 text-sm">Nothing has happened yet.</p>
            ) : (
              <ol className="mt-2 max-h-96 space-y-1 overflow-y-auto text-sm">
                {lines.map(({ event, text }) => (
                  <li key={event.seq} className="break-words">
                    <time className="muted" dateTime={event.at}>
                      {clock.format(new Date(event.at))}
                    </time>{" "}
                    {text}
                  </li>
                ))}
              </ol>
            )}
          </section>
        </div>
      </div>
    </div>
  );
}
