"use client";

import Link from "next/link";
import { InterestChart } from "@/components/charts/interest";
import { busiestText, changeText, type InterestSeen } from "@/lib/interest";
import { readOn, safeLink } from "@/lib/rules";
import { leftOutText } from "@/lib/sources";

/** Three years of page views of the article named as this kind of product is. */
export function InterestRead({ seen }: { seen: InterestSeen }) {
  const page = seen.url ? safeLink(seen.url) : null;
  const months = seen.months ?? [];
  const busiest = busiestText(seen);
  const change = changeText(seen);
  const leftOut = leftOutText(seen.left_out);
  return (
    <div className="space-y-3">
      <p>
        Monthly views of the Wikipedia article{" "}
        {page ? (
          <a href={page} target="_blank" rel="noreferrer noopener" className="font-medium underline">
            “{seen.article}”
          </a>
        ) : (
          <span className="font-medium">“{seen.article}”</span>
        )}
        {months.length > 0 && `, ${months.length} months`}.
      </p>
      {months.length > 0 && <InterestChart months={months} />}
      {(busiest || change || leftOut) && (
        <ul className="list-disc pl-5 text-sm">
          {busiest && <li>{busiest}</li>}
          {change && <li>{change}</li>}
          {leftOut && <li>{leftOut}</li>}
        </ul>
      )}
      <p className="muted text-sm">
        Page views show when people look the thing up. They are not search volume and not sales on Amazon, and no
        part of the score is taken from them. The article was chosen by the words “{seen.words}”, worked out from
        the product&apos;s name.
        {seen.retrieved_on && ` Read on ${readOn(seen.retrieved_on)}${seen.source ? ` from ${seen.source}` : ""}.`}{" "}
        <Link href="/product-checks" className="underline">
          Choose another article under Product checks
        </Link>
        .
      </p>
    </div>
  );
}
