import { readFileSync } from "node:fs";
import { expect, test } from "@playwright/test";
import { register, watchErrors } from "./helpers";

const run = Date.now();
const daysAgo = (days: number) => new Date(Date.now() - days * 86_400_000).toISOString().slice(0, 10);

const HEADER =
  "ASIN,Product Name,Brand,Category,Price,Rating,Reviews,BSR,Monthly Sales,Monthly Revenue,Sellers,Weight,Length,Width,Height";
const KITCHEN = "Kitchen & Dining";
const NOW = [
  HEADER,
  `B0OPP00001,Garlic Press,Alpha,${KITCHEN},24.99,4.2,180,5200,900,22491.00,2,0.8,8,3,2`,
  `B0OPP00002,Spatula Set,Beta,${KITCHEN},19.99,4.6,2400,1500,2500,49975.00,1,1.0,12,4,2`,
  `B0OPP00003,Cutting Board,Gamma,${KITCHEN},34.00,4.4,650,8000,600,20400.00,1,3.5,16,11,1`,
  `B0OPP00004,Mini Whisk,Delta,${KITCHEN},18.50,4.0,90,12000,300,5550.00,3,0.3,9,2,2`,
  `B0OPP00005,Salt Mill,Alpha,${KITCHEN},29.00,4.3,320,4000,700,20300.00,1,1.1,9,3,3`,
  `B0OPP00006,Tea Infuser,,${KITCHEN},21.00,,,,,,,,,,`,
  `B0OPP00007,Stock Pot,Epsilon,${KITCHEN},18.00,4.1,45,30000,120,2160.00,1,12,20,16,10`,
  "B0OPP00008,Dog Leash,Zeta,Pet Supplies,22.00,4.5,800,2000,1500,33000.00,6,0.5,6,4,2",
].join("\n");
// Two earlier readings of the garlic press from the same tool: a history to measure.
const EARLIER = [HEADER, `B0OPP00001,Garlic Press,Alpha,${KITCHEN},26.99,4.2,150,5600,800,,2,,,,`].join("\n");
const EARLIEST = [HEADER, `B0OPP00001,Garlic Press,Alpha,${KITCHEN},25.99,4.1,120,6000,700,,2,,,,`].join("\n");
const MAPPING = {
  asin: "ASIN",
  title: "Product Name",
  brand: "Brand",
  category: "Category",
  price: "Price",
  rating: "Rating",
  review_count: "Reviews",
  bsr: "BSR",
  monthly_sales: "Monthly Sales",
  monthly_revenue: "Monthly Revenue",
  seller_count: "Sellers",
  weight_lb: "Weight",
  length_in: "Length",
  width_in: "Width",
  height_in: "Height",
};

// Fee tables small enough to work by hand, in force on any date. They are the test's own:
// nothing here claims to be Amazon's rates.
const TABLES = [
  {
    kind: "fba_fulfilment",
    name: "Test fulfilment fees",
    data: {
      dimensional_divisor: "139",
      size_tiers: [
        {
          key: "standard",
          label: "Standard",
          max_weight_lb: "20",
          max_longest_in: "18",
          max_median_in: "14",
          max_shortest_in: "8",
        },
        { key: "bulky", label: "Bulky", max_weight_lb: "50", storage_class: "oversize" },
      ],
      rates: [
        { size_tier: "standard", weight_max_lb: "1", fee: "4.00" },
        { size_tier: "standard", weight_max_lb: "20", fee: "6.00" },
        { size_tier: "bulky", fee: "16.00" },
      ],
    },
  },
  {
    kind: "referral",
    name: "Test referral fees",
    data: {
      categories: [
        ["home_kitchen", "Home and Kitchen"],
        ["everything_else", "Everything"],
      ].map(([key, label]) => ({ key, label, tiers: [{ up_to: null, rate: "0.15" }], minimum: "0.30" })),
    },
  },
  {
    kind: "storage",
    name: "Test storage fees",
    data: {
      rates: ["standard", "oversize"].map((storage_class) => ({
        storage_class,
        months: [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12],
        per_cubic_foot: "1.728",
      })),
    },
  },
];

// The figures asserted here are worked by hand in the API's own tests: at $24.99, 8 x 3 x 2 in
// and 0.8 lb, with these tables and the default plan, the garlic press may cost $8.81 to land.
test("rank what a mission finds, read why, and take the report away", async ({ page }, testInfo) => {
  test.setTimeout(150_000);
  const errors: string[] = [];
  watchErrors(page, errors);
  const nav = page.getByRole("navigation");

  await page.goto("/");
  await register(page, `ranked-${run}@example.com`);
  await page.getByLabel("Workspace name").fill("Ranked Goods");
  await page.getByRole("button", { name: "Create workspace" }).click();
  await expect(page.getByRole("heading", { name: "Ranked Goods" })).toBeVisible();

  const sent = await page.evaluate(
    async ({ tables, files, mapping }) => {
      const headers = { "Content-Type": "application/json", "X-Org-Id": localStorage.getItem("hs-org") ?? "" };
      const statuses: number[] = [];
      for (const table of tables) {
        const response = await fetch("/api/proxy/reference-tables", {
          method: "POST",
          headers,
          body: JSON.stringify({
            ...table,
            version: "test",
            effective_from: "2020-01-01",
            source_url: "https://example.com/fees",
          }),
        });
        statuses.push(response.status);
      }
      for (const file of files) {
        const response = await fetch("/api/proxy/imports", {
          method: "POST",
          headers,
          body: JSON.stringify({
            filename: "products.csv",
            content: file.content,
            mapping,
            source_label: "Tool export",
            observed_on: file.on,
          }),
        });
        statuses.push(response.status);
      }
      return statuses;
    },
    {
      tables: TABLES,
      files: [
        { content: EARLIEST, on: daysAgo(100) },
        { content: EARLIER, on: daysAgo(45) },
        { content: NOW, on: daysAgo(0) },
      ],
      mapping: MAPPING,
    },
  );
  expect(sent).toEqual([201, 201, 201, 201, 201, 201]);

  await nav.getByRole("link", { name: "Research missions" }).click();
  await page.getByRole("link", { name: "New mission" }).click();
  await page.getByLabel("Mission name").fill("Kitchen ranked");
  await page.getByLabel("Capital available (USD)").fill("15000");
  await page.getByLabel("Target margin after ads").fill("18");
  await page.getByLabel("Lowest price (USD)").fill("18");
  await page.getByLabel("Highest price (USD)").fill("60");
  await page.getByRole("group", { name: "Only these categories" }).getByLabel(KITCHEN).check();

  // A planning figure that makes no sense is refused on its own field.
  await page.getByLabel("Units in a first order").fill("0");
  await page.getByRole("button", { name: "Start mission" }).click();
  await expect(page.getByText("A whole number from 1 to 1,000,000, or leave it empty.")).toBeVisible();
  await page.getByLabel("Units in a first order").fill("");
  await expect(page.getByRole("radio", { name: /^Balanced/ })).toBeChecked();

  // Before anything runs, the form says how many results could be ranked and on which defaults.
  const before = page.getByRole("region", { name: "Before you start" });
  await expect(
    before.getByText("7 of 8 products in your catalog fit the categories and price band today."),
  ).toBeVisible();
  await expect(
    before.getByText("5 of 7 products that fit have enough evidence to be ranked today."),
  ).toBeVisible();
  await expect(
    before.getByText(/Defaults will be used for advertising, the first order and returns\./),
  ).toBeVisible();
  await expect(before.getByText(/Nothing can be ranked yet/)).toHaveCount(0);
  await expect(before.getByText(/Scores use the profile v1-uncalibrated\./)).toBeVisible();
  await page.screenshot({ path: testInfo.outputPath("ranked-new-light.png"), fullPage: true });

  await page.getByRole("button", { name: "Start mission" }).click();
  await expect(page.getByRole("heading", { name: "Kitchen ranked" })).toBeVisible();

  const result = page.getByRole("region", { name: "Result" });
  await expect(result.getByText("7 products fit your constraints. 5 of them are ranked.")).toBeVisible({
    timeout: 30_000,
  });
  await expect(result.getByText("8 screened · 7 fit")).toBeVisible();
  const ranked = result.getByRole("table", { name: "Ranked results, best first" });
  await expect(ranked.getByRole("row")).toHaveCount(6);
  await expect(ranked.getByRole("row").nth(1).getByRole("cell").first()).toHaveText("1");
  const press = ranked.getByRole("row", { name: /Garlic Press/ });
  await expect(press).toContainText("$8.81");
  await expect(press).toContainText("$24.99");
  await expect(press).toContainText("900");
  // A result can hold up and still carry notes: the table says how heavy the doubts are.
  await expect(press).toContainText("Holds up");
  await expect(press).toContainText(/\d caution(s)?, \d+ notes?|\d+ notes?/);
  // What is not ranked says why, in its own table.
  const others = result.getByRole("table", { name: "Results that are not ranked, and why" });
  await expect(others.getByRole("row", { name: /Tea Infuser/ })).toContainText("Needs more evidence");
  await expect(others.getByRole("row", { name: /Stock Pot/ })).toContainText("Left out");
  // The pet product is outside the mission's categories and was never scored.
  await expect(result.getByText("Dog Leash")).toHaveCount(0);
  const steps = page.getByRole("region", { name: "Steps" });
  await expect(steps.getByText("Done", { exact: true })).toHaveCount(5);
  await expect(
    steps.getByText("Work out demand, competition and what each product may cost", { exact: true }),
  ).toBeVisible();
  await expect(steps.getByText("Look for reasons each result could be wrong", { exact: true })).toBeVisible();
  await page.screenshot({ path: testInfo.outputPath("ranked-run-light.png"), fullPage: true });
  await page.evaluate(() => (document.documentElement.dataset.theme = "dark"));
  // On a phone the cost limit stays on screen and the reason has the width of the table.
  // Neither table needs sideways scrolling: what a phone shows is all there is to read.
  // The narrowest phone is checked as well, so that wider letters on another system still fit.
  for (const width of [320, 390]) {
    await page.setViewportSize({ width, height: 844 });
    for (const [name, table] of [["ranked", ranked], ["not ranked", others]] as const)
      expect(
        await table.evaluate((el) => el.parentElement!.scrollWidth - el.parentElement!.clientWidth),
        `pixels the ${name} table runs past a ${width}px screen`,
      ).toBeLessThanOrEqual(0);
  }
  await expect(ranked.getByRole("columnheader", { name: "Highest landed cost" })).toBeVisible();
  await expect(ranked.getByRole("columnheader", { name: "Price" })).toBeHidden();
  await expect(others.getByRole("columnheader", { name: "Why it is not ranked" })).toBeHidden();
  await expect(others.getByRole("columnheader", { name: "State" })).toBeHidden();
  await expect(others.getByRole("cell", { name: /^Needs more evidence Not enough is known about demand/ })).toBeVisible();
  await page.screenshot({ path: testInfo.outputPath("ranked-run-dark-390.png"), fullPage: true });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  await page.setViewportSize({ width: 1280, height: 720 });
  await page.evaluate(() => (document.documentElement.dataset.theme = "light"));

  // One result: the cost limit, the score and its parts, the case against, and the evidence.
  await press.getByRole("link", { name: "Garlic Press" }).click();
  await expect(page.getByRole("heading", { name: "Garlic Press" })).toBeVisible();
  await expect(page.getByText(/^Ranked \d$/)).toBeVisible();
  const cost = page.getByRole("region", { name: "What the product may cost" });
  await expect(cost.getByText("$8.81", { exact: true })).toBeVisible();
  await expect(cost).toContainText("still leave 18% after ads at $24.99");
  await expect(cost).toContainText("That is 35% of the price");
  await expect(cost).toContainText("At that cost a unit earns $4.51");
  await expect(cost).toContainText("It is a limit, not a quote");
  await expect(cost.getByRole("row", { name: /The product, landed: at most/ })).toContainText("−$8.81");
  await expect(cost.getByRole("row", { name: /Amazon referral fee/ })).toContainText("−$3.75");
  await expect(cost.getByRole("row", { name: /Profit after ads/ })).toContainText("$4.51");
  await expect(cost.getByRole("row", { name: /A first order of 500 units/ })).toContainText(
    "$4,405.00, 29% of your capital",
  );
  await expect(cost.getByRole("row", { name: /Referral fee category/ })).toContainText(
    'Home and Kitchen: matched from the catalog\'s category "Kitchen & Dining"',
  );
  await expect(cost.getByRole("row", { name: /^Storage counted/ })).toContainText("One month");

  const score = page.getByRole("region", { name: "Score", exact: true });
  await expect(score.getByRole("meter", { name: "Score" })).toHaveAttribute(
    "aria-valuetext",
    /^\d+(\.\d)? out of 100\. Between \d+(\.\d)? and \d+(\.\d)? once what is not known becomes known\.$/,
  );
  await expect(score.getByText(/Scores use the profile v1-uncalibrated/)).toBeVisible();
  const parts = page.getByRole("region", { name: "How the score is made up" });
  // No supplier has quoted and nothing checks compliance yet: both are shown as unknown.
  await expect(parts.getByRole("row", { name: /^Sourcing/ })).toContainText("Not known");
  await expect(parts.getByRole("row", { name: /^Compliance/ })).toContainText("Not known");
  await expect(parts.getByRole("row", { name: /^Demand/ })).not.toContainText("Not known");
  await parts.getByText("The figures behind each part").click();
  await expect(parts.getByRole("row", { name: /Best quote against the highest landed cost/ })).toContainText(
    "Not known",
  );

  const against = page.getByRole("region", { name: "The case against" });
  await expect(
    against.getByText(
      "The fees come from tables that have not been confirmed against Amazon's own pages. Confirm them under Reference data.",
    ),
  ).toBeVisible();
  await expect(against.getByText("Caution", { exact: true }).first()).toBeVisible();
  const plan = page.getByRole("region", { name: "Your plan" });
  await expect(plan.getByRole("row", { name: /Units in a first order/ })).toContainText("500 (default)");
  await expect(plan.getByRole("row", { name: /Capital available/ })).toContainText("$15,000.00");
  await expect(page.getByRole("region", { name: "Kitchen & Dining in your catalog" })).toContainText(
    "These describe the products you have loaded, not the whole of Amazon.",
  );

  // A sentence leads to the rows of evidence it rests on.
  const evidence = page.getByRole("region", { name: "Evidence" });
  await expect(evidence.getByRole("row", { name: /Highest landed cost/ }).first()).toContainText("$8.81");
  await page.getByRole("region", { name: "What was found" }).getByRole("link").first().click();
  await expect(page).toHaveURL(/#evidence-/);
  await page.screenshot({ path: testInfo.outputPath("opportunity-light.png"), fullPage: true });
  await page.setViewportSize({ width: 390, height: 844 });
  await page.evaluate(() => (document.documentElement.dataset.theme = "dark"));
  await page.screenshot({ path: testInfo.outputPath("opportunity-dark-390.png"), fullPage: true });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  await page.setViewportSize({ width: 1280, height: 720 });
  await page.evaluate(() => (document.documentElement.dataset.theme = "light"));

  // The report: one page that reads top to bottom, and a file a spreadsheet can open.
  await page.getByRole("link", { name: "Kitchen ranked" }).click();
  await result.getByRole("link", { name: "Open the report" }).click();
  await expect(page.getByRole("heading", { name: "Kitchen ranked" })).toBeVisible();
  await expect(page.getByText("Research report · Ranked Goods")).toBeVisible();
  await expect(page.getByRole("heading", { name: "What this report is not" })).toBeVisible();
  const asked = page.getByRole("region", { name: "What was asked" });
  await expect(asked.getByRole("row", { name: /Price band/ })).toContainText("$18.00 to $60.00");
  await expect(asked.getByRole("row", { name: /Units in a first order/ })).toContainText("500 (default)");
  const reported = page.getByRole("region", { name: "Ranked results" });
  await expect(reported.getByRole("row", { name: /Garlic Press/ })).toContainText("$8.81");
  await expect(reported.getByRole("article")).toHaveCount(5);
  await expect(reported.getByRole("article").filter({ hasText: "Garlic Press" })).toContainText(
    "Highest landed cost $8.81; at that cost a unit earns $4.51 and a first order costs $4,405.00.",
  );
  // What stands against every result is said once, not under each of the five.
  await expect(reported.getByRole("heading", { name: "The case against every result above" })).toBeVisible();
  await expect(
    page.getByText(
      "The fees come from tables that have not been confirmed against Amazon's own pages. Confirm them under Reference data.",
    ),
  ).toHaveCount(1);
  // The spatula set alone has a doubt of its own: a listing with that many reviews is hard to catch.
  await expect(reported.getByRole("article").filter({ hasText: "Spatula Set" })).toContainText(
    "The case against this one",
  );
  const unranked = page.getByRole("region", { name: "Not ranked" });
  await expect(unranked.getByRole("listitem").filter({ hasText: "Tea Infuser" })).toContainText(
    "Needs more evidence.",
  );
  await expect(unranked.getByRole("listitem").filter({ hasText: "Stock Pot" })).toContainText("Left out.");
  await page.screenshot({ path: testInfo.outputPath("report-light.png"), fullPage: true });

  const [download] = await Promise.all([
    page.waitForEvent("download"),
    page.getByRole("button", { name: "Download for a spreadsheet" }).click(),
  ]);
  expect(download.suggestedFilename()).toMatch(/^hunt-scout-report-\d{4}-\d{2}-\d{2}-[0-9a-f]{8}\.csv$/);
  const file = readFileSync(await download.path());
  // The byte order mark survives the trip, so a spreadsheet reads the file as UTF-8.
  expect([...file.subarray(0, 3)]).toEqual([0xef, 0xbb, 0xbf]);
  const text = file.toString("utf8");
  expect(text).toContain("Garlic Press");
  expect(text).toContain("8.81");
  expect(text.trim().split("\r\n")).toHaveLength(8);

  // On paper: no navigation, no buttons, and white whatever the theme on screen.
  await page.evaluate(() => (document.documentElement.dataset.theme = "dark"));
  await page.emulateMedia({ media: "print" });
  await expect(nav).toBeHidden();
  await expect(page.getByRole("button", { name: "Print or save as PDF" })).toBeHidden();
  await expect(page.getByRole("heading", { name: "Kitchen ranked" })).toBeVisible();
  expect(await page.evaluate(() => getComputedStyle(document.body).backgroundColor)).toBe("rgb(255, 255, 255)");
  await page.screenshot({ path: testInfo.outputPath("report-print.png"), fullPage: true });
  await page.emulateMedia({ media: null });
  await page.evaluate(() => (document.documentElement.dataset.theme = "light"));

  expect(errors).toEqual([]);
});
