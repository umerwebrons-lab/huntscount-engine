import { expect, test } from "@playwright/test";
import { register, watchErrors } from "./helpers";

const run = Date.now();

test("set up fee tables, model a product, save and reopen it", async ({ page }, testInfo) => {
  test.setTimeout(120_000);
  const errors: string[] = [];
  watchErrors(page, errors);
  page.on("dialog", (dialog) => void dialog.accept());
  const nav = page.getByRole("navigation");

  await page.goto("/");
  await register(page, `lab-${run}@example.com`);
  await page.getByLabel("Workspace name").fill("Lab Goods");
  await page.getByRole("button", { name: "Create workspace" }).click();
  await expect(page.getByRole("heading", { name: "Lab Goods" })).toBeVisible();

  // Fee tables start empty; starter tables arrive as drafts and are confirmed by a person.
  await nav.getByRole("link", { name: "Reference data" }).click();
  await expect(page.getByText("No tables yet.")).toBeVisible();
  await page.getByRole("button", { name: /^Add all \d+ as drafts$/ }).click();
  await expect(page.getByText("Every starter table is already in this workspace.")).toBeVisible();
  const referral = page.getByRole("row", { name: /Referral fees/ });
  await expect(referral.getByText("Draft, not confirmed")).toBeVisible();
  await referral.getByRole("button", { name: "Confirm" }).click();
  await expect(referral.getByText("Confirmed", { exact: true })).toBeVisible();
  await expect(referral.getByRole("button", { name: "Edit" })).toHaveCount(0);
  await page.screenshot({ path: testInfo.outputPath("reference-light.png"), fullPage: true });

  await nav.getByRole("link", { name: "Profit Lab" }).click();
  await expect(page.getByRole("heading", { name: "Nothing to calculate yet" })).toBeVisible();

  // A bad value is reported on its field and no result is shown for it.
  await page.getByLabel("Selling price").fill("abc");
  await expect(page.getByText("Enter a number, for example 12.50")).toBeVisible();

  await page.getByRole("button", { name: "Fill in an example" }).click();
  await expect(page.getByText("Example values.")).toBeVisible();
  // The worked example from the financial specification.
  await expect(page.getByText("$5.71", { exact: true }).first()).toBeVisible();
  await expect(page.getByText("Per unit · 19.1% of the price")).toBeVisible();
  const afterAds = page.getByRole("row", { name: /^Contribution after ads \$/ });
  await expect(afterAds.getByText("$5.7146")).toBeVisible();
  await expect(page.getByRole("heading", { name: "What moves the result most" })).toBeVisible();
  // The example needs more cash in the conservative case than its budget allows.
  await expect(page.getByText("Over your budget.")).toBeVisible();
  await expect(page.getByText(/^Stock runs out in the base case/)).toBeVisible();
  await expect(page.getByRole("img", { name: "Line chart of cumulative cash" })).toBeVisible();

  // Fees from the workspace's tables replace the typed ones and name their source.
  await page.getByLabel("Length").fill("10");
  await page.getByLabel("Width").fill("6");
  await page.getByLabel("Height").fill("2");
  await page.getByLabel("Weight").fill("1.2");
  await page.getByLabel("Fee category").selectOption({ label: "Home and Kitchen" });
  await page.getByRole("button", { name: "Look up fees" }).click();
  await expect(page.getByText(/Referral \$\d+\.\d+ at this price: Home and Kitchen/)).toBeVisible();
  await expect(page.getByText(/Referral fee: 15%/)).toBeVisible();
  await expect(page.getByText(/has not been confirmed against its source/).first()).toBeVisible();

  await page.getByRole("button", { name: "Run simulation" }).click();
  // 2,000 runs plus the cash simulation take a few seconds.
  await expect(page.getByText("Chance a unit loses money")).toBeVisible({ timeout: 30_000 });
  await expect(page.getByRole("img", { name: /^Histogram of contribution after ads/ })).toBeVisible();

  await page.getByLabel("Scenario name").fill("E2E scenario");
  await page.getByRole("button", { name: "Save", exact: true }).click();
  await expect(page.getByText("Saved “E2E scenario”.")).toBeVisible();
  await page.screenshot({ path: testInfo.outputPath("lab-light.png"), fullPage: true });

  // Reopening restores the inputs exactly, including the looked-up referral rule.
  await page.getByRole("button", { name: "Clear" }).click();
  await expect(page.getByLabel("Selling price")).toHaveValue("");
  await page.getByRole("button", { name: "Open E2E scenario" }).click();
  await expect(page.getByLabel("Selling price")).toHaveValue("29.99");
  await expect(page.getByLabel("Length")).toHaveValue("10");
  await expect(page.getByText(/Referral fee: 15%/)).toBeVisible();
  await expect(page.getByText("Editing “E2E scenario”")).toBeVisible();

  // The work in progress survives a reload.
  await page.reload();
  await expect(page.getByLabel("Selling price")).toHaveValue("29.99");
  await expect(page.getByRole("heading", { name: "Where the price goes" })).toBeVisible();

  await page.getByRole("button", { name: "Switch theme" }).click();
  await page.screenshot({ path: testInfo.outputPath("lab-dark.png"), fullPage: true });
  await page.setViewportSize({ width: 820, height: 1100 });
  await expect(page.getByRole("img", { name: "Line chart of cumulative cash" })).toBeVisible();
  await page.screenshot({ path: testInfo.outputPath("lab-tablet.png"), fullPage: true });
  await page.setViewportSize({ width: 390, height: 844 });
  await expect(page.getByRole("img", { name: "Line chart of cumulative cash" })).toBeVisible();
  // Nothing may push the page wider than a phone screen.
  await expect
    .poll(() => page.evaluate(() => document.documentElement.scrollWidth))
    .toBeLessThanOrEqual(390);
  await page.screenshot({ path: testInfo.outputPath("lab-phone.png"), fullPage: true });
  for (const title of ["Where the price goes", "What moves the result most", "Cash timeline"]) {
    const section = page.locator("section", { has: page.getByRole("heading", { name: title }) });
    await section.screenshot({ path: testInfo.outputPath(`phone-${title.split(" ")[0].toLowerCase()}.png`) });
  }

  expect(errors).toEqual([]);
});
