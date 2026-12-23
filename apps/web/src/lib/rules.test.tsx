import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { CheckedRules, RuleBody } from "@/components/research/rules";
import {
  kindsText,
  matchedText,
  readOn,
  ruleLabels,
  ruleStanding,
  safeLink,
  type Checked,
  type MatchedRule,
  type Rule,
  type RuleSet,
} from "./rules";

afterEach(cleanup);

const TOY: Rule = {
  key: "toy",
  label: "Toys",
  regulator: "U.S. Consumer Product Safety Commission",
  source_title: "Toy Safety",
  source_url: "https://www.cpsc.gov/Business--Manufacturing/Business-Education/Toy-Safety",
  read_on: "2026-12-23",
  applies_to: "Any object designed, manufactured, or marketed as a plaything for children under 14 years of age.",
  requires: ["Compliance with the toy safety standard ASTM F963.", "A Children's Product Certificate."],
  note: "",
  gate: true,
};
const FOOD: Rule = {
  key: "food_contact",
  label: "Things that touch food",
  regulator: "U.S. Food and Drug Administration",
  source_title: "Food Ingredients & Packaging",
  source_url: "https://www.fda.gov/food/food-ingredients-packaging",
  read_on: "2026-12-23",
  applies_to: "Substances that come into contact with food.",
  requires: [],
  note: "The page that was read gives the scope only. What a seller must do or show was not on it.",
  gate: false,
};
const matched = (rule: Rule, patch: Partial<MatchedRule> = {}): MatchedRule => ({
  ...rule,
  named: rule.label.toLowerCase(),
  allowed: false,
  blocks: rule.gate,
  word: "toy",
  where: "name",
  evidence: `rule.${rule.key}`,
  ...patch,
});
const checked = (patch: Partial<Checked> = {}): Checked => ({
  rule_set: "v1",
  as_of: "2026-12-24",
  rules_checked: 11,
  matched: [],
  gaps: [],
  standing: [
    { key: "ip", label: "Patents and trade marks", named: "patents or trade marks", text: "No check of patents is made." },
  ],
  ...patch,
});

describe("words for the rules", () => {
  it("writes the day a page was read, and nothing for what is not a date", () => {
    expect(readOn("2026-12-23")).toBe("Dec 23, 2026");
    expect(readOn("soon")).toBe("");
  });

  it("names kinds by their rule and counts the products each holds back", () => {
    const set = { rules: [TOY, FOOD] } as RuleSet;
    expect(ruleLabels(set)).toEqual({ toy: "Toys", food_contact: "Things that touch food" });
    expect(ruleLabels(null)).toEqual({});
    expect(
      kindsText([
        { key: "childrens_product", label: "Children's products", count: 2 },
        { key: "toy", label: "Toys", count: 1 },
      ]),
    ).toBe("Children's products (2), Toys (1)");
  });

  it("says what a matched rule does to the result", () => {
    expect(ruleStanding(matched(TOY))).toMatchObject({ label: "Blocks this result", tone: "critical" });
    expect(ruleStanding(matched(TOY, { allowed: true, blocks: false }))).toMatchObject({
      label: "Allowed in this mission",
      tone: "warning",
    });
    expect(ruleStanding(matched(FOOD))).toMatchObject({ label: "Counts in the score", tone: "neutral" });
  });

  it("never calls no match a clearance", () => {
    expect(matchedText(checked())).toBe(
      "None of the 11 rules matched this product's name or category. That is not a clearance.",
    );
    expect(matchedText(checked({ matched: [matched(TOY), matched(FOOD)] }))).toBe(
      "2 of the 11 rules matched this product's name or category.",
    );
    const gap = { key: "powered", label: "Batteries", named: "batteries", text: "No rule.", word: "usb", where: "name" };
    expect(matchedText(checked({ gaps: [gap] }))).toBe(
      "None of the 11 rules matched this product's name or category.",
    );
  });

  it("links only to a plain https address", () => {
    expect(safeLink("https://www.cpsc.gov/Toy-Safety")).toBe("https://www.cpsc.gov/Toy-Safety");
    expect(safeLink("http://www.cpsc.gov/")).toBeNull();
    expect(safeLink("javascript:alert(1)")).toBeNull();
    expect(safeLink("https://user:secret@example.com/")).toBeNull();
    expect(safeLink("not a link")).toBeNull();
  });
});

describe("the rules on screen", () => {
  it("shows what the page says is needed, the page itself and the day it was read", () => {
    render(<RuleBody rule={TOY} />);
    expect(screen.getByText(TOY.applies_to)).toBeTruthy();
    expect(screen.getAllByRole("listitem").map((item) => item.textContent)).toEqual(TOY.requires);
    const link = screen.getByRole("link", { name: "Toy Safety" });
    expect(link.getAttribute("href")).toBe(TOY.source_url);
    expect(link.getAttribute("rel")).toBe("noreferrer noopener");
    expect(screen.getByText(/read on Dec 23, 2026\./)).toBeTruthy();
  });

  it("says so when the page gave the scope and not the duty", () => {
    render(<RuleBody rule={FOOD} />);
    expect(screen.getByText(/The page that was read gives the scope only\./)).toBeTruthy();
    expect(screen.queryAllByRole("listitem")).toHaveLength(0);
  });

  it("shows a page that is not a safe link as words", () => {
    render(<RuleBody rule={{ ...TOY, source_url: "javascript:alert(1)" }} />);
    expect(screen.queryByRole("link")).toBeNull();
    expect(screen.getByText(/Toy Safety/)).toBeTruthy();
  });

  it("lists each matched rule with the word that matched and what it does", () => {
    const gap = {
      key: "powered",
      label: "Batteries, mains power and radio",
      named: "batteries, mains power and radio",
      text: "This rule set has no rule for products with a battery, a plug or a radio.",
      word: "usb",
      where: "name",
    };
    render(<CheckedRules checked={checked({ matched: [matched(TOY), matched(FOOD, { word: "spoon" })], gaps: [gap] })} />);
    expect(screen.getByText("2 of the 11 rules matched this product's name or category.")).toBeTruthy();
    const toy = screen.getByRole("heading", { name: "Toys" }).closest("article")!;
    expect(within(toy).getByText("Blocks this result")).toBeTruthy();
    expect(within(toy).getByText("Matched by the word “toy” in its name.")).toBeTruthy();
    const food = screen.getByRole("heading", { name: "Things that touch food" }).closest("article")!;
    expect(within(food).getByText("Counts in the score")).toBeTruthy();
    expect(within(food).getByText("Matched by the word “spoon” in its name.")).toBeTruthy();
    const missing = screen.getByRole("heading", { name: "Batteries, mains power and radio" }).closest("article")!;
    expect(within(missing).getByText("No rule")).toBeTruthy();
    expect(missing.textContent).toContain("Its name contains “usb”.");
    expect(missing.textContent).toContain("the compliance part of the score is left unknown");
    // What the check never covers travels with every result.
    expect(screen.getByText("Patents and trade marks.")).toBeTruthy();
    expect(screen.getByRole("link", { name: "All 11 rules and where each was read" }).getAttribute("href")).toBe(
      "/product-rules",
    );
  });
});
