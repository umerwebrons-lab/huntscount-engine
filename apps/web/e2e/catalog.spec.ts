import { expect, test } from "@playwright/test";
import { register, watchErrors } from "./helpers";

const run = Date.now();
const day = (offset: number) => new Date(Date.now() - offset * 86_400_000).toISOString().slice(0, 10);

const FIRST = [
  "ASIN,Product Name,Brand,Category,Price,Reviews,Rating,BSR,Monthly Sales,Monthly Revenue,Sellers,Weight",
  'B0AAAAAAA1,Garlic Press Pro,Zest,Kitchen & Dining,$19.99,"1,240",4.5,"#3,210",900,"$17,991.00",3,0.6',
  "B0AAAAAAA2,Silicone Spatula Set,Flip,Kitchen & Dining,12.5,85,4.2,15400,2100,26250,1,0.4",
  "B0AAAAAAA3,Bamboo Cutting Board,,Kitchen & Dining,34,,N/A,-,,,,",
  "NOTANASIN,Broken row,X,Y,1,1,1,1,1,1,1,1",
].join("\n");
const SECOND = "ASIN;Price;Reviews\nB0AAAAAAA1;17.49;1300\n";

test("import files, explore, track a product, compare and hand over to the Profit Lab", async ({
  page,
}, testInfo) => {
  test.setTimeout(120_000);
  const errors: string[] = [];
  watchErrors(page, errors);
  page.on("dialog", (dialog) => void dialog.accept());
  const nav = page.getByRole("navigation");

  await page.goto("/");
  await register(page, `catalog-${run}@example.com`);
  await page.getByLabel("Workspace name").fill("Catalog Goods");
  await page.getByRole("button", { name: "Create workspace" }).click();
  await expect(page.getByRole("heading", { name: "Catalog Goods" })).toBeVisible();

  // Nothing is in the catalog until the person loads it.
  await nav.getByRole("link", { name: "Product Explorer" }).click();
  await expect(page.getByRole("heading", { name: "No products yet" })).toBeVisible();

  // The first file, dated two weeks ago. Columns are matched by heading and confirmed by eye.
  await page.getByRole("link", { name: "Import a file" }).click();
  await expect(page.getByRole("heading", { name: "Import a product file" })).toBeVisible();
  await page
    .getByLabel("CSV file")
    .setInputFiles({ name: "tool-export.csv", mimeType: "text/csv", buffer: Buffer.from(FIRST) });
  await expect(page.getByText("tool-export.csv has 4 rows and 12 columns.")).toBeVisible();
  await expect(page.getByLabel(/^ASIN/)).toHaveValue("ASIN");
  await expect(page.getByLabel("Title", { exact: true })).toHaveValue("Product Name");
  await expect(page.getByLabel("Best Sellers Rank")).toHaveValue("BSR");
  await expect(page.getByLabel("Length (in)")).toHaveValue("");
  await expect(page.getByLabel("Where the figures are from")).toHaveValue("tool-export");
  await page.getByLabel("Where the figures are from").fill("Research tool export");
  await page.getByLabel("Date the figures were true").fill(day(14));
  await page.screenshot({ path: testInfo.outputPath("import-light.png"), fullPage: true });
  await page.getByRole("button", { name: "Import 4 rows" }).click();
  await expect(
    page.getByText("3 new products, 0 already in the catalog and updated, 1 row skipped."),
  ).toBeVisible();
  await expect(page.getByText("Line 5: ASIN is not a 10-character ASIN")).toBeVisible();

  await page.getByRole("link", { name: "See the products" }).click();
  await expect(page.getByText("3 products", { exact: true })).toBeVisible();
  const press = page.getByRole("row", { name: /Garlic Press Pro/ });
  await expect(press.getByText("$19.99")).toBeVisible();
  await expect(press.getByText("#3,210")).toBeVisible();
  await expect(press.getByText("$14.51")).toBeVisible();
  // A figure the file did not give stays a dash.
  await expect(page.getByRole("row", { name: /Bamboo Cutting Board/ }).getByText("—")).toHaveCount(7);
  await page.screenshot({ path: testInfo.outputPath("explorer-light.png"), fullPage: true });

  // Sorting, a filter and a preset.
  await page.getByRole("button", { name: "Price", exact: true }).click();
  await expect(page.locator("tbody tr").first()).toContainText("Bamboo Cutting Board");
  await page.getByLabel("Reviews to").fill("abc");
  await expect(page.getByText("Enter a whole number")).toBeVisible();
  await expect(page.getByRole("button", { name: "Apply filters" })).toBeDisabled();
  await page.getByLabel("Reviews to").fill("200");
  await page.getByRole("button", { name: "Apply filters" }).click();
  await expect(page.getByText("1 product matches")).toBeVisible();
  await expect(page.getByRole("row", { name: /Silicone Spatula Set/ })).toBeVisible();
  await expect(press).toHaveCount(0);
  await page.getByRole("button", { name: "Clear filters" }).click();
  await expect(page.getByText("3 products", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: /^Few reviews, real revenue/ }).click();
  await expect(page.getByText("1 product matches")).toBeVisible();
  await expect(page.getByLabel("Revenue a month from")).toHaveValue("5000");
  await page.getByRole("button", { name: "Clear filters" }).click();

  // A newer file, semicolon separated, moves the price and leaves the older rank in place.
  await page.getByRole("link", { name: "Import a file" }).click();
  await page
    .getByLabel("CSV file")
    .setInputFiles({ name: "this-week.csv", mimeType: "text/csv", buffer: Buffer.from(SECOND) });
  await expect(page.getByText("this-week.csv has 1 row and 3 columns.")).toBeVisible();
  await page.getByRole("button", { name: "Import 1 row" }).click();
  await expect(
    page.getByText("0 new products, 1 already in the catalog and updated, 0 rows skipped."),
  ).toBeVisible();
  await expect(page.getByRole("row", { name: /this-week\.csv/ })).toBeVisible();

  await nav.getByRole("link", { name: "Product Explorer" }).click();
  await page.getByRole("link", { name: "Garlic Press Pro" }).click();
  await expect(page.getByRole("heading", { name: "Garlic Press Pro" })).toBeVisible();
  const latest = page.getByRole("region", { name: "Latest figures" });
  await expect(latest.getByText("$17.49")).toBeVisible();
  await expect(latest.getByText("#3,210")).toBeVisible();
  await expect(latest.getByText(/^Research tool export, .*an estimate, not a measured figure$/)).toHaveCount(2);
  await expect(page.getByText(/^Down from \$19\.99 on .* to \$17\.49 on /)).toBeVisible();
  await expect(page.getByRole("img", { name: "Line chart of Price over time" })).toBeVisible();
  await expect(page.getByText(/^One reading so far: #3,210 on /)).toBeVisible();

  // Record today's rank by hand: the product now has a rank history too.
  await page.getByLabel("Price", { exact: true }).fill("abc");
  await expect(page.getByText("Enter an amount such as 19.99")).toBeVisible();
  await page.getByLabel("Price", { exact: true }).fill("");
  await page.getByLabel("Best Sellers Rank").fill("2900");
  await page.getByRole("button", { name: "Record figures" }).click();
  await expect(page.getByText(/^Recorded the figures for /)).toBeVisible();
  await expect(page.getByRole("img", { name: "Line chart of Best Sellers Rank over time" })).toBeVisible();
  await expect(latest.getByText("#2,900")).toBeVisible();
  await expect(page.getByRole("row", { name: /Entered by hand/ })).toBeVisible();
  await page.screenshot({ path: testInfo.outputPath("product-light.png"), fullPage: true });

  // Watchlists group products; the explorer adds to them and filters by them.
  await nav.getByRole("link", { name: "Watchlists" }).click();
  await page.getByLabel("New watchlist name").fill("Shortlist");
  await page.getByRole("button", { name: "Create watchlist" }).click();
  await expect(page.getByRole("heading", { name: "Shortlist" })).toBeVisible();
  await nav.getByRole("link", { name: "Product Explorer" }).click();
  await page.getByRole("checkbox", { name: /Select Garlic Press Pro/ }).check();
  await expect(page.getByText("Select 2 to 6 to compare")).toBeVisible();
  await page.getByRole("checkbox", { name: /Select Silicone Spatula Set/ }).check();
  await page.getByLabel("Watchlist to add to").selectOption({ label: "Shortlist" });
  await page.getByRole("button", { name: "Add", exact: true }).click();
  await expect(page.getByText("Added 2 products to “Shortlist”.")).toBeVisible();

  await page.getByRole("checkbox", { name: /Select Garlic Press Pro/ }).check();
  await page.getByRole("checkbox", { name: /Select Silicone Spatula Set/ }).check();
  await page.getByRole("link", { name: "Compare", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Compare products" })).toBeVisible();
  const perReview = page.getByRole("row", { name: /^Revenue a month per review/ });
  await expect(perReview.getByText("$308.82")).toBeVisible();
  await expect(page.getByRole("columnheader", { name: /Silicone Spatula Set/ })).toBeVisible();
  await page.screenshot({ path: testInfo.outputPath("compare-light.png"), fullPage: true });

  await nav.getByRole("link", { name: "Watchlists" }).click();
  await expect(page.getByText("2 products", { exact: true })).toBeVisible();
  await page.getByRole("link", { name: "View products in Shortlist" }).click();
  await expect(page.getByText("2 products match")).toBeVisible();

  // The CSV import is listed as the person's own data, not as a live source.
  await nav.getByRole("link", { name: "Data sources" }).click();
  const own = page.getByRole("region", { name: "Your own data" });
  await expect(own.getByRole("heading", { name: /CSV import/ })).toBeVisible();
  await expect(own.getByText("Manual import")).toBeVisible();

  // Phone width, dark theme: nothing may push the page wider than the screen.
  await nav.getByRole("link", { name: "Product Explorer" }).click();
  await page.getByRole("button", { name: "Switch theme" }).click();
  await page.setViewportSize({ width: 390, height: 844 });
  await expect(page.getByRole("row", { name: /Garlic Press Pro/ })).toBeVisible();
  await expect
    .poll(() => page.evaluate(() => document.documentElement.scrollWidth))
    .toBeLessThanOrEqual(390);
  await page.screenshot({ path: testInfo.outputPath("explorer-phone-dark.png"), fullPage: true });
  await page.getByRole("link", { name: "Garlic Press Pro" }).click();
  await expect(page.getByRole("img", { name: "Line chart of Price over time" })).toBeVisible();
  await expect
    .poll(() => page.evaluate(() => document.documentElement.scrollWidth))
    .toBeLessThanOrEqual(390);
  await page.screenshot({ path: testInfo.outputPath("product-phone-dark.png"), fullPage: true });

  // The product's price, size and weight start a Profit Lab model; costs stay the person's to enter.
  await page.setViewportSize({ width: 1280, height: 900 });
  await page.getByRole("button", { name: "Start a Profit Lab model" }).click();
  await expect(page.getByRole("heading", { name: "Profit Lab" })).toBeVisible();
  await expect(page.getByLabel("Selling price")).toHaveValue("17.49");
  await expect(page.getByLabel("Weight")).toHaveValue("0.6");
  await expect(page.getByLabel("Manufacturing")).toHaveValue("");

  expect(errors).toEqual([]);
});
