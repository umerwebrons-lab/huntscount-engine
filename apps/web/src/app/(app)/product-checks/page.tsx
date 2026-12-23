"use client";

import Link from "next/link";
import { useState, type FormEvent } from "react";
import { useWorkspace } from "@/components/shell";
import { FxPanel, InterestPanel, RecallsPanel } from "@/components/sources/panels";
import { TariffLookup } from "@/components/sources/tariff-lookup";
import { Empty } from "@/components/states";

export default function ProductChecks() {
  const { org, role } = useWorkspace();
  const [words, setWords] = useState("");
  const [query, setQuery] = useState("");

  function submit(event: FormEvent) {
    event.preventDefault();
    setQuery(words.trim().replace(/\s+/g, " "));
  }

  const intro = (
    <div>
      <h1 className="text-2xl font-semibold">Product checks</h1>
      <p className="muted">
        Three free checks on a product idea, straight from public sources: the US duty rate, the
        recall history of that kind of product, and how public interest moves through the year.
      </p>
    </div>
  );

  if (role === "viewer") {
    return (
      <div className="max-w-4xl space-y-6">
        {intro}
        <Empty title="Your role can read, not look up">
          Lookups call outside services, so they need the researcher role or above. Ask a workspace
          admin to change your role.
        </Empty>
      </div>
    );
  }

  return (
    <div className="max-w-4xl space-y-6">
      {intro}
      <form onSubmit={submit} className="panel flex flex-wrap items-end gap-2">
        <label className="min-w-48 flex-1">
          Kind of product
          <input
            className="field mt-1"
            value={words}
            required
            minLength={2}
            maxLength={80}
            pattern="[\p{L}\p{N}_ .,'&\/\(\)%+\-]+"
            title="Letters, digits, spaces and ordinary punctuation"
            placeholder="garlic press"
            onChange={(event) => setWords(event.target.value)}
          />
        </label>
        <button className="btn btn-primary">Check product</button>
      </form>

      {query ? (
        <>
          <section className="panel space-y-3" aria-labelledby="duty-title">
            <h2 id="duty-title" className="font-semibold">
              Duty rate
            </h2>
            <TariffLookup key={query} orgId={org.id} initial={query} />
          </section>
          <section className="panel space-y-3" aria-labelledby="recalls-title">
            <h2 id="recalls-title" className="font-semibold">
              Recalls
            </h2>
            <RecallsPanel key={query} orgId={org.id} words={query} />
          </section>
          <section className="panel space-y-3" aria-labelledby="interest-title">
            <h2 id="interest-title" className="font-semibold">
              Interest over time
            </h2>
            <InterestPanel key={query} orgId={org.id} words={query} />
          </section>
        </>
      ) : (
        <Empty title="Nothing checked yet">
          Type the kind of product, in the plain words a shopper would use. Every answer names its
          source and when it was fetched. Which sources are working is shown under{" "}
          <Link href="/data-sources" className="underline">
            Data sources
          </Link>
          .
        </Empty>
      )}

      <section className="panel space-y-3" aria-labelledby="fx-title">
        <h2 id="fx-title" className="font-semibold">
          Exchange rate
        </h2>
        <p className="muted text-sm">For reading a supplier quote in another currency.</p>
        <FxPanel orgId={org.id} />
      </section>
    </div>
  );
}
