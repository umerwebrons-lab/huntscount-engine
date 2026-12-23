import { expect, test } from "@playwright/test";
import { register, watchErrors } from "./helpers";

const run = Date.now();

test("register, create a workspace, invite a teammate", async ({ browser }, testInfo) => {
  const errors: string[] = [];
  const owner = await (await browser.newContext()).newPage();
  const guest = await (await browser.newContext()).newPage();
  watchErrors(owner, errors);
  watchErrors(guest, errors);

  await owner.goto("/");
  await expect(owner).toHaveURL(/sign-in/);
  await register(owner, `owner-${run}@example.com`);
  await owner.getByLabel("Workspace name").fill("E2E Goods");
  await owner.getByRole("button", { name: "Create workspace" }).click();
  await expect(owner.getByRole("heading", { name: "E2E Goods" })).toBeVisible();

  const cookie = (await owner.context().cookies()).find((c) => c.name === "hs_session");
  expect(cookie?.httpOnly).toBe(true);

  await owner.getByRole("navigation").getByRole("link", { name: "Team" }).click();
  await owner.getByLabel("Email").fill(`guest-${run}@example.com`);
  await owner.getByRole("button", { name: "Create invitation" }).click();
  const link = await owner.locator("code").innerText();

  await guest.goto(link);
  await expect(guest).toHaveURL(/sign-in/);
  await register(guest, `guest-${run}@example.com`);
  await expect(guest.getByRole("heading", { name: "E2E Goods" })).toBeVisible();
  await expect(guest.getByText("Your role: researcher")).toBeVisible();

  await guest.getByRole("navigation").getByRole("link", { name: "Team" }).click();
  await expect(guest.getByRole("heading", { name: "Members" })).toBeVisible();
  await expect(guest.getByRole("heading", { name: "Invite someone" })).toHaveCount(0);

  await owner.reload();
  await expect(owner.getByText("invitation.accepted")).toBeVisible();
  await owner.screenshot({ path: testInfo.outputPath("team-light.png"), fullPage: true });
  await owner.getByRole("button", { name: "Switch theme" }).click();
  await owner.screenshot({ path: testInfo.outputPath("team-dark.png"), fullPage: true });
  await owner.setViewportSize({ width: 820, height: 1100 });
  await owner.screenshot({ path: testInfo.outputPath("team-tablet.png"), fullPage: true });

  await owner.getByRole("button", { name: "Sign out" }).click();
  await expect(owner).toHaveURL(/sign-in/);
  expect((await owner.request.get("/api/proxy/me")).status()).toBe(401);
  const crossSite = await guest.request.post("/api/proxy/organizations", {
    headers: { Origin: "https://evil.example" },
    data: { name: "x" },
  });
  expect(crossSite.status()).toBe(403);
  expect(errors).toEqual([]);
});
