import { expect, test, type Page, type Route } from "@playwright/test";
import { register, watchErrors } from "./helpers";

const run = Date.now();

// Answers in the shape the API gives. They stand in for the outside services, so that this
// test never depends on the network; the API's own tests cover the real connectors.
const source = (provider: string, name: string, url: string) => ({
  provider,
  name,
  url,
  retrieved_at: "2026-12-23T15:08:21Z",
  cached: false,
});
const tariffLine = (patch: object) => ({
  hts: "8205.51.30",
  indent: 4,
  description: "Other (including parts)",
  general: "3.7%",
  inherited_from: null,
  general_rate: "0.037",
  additional_rate: null,
  special: "",
  other: "40%",
  units: [],
  footnotes: [],
  see_also: [],
  ...patch,
});
const TARIFF = {
  source: source("usitc_hts", "US tariff schedule (USITC)", "https://hts.usitc.gov/search?query=x"),
  data_class: "observed",
  caveats: ["Additional duties are not in this data.", "Confirm the line with a customs broker."],
  result: {
    query: "garlic press",
    release: "Revision 24 (2026)",
    total: 3,
    lines: [
      tariffLine({ footnotes: ["See 9903.88.03."], see_also: ["9903.88.03"] }),
      tariffLine({
        hts: "8205.51.30.30",
        indent: 5,
        description: "Kitchen and table implements",
        inherited_from: "8205.51.30",
      }),
      tariffLine({
        hts: "8205.51.60.00",
        description: "Of copper",
        general: "$1.509/kg",
        general_rate: null,
      }),
    ],
  },
};
const HEADING = {
  ...TARIFF,
  result: {
    query: "9903.88.03",
    release: "Revision 24 (2026)",
    total: 1,
    lines: [
      tariffLine({
        hts: "9903.88.03",
        indent: 0,
        description: "Articles the product of China, as provided for in U.S. note 20(e)",
        general: "The duty provided in the applicable subheading + 25%",
        general_rate: null,
        additional_rate: "0.25",
      }),
    ],
  },
};
const RECALLS = {
  source: source("cpsc_recalls", "US product recalls (CPSC)", "https://www.cpsc.gov/Recalls"),
  data_class: "observed",
  caveats: ["No result is not a safety clearance."],
  result: {
    query: "garlic press",
    total: 1,
    recalls: [
      {
        number: "24001",
        date: "2023-10-05",
        title: "Garlic presses recalled due to laceration hazard",
        url: "https://www.cpsc.gov/Recalls/2024/example",
        description: "",
        products: ["Garlic press"],
        hazards: ["The handle can break, posing a laceration hazard."],
        remedies: ["Refund"],
        made_in: ["China"],
        units: "About 12,000",
      },
    ],
  },
};
const months = Array.from({ length: 36 }, (_, i) => {
  const month = ((i + 11) % 12) + 1;
  const year = 2023 + Math.floor((i + 11) / 12);
  return { month: `${year}-${String(month).padStart(2, "0")}`, views: month === 12 ? 2400 : 1100 };
});
const INTEREST = {
  source: source(
    "wikimedia_pageviews",
    "Interest over time (Wikipedia page views)",
    "https://en.wikipedia.org/wiki/Garlic_press",
  ),
  data_class: "observed",
  seasonality_class: "derived",
  caveats: ["A proxy for public interest. It is not search volume and not demand on Amazon."],
  alternatives: ["Jessica Garlick"],
  result: {
    article: "Garlic press",
    months,
    seasonality: Array.from({ length: 12 }, (_, i) => ({
      month: i + 1,
      index: i === 11 ? "1.98" : "0.91",
    })),
    peak_months: [12],
  },
};
const FX = {
  source: source("frankfurter", "Exchange rates (Frankfurter, ECB data)", "https://frankfurter.dev"),
  data_class: "observed",
  caveats: ["A reference rate, not the rate your bank will charge."],
  result: { base: "USD", quote: "CNY", rate: "6.7065", date: "2026-12-22" },
};

const json = (route: Route, body: unknown) =>
  route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(body) });

async function standIn(page: Page) {
  await page.route("**/api/proxy/lookups/tariff?*", (route) =>
    json(route, new URL(route.request().url()).searchParams.get("q") === "9903.88.03" ? HEADING : TARIFF),
  );
  await page.route("**/api/proxy/lookups/recalls?*", (route) => json(route, RECALLS));
  await page.route("**/api/proxy/lookups/interest?*", (route) => json(route, INTEREST));
  await page.route("**/api/proxy/lookups/fx?*", (route) => json(route, FX));
}

test("see which sources are in use, check a product, and use a duty rate", async ({ page }, testInfo) => {
  test.setTimeout(120_000);
  const errors: string[] = [];
  watchErrors(page, errors);
  await standIn(page);
  const nav = page.getByRole("navigation");

  await page.goto("/");
  await register(page, `sources-${run}@example.com`);
  await page.getByLabel("Workspace name").fill("Source Goods");
  await page.getByRole("button", { name: "Create workspace" }).click();
  await expect(page.getByRole("heading", { name: "Source Goods" })).toBeVisible();

  // Straight from the real API: nothing is called working before a real call has succeeded.
  await nav.getByRole("link", { name: "Data sources" }).click();
  await expect(page.getByText("0 of 4 sources in use are confirmed working.")).toBeVisible();
  const inUse = page.getByRole("region", { name: "In use" });
  await expect(inUse.getByText("Not checked yet")).toHaveCount(4);
  await expect(inUse.getByText(/^No real call has been made yet/)).toHaveCount(4);
  const accounts = page.getByRole("region", { name: "Your own accounts" });
  await expect(accounts.getByRole("heading", { name: /Amazon Selling Partner API/ })).toBeVisible();
  await expect(accounts.getByText("Needs your credentials")).toBeVisible();
  const off = page.getByRole("region", { name: "Off", exact: true });
  await expect(off.getByRole("heading", { name: "Keepa" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Check all now" })).toBeEnabled();
  await page.screenshot({ path: testInfo.outputPath("sources-light.png"), fullPage: true });

  await nav.getByRole("link", { name: "Product checks" }).click();
  await expect(page.getByRole("heading", { name: "Nothing checked yet" })).toBeVisible();
  await page.getByLabel("Kind of product").fill("garlic press");
  await page.getByRole("button", { name: "Check product" }).click();

  const duty = page.getByRole("region", { name: "Duty rate" });
  await expect(duty.getByText("3 lines for “garlic press”")).toBeVisible();
  await expect(duty.getByRole("row", { name: /8205\.51\.30\.30 .* 3\.7% from 8205\.51\.30/ })).toBeVisible();
  await expect(duty.getByText("Not a plain percentage")).toBeVisible();
  await expect(duty.getByRole("link", { name: "US tariff schedule (USITC)" })).toBeVisible();

  const recalls = page.getByRole("region", { name: "Recalls" });
  await expect(recalls.getByText(/^1 recall with “garlic press”/)).toBeVisible();
  await expect(recalls.getByText("Hazard: The handle can break, posing a laceration hazard.")).toBeVisible();

  const interest = page.getByRole("region", { name: "Interest over time" });
  await expect(interest.getByRole("img", { name: "Line chart of monthly page views" })).toBeVisible();
  await expect(interest.getByText("Busiest: December (1.98× a typical month).")).toBeVisible();
  await expect(interest.getByRole("button", { name: "Jessica Garlick" })).toBeVisible();
  await expect(interest.getByText(/It is not search volume/)).toBeVisible();

  await page.getByRole("button", { name: "Get rate" }).click();
  await expect(page.getByText("1 USD = 6.7065 CNY")).toBeVisible();
  await page.screenshot({ path: testInfo.outputPath("checks-light.png"), fullPage: true });

  await page.getByRole("button", { name: "Switch theme" }).click();
  await page.screenshot({ path: testInfo.outputPath("checks-dark.png"), fullPage: true });
  await page.setViewportSize({ width: 390, height: 844 });
  await expect(interest.getByRole("img", { name: "Line chart of monthly page views" })).toBeVisible();
  await expect
    .poll(() => page.evaluate(() => document.documentElement.scrollWidth))
    .toBeLessThanOrEqual(390);
  await page.screenshot({ path: testInfo.outputPath("checks-phone.png"), fullPage: true });
  await page.setViewportSize({ width: 1280, height: 720 });
  await page.getByRole("button", { name: "Switch theme" }).click();

  // In the Profit Lab a looked-up rate fills the duty rows; added duties are the user's call.
  await nav.getByRole("link", { name: "Profit Lab" }).click();
  await page.getByText("Look up the duty rate in the US tariff schedule").click();
  await page.getByLabel("Tariff code or product words").fill("garlic press");
  await page.getByRole("button", { name: "Find duty rate" }).click();
  await page.getByRole("button", { name: "Use 3.7% from 8205.51.30 as the base duty" }).click();
  await expect(page.getByLabel("Duty 1 rate, percent")).toHaveValue("3.7");
  await expect(page.getByText("Base duty set from 8205.51.30.")).toBeVisible();
  await page.getByRole("button", { name: "Read heading 9903.88.03" }).click();
  await expect(page.getByText(/^Heading 9903\.88\.03: The duty provided/)).toBeVisible();
  await page.getByRole("button", { name: "Add 25% if this applies to my product" }).click();
  await expect(page.getByLabel("Duty 2 rate, percent")).toHaveValue("25");
  await expect(page.getByLabel("Duty 2 type")).toHaveValue("section_301");
  await page.screenshot({ path: testInfo.outputPath("lab-duty.png"), fullPage: true });

  expect(errors).toEqual([]);
});
