"use client";

import { useCallback, useEffect, useState } from "react";
import { RuleBody } from "@/components/research/rules";
import { StatusBadge } from "@/components/research/status";
import { useWorkspace } from "@/components/shell";
import { ErrorState, Loading } from "@/components/states";
import { ApiError, api } from "@/lib/client";
import { readOn, type RuleSet } from "@/lib/rules";

export default function ProductRules() {
  const { org } = useWorkspace();
  const orgId = org.id;
  const [found, setFound] = useState<RuleSet | null>(null);
  const [failure, setFailure] = useState("");

  const load = useCallback(() => {
    setFailure("");
    api<RuleSet>("compliance/rules", { orgId }).then(setFound, (e: unknown) =>
      setFailure(e instanceof ApiError ? e.message : "The rules could not be loaded."),
    );
  }, [orgId]);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- state is set after the fetch resolves
    load();
  }, [load]);

  const intro = (
    <div>
      <h1 className="text-2xl font-semibold">Product rules</h1>
      <p className="muted">
        What a mission checks each product against. Every rule was written from a page of the
        regulator itself, and says only what that page says.
      </p>
    </div>
  );
  if (failure)
    return (
      <div className="max-w-4xl space-y-5">
        {intro}
        <ErrorState message={failure} onRetry={load} />
      </div>
    );
  if (!found)
    return (
      <div className="max-w-4xl space-y-5">
        {intro}
        <Loading label="Loading the rules" />
      </div>
    );

  const blocking = found.rules.filter((rule) => rule.gate);
  const counting = found.rules.filter((rule) => !rule.gate);
  const some = found.gaps.filter((gap) => !gap.every_product);
  const every = found.gaps.filter((gap) => gap.every_product);
  return (
    <div className="max-w-4xl space-y-5">
      {intro}

      <section className="panel space-y-2" aria-labelledby="method-heading">
        <h2 id="method-heading" className="font-semibold">
          How a product is matched
        </h2>
        <p>{found.method}</p>
        <p className="muted text-sm">
          Rule set {found.version}: {found.rules.length} rules, as of {readOn(found.as_of)}. A
          change to the rules is a new version, and results keep the version they were checked
          with.
        </p>
      </section>

      <section className="panel space-y-4" aria-labelledby="blocking-heading">
        <div>
          <h2 id="blocking-heading" className="font-semibold">
            Kinds a mission must allow
          </h2>
          <p className="muted text-sm">
            A product that matches one of these is shown as blocked and is not ranked, unless the
            mission allows the kind. Allowed or not, what the rule asks for is not in the sums.
          </p>
        </div>
        {blocking.map((rule) => (
          <article key={rule.key} className="space-y-2 border-t pt-3" style={{ borderColor: "var(--border)" }}>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="font-medium">{rule.label}</h3>
              <StatusBadge shown={{ label: "Blocks unless allowed", mark: "✕", tone: "critical" }} />
            </div>
            <RuleBody rule={rule} />
          </article>
        ))}
      </section>

      <section className="panel space-y-4" aria-labelledby="counting-heading">
        <div>
          <h2 id="counting-heading" className="font-semibold">
            Kinds that count in the score
          </h2>
          <p className="muted text-sm">
            A match lowers the compliance part of the score and is listed against the result. It
            does not block.
          </p>
        </div>
        {counting.map((rule) => (
          <article key={rule.key} className="space-y-2 border-t pt-3" style={{ borderColor: "var(--border)" }}>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="font-medium">{rule.label}</h3>
              <StatusBadge shown={{ label: "Counts in the score", mark: "·", tone: "neutral" }} />
            </div>
            <RuleBody rule={rule} />
          </article>
        ))}
      </section>

      <section className="panel space-y-4" aria-labelledby="gaps-heading">
        <div>
          <h2 id="gaps-heading" className="font-semibold">
            What there is no rule for
          </h2>
          <p className="muted text-sm">
            Nothing here is written from memory. Where a regulator&apos;s page could not be read,
            there is no rule, and the result says so.
          </p>
        </div>
        {some.map((gap) => (
          <article key={gap.key} className="space-y-1 border-t pt-3" style={{ borderColor: "var(--border)" }}>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="font-medium">{gap.label}</h3>
              <StatusBadge shown={{ label: "No rule", mark: "?", tone: "warning" }} />
            </div>
            <p className="text-sm">{gap.text}</p>
            <p className="muted text-sm">
              A product whose name points at this has the compliance part of its score left
              unknown, and a caution against it.
            </p>
          </article>
        ))}
        {every.map((gap) => (
          <article key={gap.key} className="space-y-1 border-t pt-3" style={{ borderColor: "var(--border)" }}>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="font-medium">{gap.label}</h3>
              <StatusBadge shown={{ label: "Not checked for any product", mark: "?", tone: "warning" }} />
            </div>
            <p className="text-sm">{gap.text}</p>
          </article>
        ))}
      </section>
    </div>
  );
}
