import { expect, test } from "@playwright/test";
import { register, watchErrors } from "./helpers";
import { HEADER, KITCHEN, daysAgo, seed } from "./market";

const run = Date.now();
// The same figures for every product, so that only the rules tell them apart.
const FIGURES = "24.99,4.2,180,5200,900,22491.00,2,0.8,8,3,2";
const SHELF = [
  HEADER,
  `B0RUL00001,Kids Lunch Box,Alpha,${KITCHEN},${FIGURES}`,
  `B0RUL00002,Phone Stand,Beta,${KITCHEN},${FIGURES}`,
  `B0RUL00003,Garlic Press,Gamma,${KITCHEN},${FIGURES}`,
  `B0RUL00004,Rechargeable Lamp,Delta,${KITCHEN},${FIGURES}`,
].join("\n");

async function fillMission(page: import("@playwright/test").Page, name: string) {
  await page.getByRole("navigation").getByRole("link", { name: "Research missions" }).click();
  await page.getByRole("link", { name: "New mission" }).click();
  await page.getByLabel("Mission name").fill(name);
  await page.getByLabel("Capital available (USD)").fill("15000");
  await page.getByLabel("Target margin after ads").fill("18");
  await page.getByLabel("Lowest price (USD)").fill("18");
  await page.getByLabel("Highest price (USD)").fill("60");
}

test("a regulated kind of product is blocked until the mission allows it", async ({ page }, testInfo) => {
  test.setTimeout(150_000);
  const errors: string[] = [];
  watchErrors(page, errors);
  const nav = page.getByRole("navigation");

  await page.goto("/");
  await register(page, `rules-${run}@example.com`);
  await page.getByLabel("Workspace name").fill("Rule Goods");
  await page.getByRole("button", { name: "Create workspace" }).click();
  await expect(page.getByRole("heading", { name: "Rule Goods" })).toBeVisible();
  expect(await seed(page, [{ content: SHELF, on: daysAgo(0) }])).toEqual([201, 201, 201, 201]);

  // The rules can be read: each names the regulator's page it was written from.
  await nav.getByRole("link", { name: "Product rules" }).click();
  await expect(page.getByRole("heading", { name: "Product rules", level: 1 })).toBeVisible();
  await expect(page.getByText(/^Rule set v1: 11 rules, as of Dec 24, 2026\./)).toBeVisible();
  await expect(page.getByText(/No match is not a clearance\./)).toBeVisible();
  const blocking = page.getByRole("region", { name: "Kinds a mission must allow" });
  await expect(blocking.getByRole("article")).toHaveCount(8);
  const toys = blocking.getByRole("article").filter({ has: page.getByRole("heading", { name: "Toys", exact: true }) });
  await expect(toys.getByText("Blocks unless allowed")).toBeVisible();
  await expect(toys.getByText("A Children's Product Certificate.")).toBeVisible();
  await expect(toys.getByRole("link", { name: "Toy Safety" })).toHaveAttribute(
    "href",
    "https://www.cpsc.gov/Business--Manufacturing/Business-Education/Toy-Safety",
  );
  await expect(toys.getByText(/read on Dec 23, 2026\./)).toBeVisible();
  const counting = page.getByRole("region", { name: "Kinds that count in the score" });
  await expect(counting.getByRole("article")).toHaveCount(3);
  // A page that gave the scope and not the duty is shown as that, not filled in.
  await expect(
    counting
      .getByRole("article")
      .filter({ hasText: "Things that touch food" })
      .getByText(/The page that was read gives the scope only\./),
  ).toBeVisible();
  const gaps = page.getByRole("region", { name: "What there is no rule for" });
  await expect(gaps.getByRole("article")).toHaveCount(5);
  await expect(
    gaps.getByRole("article").filter({ hasText: "Batteries, mains power and radio" }).getByText("No rule", { exact: true }),
  ).toBeVisible();
  await expect(
    gaps.getByRole("article").filter({ hasText: "California Proposition 65" }).getByText("Not checked for any product"),
  ).toBeVisible();
  await page.screenshot({ path: testInfo.outputPath("rules-light.png"), fullPage: true });

  // A mission that allows nothing: the form says what that will hold back, before it runs.
  await fillMission(page, "Nothing allowed");
  const allow = page.getByRole("group", { name: "Regulated kinds of product to allow" });
  await expect(allow.getByRole("checkbox")).toHaveCount(8);
  await expect(allow.getByRole("checkbox", { checked: true })).toHaveCount(0);
  const before = page.getByRole("region", { name: "Before you start" });
  await expect(
    before.getByText("3 of 4 products that fit have enough evidence to be ranked today."),
  ).toBeVisible();
  await expect(
    before.getByText(
      /1 of the products that fit would be blocked, being of a regulated kind the mission does not allow: Children's products \(1\)\./,
    ),
  ).toBeVisible();
  await page.screenshot({ path: testInfo.outputPath("rules-new-light.png"), fullPage: true });
  await page.getByRole("button", { name: "Start mission" }).click();
  await expect(page.getByRole("heading", { name: "Nothing allowed" })).toBeVisible();

  const result = page.getByRole("region", { name: "Result" });
  await expect(result.getByText("4 products fit your constraints. 3 of them are ranked.")).toBeVisible({
    timeout: 30_000,
  });
  await expect(
    result.getByText(
      "1 product is blocked, being of a regulated kind the mission does not allow: Children's products (1).",
    ),
  ).toBeVisible();
  // Recalls are looked up only through a source that has answered a check in this workspace.
  await expect(
    result.getByText(/^Recalls are not looked up: the recalls source has not answered a check/),
  ).toBeVisible();
  await expect(
    result.getByText(/^Public interest is not read: the page-views source has not answered a check/),
  ).toBeVisible();
  const ranked = result.getByRole("table", { name: "Ranked results, best first" });
  await expect(ranked.getByRole("row")).toHaveCount(4);
  // Same figures, so the order follows the rules: no rule, then one rule, then no count at all.
  await expect(ranked.getByRole("row").nth(1)).toContainText("Phone Stand");
  const others = result.getByRole("table", { name: "Results that are not ranked, and why" });
  const held = others.getByRole("row", { name: /Kids Lunch Box/ });
  await expect(held).toContainText("Blocked");
  await expect(held).toContainText(
    'Its name contains "kid". Children\'s products need third-party testing and a written Children\'s Product Certificate (U.S. Consumer Product Safety Commission). It is ranked only when the mission allows children\'s products.',
  );

  // The blocked result says which rule, why it matched and where the rule was read.
  await held.getByRole("link", { name: "Kids Lunch Box" }).click();
  await expect(page.getByRole("heading", { name: "Kids Lunch Box" })).toBeVisible();
  await expect(page.getByText("Blocked", { exact: true })).toBeVisible();
  const why = page.getByRole("region", { name: "Why it is not ranked" });
  await expect(why).toContainText("It is ranked only when the mission allows children's products.");
  await expect(why).toContainText("A regulated kind of product is ranked only in a mission that allows it.");
  const rules = page.getByRole("region", { name: "Product rules" });
  await expect(rules.getByText("2 of the 11 rules matched this product's name or category.")).toBeVisible();
  const children = rules.getByRole("article").filter({ hasText: "Children's products" });
  await expect(children.getByText("Blocks this result")).toBeVisible();
  await expect(children.getByText("Matched by the word “kid” in its name.")).toBeVisible();
  await expect(children.getByText("Third-party testing.")).toBeVisible();
  await expect(children.getByRole("link", { name: "Children's Products" })).toHaveAttribute(
    "href",
    "https://www.cpsc.gov/Business--Manufacturing/Business-Education/childrens-products",
  );
  await expect(
    rules.getByRole("article").filter({ hasText: "Things that touch food" }).getByText("Counts in the score"),
  ).toBeVisible();
  await rules.getByText("What this check does not cover").click();
  await expect(rules.getByText("Amazon's own rules.")).toBeVisible();
  await expect(rules.getByRole("link", { name: "All 11 rules and where each was read" })).toHaveAttribute(
    "href",
    "/product-rules",
  );
  await page.screenshot({ path: testInfo.outputPath("rules-blocked-light.png"), fullPage: true });
  await page.setViewportSize({ width: 390, height: 844 });
  await page.evaluate(() => (document.documentElement.dataset.theme = "dark"));
  await page.screenshot({ path: testInfo.outputPath("rules-blocked-dark-390.png"), fullPage: true });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  await page.setViewportSize({ width: 1280, height: 720 });
  await page.evaluate(() => (document.documentElement.dataset.theme = "light"));

  // No rule matched the phone stand, and the page does not call that a clearance.
  await page.getByRole("link", { name: "Nothing allowed" }).click();
  await ranked.getByRole("link", { name: "Phone Stand" }).click();
  await expect(page.getByRole("heading", { name: "Phone Stand" })).toBeVisible();
  await expect(
    page
      .getByRole("region", { name: "Product rules" })
      .getByText("None of the 11 rules matched this product's name or category. That is not a clearance."),
  ).toBeVisible();

  // The lamp points at rules nobody could read: that part of its score is left unknown.
  await page.getByRole("link", { name: "Nothing allowed" }).click();
  await ranked.getByRole("link", { name: "Rechargeable Lamp" }).click();
  await expect(page.getByRole("heading", { name: "Rechargeable Lamp" })).toBeVisible();
  const lamp = page.getByRole("region", { name: "Product rules" }).getByRole("article");
  await expect(lamp).toHaveCount(1);
  await expect(lamp.getByRole("heading", { name: "Batteries, mains power and radio" })).toBeVisible();
  await expect(lamp).toContainText("Its name contains “rechargeable”.");
  await expect(
    page.getByRole("region", { name: "How the score is made up" }).getByRole("row", { name: /^Compliance/ }),
  ).toContainText("Not known");
  await expect(
    page.getByRole("region", { name: "The case against" }).getByText(/^Its name contains "rechargeable"\. The pages on radio/),
  ).toBeVisible();

  // A second mission allows the kind: the product is ranked, and the rule still stands against it.
  await fillMission(page, "Children allowed");
  await page
    .getByRole("group", { name: "Regulated kinds of product to allow" })
    .getByLabel("Children's products")
    .check();
  await expect(
    before.getByText("4 of 4 products that fit have enough evidence to be ranked today."),
  ).toBeVisible();
  await expect(before.getByText(/would be blocked/)).toHaveCount(0);
  await page.getByRole("button", { name: "Start mission" }).click();
  await expect(page.getByRole("heading", { name: "Children allowed" })).toBeVisible();
  await expect(result.getByText("4 products fit your constraints. All are ranked.")).toBeVisible({
    timeout: 30_000,
  });
  await expect(
    page.getByRole("region", { name: "Constraints" }).getByRole("row", { name: /Regulated kinds allowed/ }),
  ).toContainText("Children's products");
  await expect(ranked.getByRole("row")).toHaveCount(5);
  await ranked.getByRole("link", { name: "Kids Lunch Box" }).click();
  await expect(page.getByRole("heading", { name: "Kids Lunch Box" })).toBeVisible();
  await expect(
    page
      .getByRole("region", { name: "Product rules" })
      .getByRole("article")
      .filter({ hasText: "Children's products" })
      .getByText("Allowed in this mission"),
  ).toBeVisible();
  await expect(
    page
      .getByRole("region", { name: "The case against" })
      .getByText(
        "Rules for children's products may apply to it. What they ask for is not in the cost limit, nor in the time it takes to launch.",
      ),
  ).toBeVisible();

  expect(errors).toEqual([]);
});
