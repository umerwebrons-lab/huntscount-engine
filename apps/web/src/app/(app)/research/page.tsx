"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { StatusBadge } from "@/components/research/status";
import { useWorkspace } from "@/components/shell";
import { Empty, ErrorState, Loading } from "@/components/states";
import { ApiError, api } from "@/lib/client";
import { DEPTHS, STATUS, isFinished, priceBand, type Mission } from "@/lib/research";

const when = new Intl.DateTimeFormat("en-US", { dateStyle: "medium", timeStyle: "short" });

export default function Research() {
  const { org, role } = useWorkspace();
  const orgId = org.id;
  const canEdit = role !== "viewer";
  const [missions, setMissions] = useState<Mission[] | null>(null);
  const [failure, setFailure] = useState<ApiError | null>(null);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    try {
      setMissions(await api<Mission[]>("missions", { orgId }));
      setFailure(null);
    } catch (e) {
      setFailure(e as ApiError);
    }
  }, [orgId]);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- state is set after the fetch resolves
    void load();
  }, [load]);

  // While a run is under way, the list keeps itself up to date.
  const active = missions?.some((m) => m.runs[0] && !isFinished(m.runs[0].status)) ?? false;
  useEffect(() => {
    if (!active) return;
    const timer = setInterval(() => void load(), 3000);
    return () => clearInterval(timer);
  }, [active, load]);

  async function remove(mission: Mission) {
    if (!confirm(`Delete the mission “${mission.name}” and its runs? Your catalog is not changed.`)) return;
    setError("");
    try {
      await api(`missions/${mission.id}`, { method: "DELETE", orgId });
      await load();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Deleting the mission failed.");
    }
  }

  return (
    <div className="max-w-4xl space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="max-w-2xl">
          <h1 className="text-2xl font-semibold">Research missions</h1>
          <p className="muted">
            A mission works through your catalog inside the limits you set: it plans, screens the
            products against your constraints, reads figures again where your Amazon account
            allows, and reports what fits and what it could not do. It follows fixed rules and
            uses no language model, so nothing in it is charged for.
          </p>
        </div>
        {canEdit && (
          <Link href="/research/new" className="btn btn-primary">
            New mission
          </Link>
        )}
      </div>
      {error && (
        <p role="alert" style={{ color: "var(--critical)" }}>
          {error}
        </p>
      )}
      {failure && <ErrorState message={failure.message} requestId={failure.requestId} onRetry={load} />}
      {!missions && !failure && <Loading label="Loading missions" />}
      {missions && missions.length === 0 && (
        <Empty title="No missions yet">
          Start one to see which products in your catalog fit a budget, a price band and the
          categories you choose. The catalog needs products first: import a file or add them in
          the{" "}
          <Link href="/products" className="underline">
            Product Explorer
          </Link>
          .
        </Empty>
      )}
      {missions && missions.length > 0 && (
        <ul className="space-y-3">
          {missions.map((mission) => {
            const newest = mission.runs[0];
            const depth = DEPTHS.find((d) => d.key === mission.depth)?.label ?? mission.depth;
            return (
              <li key={mission.id} className="panel space-y-2">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div className="min-w-0">
                    <h2 className="font-semibold break-words">
                      {newest ? (
                        <Link href={`/research/runs/${newest.id}`} className="underline">
                          {mission.name}
                        </Link>
                      ) : (
                        mission.name
                      )}
                    </h2>
                    <p className="muted text-sm">
                      {depth} · {priceBand(mission.constraints.price_min, mission.constraints.price_max)}
                      {" · "}started {when.format(new Date(mission.created_at))}
                      {mission.runs.length > 1 && ` · ${mission.runs.length} attempts`}
                    </p>
                  </div>
                  {newest && (
                    <StatusBadge shown={STATUS[newest.status]} live={!isFinished(newest.status)} />
                  )}
                </div>
                {newest?.status_reason && <p className="text-sm">{newest.status_reason}</p>}
                {canEdit && newest && isFinished(newest.status) && (
                  <button type="button" className="btn btn-small" onClick={() => void remove(mission)}>
                    Delete<span className="sr-only"> {mission.name}</span>
                  </button>
                )}
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
