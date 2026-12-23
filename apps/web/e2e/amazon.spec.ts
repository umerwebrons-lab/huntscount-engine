import { expect, test } from "@playwright/test";
import { register, watchErrors } from "./helpers";

const run = Date.now();
const today = new Date().toISOString().slice(0, 10);
const now = new Date().toISOString();

// Stand-in answers with the API's shape. No test talks to Amazon; a real seller account is
// needed to prove the connection, and that check is never pressed here.
const from = { on: today, source: "amazon_sp_api", label: "Amazon Selling Partner API", data_class: "observed" };
const REFRESHED = {
  product: {
    asin: "B0AAAAAAA1",
    marketplace: "US",
    title: "Garlic Press Pro",
    brand: "Zest",
    category: "Kitchen",
    note: "",
    weight_lb: "1",
    length_in: "8.5",
    width_in: "3",
    height_in: "2",
    price: "16.99",
    rating: null,
    review_count: null,
    bsr: 2950,
    monthly_sales: null,
    monthly_revenue: null,
    seller_count: 4,
    revenue_per_review: null,
    figures: { price: from, bsr: from, seller_count: from },
    observed_on: today,
    watchlists: [],
    updated_at: now,
  },
  history: [
    {
      id: 1,
      observed_on: today,
      source: "amazon_sp_api",
      source_label: "Amazon Selling Partner API",
      price: "16.99",
      rating: null,
      review_count: null,
      bsr: 2950,
      monthly_sales: null,
      monthly_revenue: null,
      seller_count: 4,
    },
  ],
  notes: [
    "The rank is in Kitchen & Dining.",
    "The price is the Buy Box price for a new item, shipping included.",
    "Amazon does not publish ratings, review counts or sales through this API, so those figures were not touched.",
  ],
};
const SEARCH = {
  source: {
    provider: "amazon_sp_api",
    name: "Amazon Selling Partner API (your seller account)",
    url: "https://www.amazon.com/s?k=garlic+press",
    retrieved_at: now,
    cached: false,
  },
  data_class: "observed",
  caveats: ["The count is how many items Amazon says match, not a measure of demand."],
  query: "garlic press",
  total: 37,
  items: [
    {
      asin: "B0AAAAAAA1",
      title: "Garlic Press Pro",
      brand: "Zest",
      category: "Kitchen",
      rank: 2950,
      rank_category: "Kitchen & Dining",
      in_catalog: true,
    },
    { asin: "B0AAAAAAA9", title: "Plain press", brand: "", category: "", rank: null, rank_category: "", in_catalog: false },
  ],
};

test("connect an Amazon account, refresh a product and search the catalog", async ({ page }, testInfo) => {
  const errors: string[] = [];
  watchErrors(page, errors);
  page.on("dialog", (dialog) => void dialog.accept());
  const nav = page.getByRole("navigation");

  await page.goto("/");
  await register(page, `amazon-${run}@example.com`);
  await page.getByLabel("Workspace name").fill("Amazon Goods");
  await page.getByRole("button", { name: "Create workspace" }).click();
  await expect(page.getByRole("heading", { name: "Amazon Goods" })).toBeVisible();

  // Before any credential is stored nothing Amazon-related is offered.
  await nav.getByRole("link", { name: "Product Explorer" }).click();
  await page.getByText("Find products in Amazon's catalog").click();
  await expect(page.getByText(/your own seller account, which is not connected yet/)).toBeVisible();

  // Real API: storing credentials encrypts them and makes the source "not checked", not "working".
  await nav.getByRole("link", { name: "Data sources" }).click();
  const accounts = page.getByRole("region", { name: "Your own accounts" });
  await expect(accounts.getByRole("heading", { name: /Amazon Selling Partner API/ })).toBeVisible();
  await expect(accounts.getByText("Needs your credentials")).toBeVisible();
  await accounts.getByLabel("LWA client ID").fill("stand-in-client-id");
  await accounts.getByLabel("LWA client secret").fill("stand-in-client-secret");
  await accounts.getByLabel("Refresh token").fill("stand-in-refresh-token");
  await accounts.getByRole("button", { name: "Save credentials" }).click();
  await expect(accounts.getByText("Not checked yet")).toBeVisible();
  await expect(accounts.getByText(/^Credentials stored/)).toBeVisible();
  await expect(accounts.getByLabel("LWA client secret")).toHaveCount(0);
  await expect(page.getByText("stand-in-client-secret")).toHaveCount(0);
  await expect(page.getByText("0 of 5 sources in use are confirmed working.")).toBeVisible();
  await page.screenshot({ path: testInfo.outputPath("sources-amazon.png"), fullPage: true });

  // A product added by hand has nothing until it is read.
  await nav.getByRole("link", { name: "Product Explorer" }).click();
  await page.getByText("Add one product by its ASIN").click();
  await page.getByLabel("ASIN", { exact: true }).fill("b0aaaaaaa1");
  await page.getByRole("button", { name: "Add product" }).click();
  await expect(page.getByRole("heading", { name: "Untitled product" })).toBeVisible();
  await expect(page.getByText(/^No figures yet\. Record what you read/)).toBeVisible();

  await page.route("**/api/proxy/products/B0AAAAAAA1/refresh", (route) => route.fulfill({ json: REFRESHED }));
  await page.getByRole("button", { name: "Refresh from Amazon" }).click();
  await expect(page.getByText("Read from Amazon just now and recorded as today's figures.")).toBeVisible();
  await expect(page.getByRole("heading", { name: "Garlic Press Pro" })).toBeVisible();
  const read = page.getByRole("list", { name: "What was read from Amazon" });
  await expect(read.getByRole("listitem")).toHaveCount(3);
  await expect(read.getByText(/^Amazon does not publish ratings, review counts or sales/)).toBeVisible();
  const latest = page.getByRole("region", { name: "Latest figures" });
  await expect(latest.getByText("$16.99")).toBeVisible();
  await expect(latest.getByText(/read from Amazon through your seller account$/)).toHaveCount(3);
  await expect(latest.getByText("Not given by any source")).toHaveCount(4);
  await page.screenshot({ path: testInfo.outputPath("product-amazon.png"), fullPage: true });

  // Catalog search: what is already tracked links to its page, the rest can be added.
  await page.route("**/api/proxy/amazon/search*", (route) => route.fulfill({ json: SEARCH }));
  await nav.getByRole("link", { name: "Product Explorer" }).click();
  await page.getByText("Find products in Amazon's catalog").click();
  await page.getByLabel("Words to search Amazon's catalog for").fill("garlic press");
  await page.getByRole("button", { name: "Search Amazon" }).click();
  await expect(page.getByText("Amazon says 37 items match “garlic press”. The first 2 are shown.")).toBeVisible();
  await expect(page.getByRole("link", { name: "In your catalog (Garlic Press Pro)" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Add Plain press" })).toBeVisible();
  await page.screenshot({ path: testInfo.outputPath("explorer-amazon.png"), fullPage: true });

  // Removing the credentials takes the source back to waiting.
  await nav.getByRole("link", { name: "Data sources" }).click();
  await accounts.getByRole("button", { name: "Remove credentials" }).click();
  await expect(accounts.getByText("Needs your credentials")).toBeVisible();
  await expect(page.getByText("0 of 4 sources in use are confirmed working.")).toBeVisible();

  expect(errors).toEqual([]);
});
