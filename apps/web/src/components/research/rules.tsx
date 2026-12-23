import Link from "next/link";
import { StatusBadge } from "@/components/research/status";
import { matchedText, readOn, ruleStanding, safeLink, type Checked, type Rule } from "@/lib/rules";

/** What a regulator's page says about one kind of product, and where it was read. */
export function RuleBody({ rule }: { rule: Rule }) {
  const link = safeLink(rule.source_url);
  return (
    <div className="space-y-1 text-sm">
      <p>
        <span className="muted">Covers: </span>
        {rule.applies_to}
      </p>
      {rule.requires.length > 0 ? (
        <div>
          <p className="muted">What the page says is needed:</p>
          <ul className="list-disc pl-5">
            {rule.requires.map((text) => (
              <li key={text}>{text}</li>
            ))}
          </ul>
        </div>
      ) : (
        <p>
          <span aria-hidden="true">… </span>
          The page that was read gives the scope only. What a seller must do was not on it.
        </p>
      )}
      {rule.note && rule.requires.length > 0 && <p>{rule.note}</p>}
      <p className="muted">
        {rule.regulator},{" "}
        {link ? (
          <a href={link} target="_blank" rel="noreferrer noopener" className="underline">
            {rule.source_title}
          </a>
        ) : (
          rule.source_title
        )}
        , read on {readOn(rule.read_on)}.
      </p>
    </div>
  );
}

/** The rules and the gaps one result's name and category point at. */
export function CheckedRules({ checked }: { checked: Checked }) {
  return (
    <div className="space-y-4">
      <p>{matchedText(checked)}</p>
      {checked.matched.map((rule) => (
        <article
          key={rule.key}
          id={`rule-${rule.key}`}
          className="space-y-2 border-t pt-3"
          style={{ borderColor: "var(--border)" }}
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="font-medium">{rule.label}</h3>
            <StatusBadge shown={ruleStanding(rule)} />
          </div>
          <p className="text-sm">
            Matched by the word “{rule.word}” in its {rule.where}.
          </p>
          <RuleBody rule={rule} />
        </article>
      ))}
      {checked.gaps.map((gap) => (
        <article key={gap.key} className="space-y-1 border-t pt-3" style={{ borderColor: "var(--border)" }}>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="font-medium">{gap.label}</h3>
            <StatusBadge shown={{ label: "No rule", mark: "?", tone: "warning" }} />
          </div>
          <p className="text-sm">
            Its {gap.where} contains “{gap.word}”. {gap.text}
          </p>
          <p className="text-sm">
            Because a count of rules would be short, the compliance part of the score is left
            unknown for this product.
          </p>
        </article>
      ))}
      <details className="border-t pt-3 text-sm" style={{ borderColor: "var(--border)" }}>
        <summary className="cursor-pointer">What this check does not cover</summary>
        <ul className="mt-2 list-disc space-y-1 pl-5">
          <li>
            A product is matched by words in its name and category. Words catch some products
            wrongly and miss others, so a match is a prompt to read the regulator&apos;s page.
          </li>
          {checked.standing.map((gap) => (
            <li key={gap.key}>
              <span className="font-medium">{gap.label}.</span> {gap.text}
            </li>
          ))}
        </ul>
      </details>
      <p className="text-sm">
        <Link href="/product-rules" className="underline">
          All {checked.rules_checked} rules and where each was read
        </Link>
      </p>
    </div>
  );
}
