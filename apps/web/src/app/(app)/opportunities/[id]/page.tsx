"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import {
  CostWaterfall,
  Dimensions,
  Doubts,
  EvidenceTable,
  Findings,
  Metrics,
  ScoreMeter,
} from "@/components/research/opportunity";
import { InterestRead } from "@/components/research/interest";
import { RecallsFound } from "@/components/research/recalls";
import { CheckedRules } from "@/components/research/rules";
import { StatusBadge } from "@/components/research/status";
import { useWorkspace } from "@/components/shell";
import { ErrorState, Loading } from "@/components/states";
import { ApiError, api } from "@/lib/client";
import {
  OPPORTUNITY_STATUS,
  VERDICT,
  confidenceText,
  count,
  defaultsText,
  dollars,
  planLines,
  rangeText,
  share,
  type Economics,
  type Opportunity,
} from "@/lib/opportunities";

const moment = new Intl.DateTimeFormat("en-US", { dateStyle: "medium", timeStyle: "short" });

const HOW_MATCHED = {
  label: "the catalog names this category",
  alias: "matched from the catalog's category",
  fallback: "the category was not recognised, so the table's catch-all row is used",
};

function Cost({ found, economics, margin }: { found: Opportunity; economics: Economics; margin: string }) {
  if (!economics.feasible) {
    return (
      <p>
        <span aria-hidden="true">– </span>
        {found.reason ??
          "At this price, fees, advertising and returns leave no room for the product at the margin wanted."}
      </p>
    );
  }
  const category = economics.fee_category;
  return (
    <div className="space-y-4">
      <div>
        <p className="text-3xl font-semibold">{dollars(economics.ceiling)}</p>
        <p>
          is the most one unit may cost to land (product, packaging, freight and duty together) and
          still leave {margin} after ads at {dollars(economics.price)}. That is{" "}
          {share(economics.headroom)} of the price. At that cost a unit earns{" "}
          {dollars(economics.unit_profit)}.
        </p>
        <p className="muted mt-1 text-sm">
          It is a limit, not a quote: no supplier has been asked. A quote below it leaves more than{" "}
          {margin}.
        </p>
      </div>
      {economics.binding === "capital" && (
        <p>
          <span aria-hidden="true">! </span>
          Your capital sets this limit, not the margin: {count(economics.first_order_units)} units
          must fit {dollars(found.detail.plan.capital)}, which is {dollars(economics.capital_ceiling)}{" "}
          a unit. The margin alone would allow {dollars(economics.margin_ceiling)}.
        </p>
      )}
      <CostWaterfall economics={economics} />
      <table className="numbers w-full text-sm">
        <tbody>
          <tr>
            <th scope="row">A first order of {count(economics.first_order_units)} units at that cost</th>
            <td>
              {dollars(economics.first_order_cost)}, {share(economics.first_order_share)} of your capital
            </td>
          </tr>
          {category && (
            <tr>
              <th scope="row">Referral fee category</th>
              <td>
                {category.label}: {HOW_MATCHED[category.how]}
                {category.matched && category.how !== "label" ? ` "${category.matched}"` : ""}
              </td>
            </tr>
          )}
          {economics.size_tier && (
            <tr>
              <th scope="row">Size tier</th>
              <td>{economics.size_tier}</td>
            </tr>
          )}
          <tr>
            <th scope="row">Storage counted</th>
            <td>{economics.storage_included ? "One month" : "None: no storage table is in force"}</td>
          </tr>
        </tbody>
      </table>
      {economics.assumed && (
        <p>
          <span aria-hidden="true">{economics.assumed.meets_target ? "✓ " : "! "}</span>
          At your own guess of {dollars(economics.assumed.landed)} landed, the margin after ads would
          be {share(economics.assumed.margin_after_ads)}, which{" "}
          {economics.assumed.meets_target ? "meets" : "misses"} your {margin}. A first order would
          cost {dollars(economics.assumed.first_order_cost)}
          {economics.assumed.within_capital ? "." : ", more than your capital."} The guess is yours;
          it does not change the score.
        </p>
      )}
    </div>
  );
}

export default function OpportunityPage() {
  const { org } = useWorkspace();
  const orgId = org.id;
  const { id } = useParams<{ id: string }>();
  const [found, setFound] = useState<Opportunity | null>(null);
  const [failure, setFailure] = useState<ApiError | null>(null);

  const load = useCallback(async () => {
    try {
      setFound(await api<Opportunity>(`opportunities/${id}`, { orgId }));
      setFailure(null);
    } catch (e) {
      setFailure(e as ApiError);
    }
  }, [id, orgId]);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- state is set after the fetch resolves
    void load();
  }, [load]);

  if (failure) return <ErrorState message={failure.message} requestId={failure.requestId} onRetry={load} />;
  if (!found) return <Loading label="Loading the result" />;

  const detail = found.detail;
  const ranked = found.status === "ranked";
  const verdict = found.verdict ? VERDICT[found.verdict] : undefined;
  const margin = share(detail.plan.target_margin);
  const known = share(found.known_weight);
  const critique = detail.critique;
  const cautions = critique?.doubts.filter((d) => d.severity !== "note").length ?? 0;

  return (
    <div className="max-w-5xl space-y-5">
      <div>
        <p className="text-sm">
          <Link href="/research" className="underline">
            Research missions
          </Link>
          {" › "}
          <Link href={`/research/runs/${found.run_id}`} className="underline">
            {found.mission_name}
          </Link>
        </p>
        <div className="flex flex-wrap items-start justify-between gap-3">
          <h1 className="min-w-0 text-2xl font-semibold break-words">{found.title || found.asin}</h1>
          <div className="flex flex-wrap gap-2">
            <StatusBadge
              shown={
                ranked && found.rank !== null
                  ? { ...OPPORTUNITY_STATUS.ranked, label: `Ranked ${found.rank}` }
                  : OPPORTUNITY_STATUS[found.status]
              }
            />
            {verdict && <StatusBadge shown={verdict} />}
          </div>
        </div>
        <p className="muted text-sm">
          {found.asin}
          {found.brand && ` · ${found.brand}`}
          {found.category && ` · ${found.category}`} · as the run found it on{" "}
          {moment.format(new Date(found.created_at))}
        </p>
        <p className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-sm">
          <Link href={`/products/${found.asin}`} className="underline">
            Open the product and its history
          </Link>
          <Link href="/profit-lab" className="underline">
            Work out your own costs in the Profit Lab
          </Link>
        </p>
      </div>

      {!ranked && (
        <section className="panel space-y-2" aria-labelledby="why-heading">
          <h2 id="why-heading" className="font-semibold">
            Why it is not ranked
          </h2>
          <p>{found.reason}</p>
          <p className="muted text-sm">
            {found.status === "blocked"
              ? "A regulated kind of product is ranked only in a mission that allows it. The rule, and what its page says is needed, is under Product rules below."
              : "A result is placed in the order only when enough of its score rests on evidence. What would supply it is listed below."}
          </p>
        </section>
      )}

      <div className="grid gap-5 lg:grid-cols-2">
        <section className="panel space-y-3" aria-labelledby="score-heading">
          <h2 id="score-heading" className="font-semibold">
            Score
          </h2>
          <p>
            <span className="text-3xl font-semibold">{found.score}</span>{" "}
            <span className="muted">out of 100</span>
          </p>
          <ScoreMeter row={found} />
          <table className="numbers w-full text-sm">
            <tbody>
              <tr>
                <th scope="row">Could be, once what is not known is known</th>
                <td>{rangeText(found)}</td>
              </tr>
              <tr>
                <th scope="row">Share of the score that rests on evidence</th>
                <td>{known}</td>
              </tr>
              <tr>
                <th scope="row">Confidence in that evidence</th>
                <td>{confidenceText(found)}</td>
              </tr>
            </tbody>
          </table>
          <p className="muted text-sm">
            A part of the score nothing is known about counts as {detail.unknown_points} out of 100
            and widens the range.{" "}
            {!found.profile.calibrated &&
              `Scores use the profile ${found.profile.version}: its weights and curves are judgement and have not been checked against what products went on to earn.`}
          </p>
        </section>

        <section className="panel space-y-3" aria-labelledby="cost-heading">
          <h2 id="cost-heading" className="font-semibold">
            What the product may cost
          </h2>
          {detail.economics ? (
            <Cost found={found} economics={detail.economics} margin={margin} />
          ) : (
            <p>
              <span aria-hidden="true">… </span>
              {detail.economics_unavailable ?? "The cost limit could not be worked out."}
            </p>
          )}
        </section>
      </div>

      <section className="panel space-y-3" aria-labelledby="parts-heading">
        <h2 id="parts-heading" className="font-semibold">
          How the score is made up
        </h2>
        <Dimensions dimensions={detail.dimensions} unknownPoints={detail.unknown_points} score={found.score} />
        <p className="muted text-sm">
          A dashed outline marks a part nothing is known about: it counts as {detail.unknown_points},
          not as a finding.
        </p>
        <details className="text-sm">
          <summary className="cursor-pointer">The figures behind each part</summary>
          <div className="mt-2">
            <Metrics dimensions={detail.dimensions} />
          </div>
        </details>
      </section>

      <div className="grid gap-5 lg:grid-cols-2">
        <section className="panel space-y-3" aria-labelledby="found-heading">
          <h2 id="found-heading" className="font-semibold">
            What was found
          </h2>
          {detail.findings.length > 0 ? (
            <Findings findings={detail.findings} dimensions={detail.dimensions} evidence={found.evidence} />
          ) : (
            <p className="muted">Nothing could be said from the figures the catalog holds.</p>
          )}
        </section>

        <section className="panel space-y-3" aria-labelledby="against-heading">
          <h2 id="against-heading" className="font-semibold">
            The case against
          </h2>
          {critique ? (
            <>
              <p className="text-sm">
                {ranked
                  ? found.verdict === "weak"
                    ? `This result rests on thin evidence: ${cautions} of the doubts below ${cautions === 1 ? "is" : "are"} more than a note.`
                    : `The result holds up: ${cautions === 0 ? "none" : cautions} of the doubts below ${cautions === 1 ? "is" : "are"} more than a note, and three would mark it as thin.`
                  : "Reasons the figures here could be wrong."}
              </p>
              <Doubts doubts={critique.doubts} evidence={found.evidence} />
              {critique.findings_dropped > 0 && (
                <p className="text-sm">
                  <span aria-hidden="true">! </span>
                  {critique.findings_dropped} finding{critique.findings_dropped === 1 ? " was" : "s were"}{" "}
                  taken out for citing evidence that is not there.
                </p>
              )}
            </>
          ) : (
            <p className="muted">This result has not been challenged yet.</p>
          )}
        </section>
      </div>

      {detail.compliance && (
        <section className="panel space-y-3" aria-labelledby="rules-heading">
          <h2 id="rules-heading" className="font-semibold">
            Product rules
          </h2>
          <CheckedRules checked={detail.compliance} />
        </section>
      )}

      {detail.recalls && (
        <section className="panel space-y-3" aria-labelledby="recalls-heading">
          <h2 id="recalls-heading" className="font-semibold">
            Recalls of this kind of product
          </h2>
          <RecallsFound found={detail.recalls} />
        </section>
      )}

      {detail.interest?.article && (
        <section className="panel space-y-3" aria-labelledby="interest-heading">
          <h2 id="interest-heading" className="font-semibold">
            Public interest in this kind of product
          </h2>
          <InterestRead seen={detail.interest} />
        </section>
      )}

      <div className="grid gap-5 lg:grid-cols-2">
        <section className="panel space-y-3" aria-labelledby="levers-heading">
          <h2 id="levers-heading" className="font-semibold">
            What would change this
          </h2>
          <ul className="list-disc space-y-1 pl-5">
            {detail.levers.map((lever) => (
              <li key={`${lever.dimension}-${lever.text}`}>{lever.text}</li>
            ))}
          </ul>
        </section>

        <div className="space-y-5">
          <section className="panel space-y-2" aria-labelledby="plan-heading">
            <h2 id="plan-heading" className="font-semibold">
              Your plan
            </h2>
            <table className="numbers w-full text-sm">
              <tbody>
                {planLines(detail.plan).map((line) => (
                  <tr key={line.label}>
                    <th scope="row">{line.label}</th>
                    <td>
                      {line.value}
                      {line.isDefault && <span className="muted"> (default)</span>}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            {detail.plan.defaults.length > 0 && (
              <p className="muted text-sm">
                The mission did not set {defaultsText(detail.plan.defaults)}, so defaults were used.
                Start a mission with your own figures and the cost limit follows them.
              </p>
            )}
          </section>

          {detail.market && (
            <section className="panel space-y-2" aria-labelledby="market-heading">
              <h2 id="market-heading" className="font-semibold">
                {detail.market.category} in your catalog
              </h2>
              <table className="numbers w-full text-sm">
                <tbody>
                  <tr>
                    <th scope="row">Products</th>
                    <td>{count(detail.market.products)}</td>
                  </tr>
                  <tr>
                    <th scope="row">Median price</th>
                    <td>{dollars(detail.market.median_price)}</td>
                  </tr>
                  <tr>
                    <th scope="row">Median number of reviews</th>
                    <td>{count(detail.market.median_reviews)}</td>
                  </tr>
                  <tr>
                    <th scope="row">Largest brand by estimated revenue</th>
                    <td>
                      {detail.market.top_brand
                        ? `${detail.market.top_brand}, ${share(detail.market.top_brand_share)}`
                        : "Too few products to say"}
                    </td>
                  </tr>
                </tbody>
              </table>
              <p className="muted text-sm">
                These describe the products you have loaded, not the whole of Amazon.
              </p>
            </section>
          )}
        </div>
      </div>

      <section className="panel space-y-3" aria-labelledby="evidence-heading">
        <h2 id="evidence-heading" className="font-semibold">
          Evidence
        </h2>
        <p className="muted text-sm">
          Every sentence above rests on rows of this table. A figure that is not here was not used.
        </p>
        <EvidenceTable evidence={found.evidence} />
      </section>
    </div>
  );
}
