/** Product rules: the rule set as the API returns it, and what a result stores about it. */

type Tone = "good" | "warning" | "critical" | "neutral";
type Shown = { label: string; mark: string; tone: Tone };

export type Rule = {
  key: string;
  label: string;
  regulator: string;
  source_title: string;
  source_url: string;
  read_on: string;
  /** What the regulator's page says the rule covers. */
  applies_to: string;
  /** What the page says must be done. Empty when the page gives the scope only. */
  requires: string[];
  note: string;
  /** True: a product that matches is not ranked unless the mission allows this kind. */
  gate: boolean;
};

export type Gap = { key: string; label: string; text: string; every_product: boolean };

export type RuleSet = { version: string; as_of: string; method: string; rules: Rule[]; gaps: Gap[] };

export type MatchedRule = Rule & {
  named: string;
  allowed: boolean;
  blocks: boolean;
  /** The word of the rule that was found, and whether in the name or the category. */
  word: string;
  where: string;
  evidence: string;
};

export type MatchedGap = { key: string; label: string; named: string; text: string; word: string; where: string };

/** What the rule check found for one result. */
export type Checked = {
  rule_set: string;
  as_of: string;
  rules_checked: number;
  matched: MatchedRule[];
  gaps: MatchedGap[];
  /** What the rule check covers for no product at all. */
  standing: { key: string; label: string; named: string; text: string }[];
};

export type BlockedKind = { key: string; label: string; count: number };

const day = new Intl.DateTimeFormat("en-US", { dateStyle: "medium", timeZone: "UTC" });

/** A date the API gives as 2026-12-23, in words. Empty when it is not a date. */
export function readOn(iso: string): string {
  const time = Date.parse(`${iso}T00:00:00Z`);
  return Number.isNaN(time) ? "" : day.format(new Date(time));
}

export function ruleLabels(set: RuleSet | null): Record<string, string> {
  return Object.fromEntries((set?.rules ?? []).map((rule) => [rule.key, rule.label]));
}

/** "Children's products (2), Toys (1)" */
export function kindsText(kinds: BlockedKind[]): string {
  return kinds.map((kind) => `${kind.label} (${kind.count})`).join(", ");
}

/** What a matched rule does to this result. */
export function ruleStanding(rule: Pick<MatchedRule, "blocks" | "allowed" | "gate">): Shown {
  if (rule.blocks) return { label: "Blocks this result", mark: "✕", tone: "critical" };
  if (rule.gate && rule.allowed) return { label: "Allowed in this mission", mark: "!", tone: "warning" };
  return { label: "Counts in the score", mark: "·", tone: "neutral" };
}

/** A link is shown only when it is a plain https address. */
export function safeLink(url: string): string | null {
  try {
    const parsed = new URL(url);
    return parsed.protocol === "https:" && !parsed.username && !parsed.password ? parsed.href : null;
  } catch {
    return null;
  }
}

/** How many of the rules matched, in a sentence. */
export function matchedText(checked: Checked): string {
  const all = checked.rules_checked;
  const found = checked.matched.length;
  if (found === 0 && checked.gaps.length === 0)
    return `None of the ${all} rules matched this product's name or category. That is not a clearance.`;
  if (found === 0) return `None of the ${all} rules matched this product's name or category.`;
  return `${found} of the ${all} rules matched this product's name or category.`;
}
