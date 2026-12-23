import { expect, test } from "@playwright/test";
import { register, watchErrors } from "./helpers";

const run = Date.now();
const today = new Date().toISOString().slice(0, 10);

const FILE = [
  "ASIN,Product Name,Category,Price",
  "B0RES00001,Garlic Press,Kitchen & Dining,19.99",
  "B0RES00002,Spatula Set,Kitchen & Dining,24.50",
  "B0RES00003,Cutting Board,Kitchen & Dining,34.00",
  "B0RES00004,Chef Knife,Kitchen & Dining,62.00",
  "B0RES00005,Dog Leash,Pet Supplies,22.00",
  "B0RES00006,Mystery Item,Kitchen & Dining,",
  "B0RES00007,Mini Whisk,Kitchen & Dining,9.00",
  "B0RES00008,Peeler,Kitchen & Dining,14.50",
].join("\n");

// Everything here is real: the API, the worker inside it, and the stream of events. The
// page is never reloaded, so each change of state on screen arrived as a live event.
test("start a mission, answer its question and read the result as it arrives", async ({ page }, testInfo) => {
  test.setTimeout(120_000);
  const errors: string[] = [];
  watchErrors(page, errors);
  page.on("dialog", (dialog) => void dialog.accept());
  const nav = page.getByRole("navigation");

  await page.goto("/");
  await register(page, `mission-${run}@example.com`);
  await page.getByLabel("Workspace name").fill("Mission Goods");
  await page.getByRole("button", { name: "Create workspace" }).click();
  await expect(page.getByRole("heading", { name: "Mission Goods" })).toBeVisible();

  await nav.getByRole("link", { name: "Research missions" }).click();
  await expect(page.getByRole("heading", { name: "No missions yet" })).toBeVisible();

  // A mission cannot start on an empty catalog, and the form says so before anything is sent.
  await page.getByRole("link", { name: "New mission" }).click();
  await page.getByRole("button", { name: "Start mission" }).click();
  await expect(page.getByText("Give the mission a name.")).toBeVisible();
  await expect(page.getByText("Enter the capital you can commit, above zero.")).toBeVisible();
  await page.getByLabel("Mission name").fill("Kitchen under 15k");
  await page.getByLabel("Capital available (USD)").fill("15000");
  await page.getByLabel("Target margin after ads").fill("18");
  const before = page.getByRole("region", { name: "Before you start" });
  await expect(before.getByRole("alert")).toContainText("Your catalog has no products.");
  await expect(page.getByRole("button", { name: "Start mission" })).toBeDisabled();

  // Eight products go into the catalog through the real import endpoint.
  const imported = await page.evaluate(
    async ({ content, on }) => {
      const response = await fetch("/api/proxy/imports", {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-Org-Id": localStorage.getItem("hs-org") ?? "" },
        body: JSON.stringify({
          filename: "products.csv",
          content,
          mapping: { asin: "ASIN", title: "Product Name", category: "Category", price: "Price" },
          source_label: "Tool export",
          observed_on: on,
        }),
      });
      return response.status;
    },
    { content: FILE, on: today },
  );
  expect(imported).toBe(201);

  await page.reload();
  await page.getByLabel("Mission name").fill("Kitchen under 15k");
  await page.getByLabel("Capital available (USD)").fill("15000");
  await page.getByLabel("Target margin after ads").fill("18");
  await page.getByLabel("Lowest price (USD)").fill("30");
  await page.getByLabel("Highest price (USD)").fill("20");
  await page.getByRole("button", { name: "Start mission" }).click();
  await expect(page.getByText("The highest price must be above the lowest.")).toBeVisible();
  await page.getByLabel("Lowest price (USD)").fill("20");
  await page.getByLabel("Highest price (USD)").fill("30");
  await page
    .getByRole("group", { name: "Only these categories" })
    .getByLabel("Kitchen & Dining")
    .check();
  // Chosen on one side, the category cannot also be left out on the other.
  await expect(
    page.getByRole("group", { name: "Never these categories" }).getByLabel("Kitchen & Dining"),
  ).toBeDisabled();

  await expect(
    before.getByText("1 of 8 products in your catalog fits the categories and price band today."),
  ).toBeVisible();
  await expect(before.getByRole("row", { name: /Below your price band/ })).toContainText("3");
  await expect(before.getByRole("row", { name: /Above your price band/ })).toContainText("2");
  await expect(before.getByText("$0.00")).toBeVisible();
  await expect(before.getByText(/Your Amazon account is not connected/)).toBeVisible();
  // This workspace has no fee tables, and the form says what that will cost before the run.
  await expect(before.getByText(/Nothing can be ranked yet\. No .+ table is in force\./)).toBeVisible();
  await expect(before.getByRole("link", { name: "Open Reference data" })).toBeVisible();
  await page.screenshot({ path: testInfo.outputPath("mission-new-light.png"), fullPage: true });

  await page.getByRole("button", { name: "Start mission" }).click();
  await expect(page.getByRole("heading", { name: "Kitchen under 15k" })).toBeVisible();

  // Too little fits, so the run stops and asks. It does not widen the band on its own.
  const question = page.getByRole("region", { name: "Widen the price band?" });
  await expect(question).toBeVisible({ timeout: 30_000 });
  await expect(page.getByText("Needs your answer", { exact: true })).toBeVisible();
  await expect(
    question.getByText(
      "1 of 8 products fit the price band of $20 to $30. 2 more would fit a band of $15.00 to $37.50.",
    ),
  ).toBeVisible();
  await expect(question.getByText("Lowest price: $20.00 → $15.00")).toBeVisible();
  await expect(question.getByText("Highest price: $30.00 → $37.50")).toBeVisible();
  await page.screenshot({ path: testInfo.outputPath("mission-question-light.png"), fullPage: true });

  await question.getByLabel("Note (optional)").fill("Fine for this idea");
  await question.getByRole("button", { name: "Approve the change" }).click();

  const result = page.getByRole("region", { name: "Result" });
  await expect(result.getByText("3 products fit your constraints.")).toBeVisible({ timeout: 30_000 });
  await expect(page.getByText("Completed", { exact: true })).toBeVisible();
  await expect(question).toHaveCount(0);
  for (const name of ["Cutting Board", "Garlic Press", "Spatula Set"]) {
    await expect(result.getByRole("link", { name })).toBeVisible();
  }
  await expect(result.getByRole("row", { name: /Garlic Press/ })).toContainText("$19.99");
  // Nothing is ranked on a guess: each product says what is missing instead.
  await expect(result.getByText("None could be ranked: each one says what is missing.")).toBeVisible();
  await expect(result.getByRole("row", { name: /Garlic Press/ })).toContainText("Needs more evidence");
  await expect(result.getByRole("heading", { name: "Ranked, best first" })).toHaveCount(0);
  await expect(result.getByText("8 screened · 3 fit")).toBeVisible();

  // The change is on record with who allowed it, and the catalog was screened twice.
  const constraints = page.getByRole("region", { name: "Constraints" });
  await expect(constraints.getByRole("row", { name: /Price band/ })).toContainText("$15.00 to $37.50");
  await expect(constraints.getByText(/with approval$/)).toBeVisible();
  await expect(constraints.getByText("Widen the price band? Approved. Note: Fine for this idea")).toBeVisible();
  const steps = page.getByRole("region", { name: "Steps" });
  await expect(steps.getByText("Screen the catalog", { exact: true })).toHaveCount(2);
  await expect(steps.getByText("Done", { exact: true })).toHaveCount(6);
  const limits = page.getByRole("region", { name: "Limits" });
  await expect(limits.getByRole("meter", { name: "Steps" })).toHaveAttribute("aria-valuetext", "6 of 60");
  await expect(limits.getByRole("meter", { name: "Rounds of refinement" })).toHaveAttribute(
    "aria-valuetext",
    "1 of 1",
  );
  // The activity list was filled by the event stream.
  const activity = page.getByRole("region", { name: "Activity" });
  await expect(activity.getByText(/Question: Widen the price band\? 1 of 8 products fit/)).toBeVisible();
  await expect(activity.getByText("The constraints were changed with approval.")).toBeVisible();
  await expect(activity.getByText(/Completed: 3 products fit your constraints\./)).toBeVisible();
  // A completed run offers nothing to cancel or restart.
  await expect(page.getByRole("button", { name: "Cancel the run" })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Start a new attempt" })).toHaveCount(0);
  await page.screenshot({ path: testInfo.outputPath("mission-run-light.png"), fullPage: true });

  await page.setViewportSize({ width: 390, height: 844 });
  await page.evaluate(() => (document.documentElement.dataset.theme = "dark"));
  await page.screenshot({ path: testInfo.outputPath("mission-run-dark-390.png"), fullPage: true });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  await page.setViewportSize({ width: 1280, height: 720 });
  await page.evaluate(() => (document.documentElement.dataset.theme = "light"));

  // A product in the result leads to what the run found about it, and from there to the product.
  await result.getByRole("link", { name: "Garlic Press" }).click();
  await expect(page.getByRole("heading", { name: "Garlic Press" })).toBeVisible();
  await expect(page.getByRole("region", { name: "Why it is not ranked" })).toBeVisible();
  await page.getByRole("link", { name: "Open the product and its history" }).click();
  await expect(page).toHaveURL(/\/products\/B0RES00001$/);
  await expect(page.getByRole("heading", { name: "Garlic Press" })).toBeVisible();

  // The list shows the mission with how it ended, and it can be deleted.
  await nav.getByRole("link", { name: "Research missions" }).click();
  const listed = page.getByRole("listitem").filter({ hasText: "Kitchen under 15k" });
  await expect(listed.getByText("Completed", { exact: true })).toBeVisible();
  await expect(listed.getByText("3 products fit your constraints.")).toBeVisible();
  await page.screenshot({ path: testInfo.outputPath("missions-light.png"), fullPage: true });
  await listed.getByRole("button", { name: "Delete Kitchen under 15k" }).click();
  await expect(page.getByRole("heading", { name: "No missions yet" })).toBeVisible();

  expect(errors).toEqual([]);
});
