import type { Page } from "@playwright/test";

export const password = "correct horse battery";

export function watchErrors(page: Page, errors: string[]) {
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("console", (m) => {
    // The signed-out redirect legitimately produces a 401 resource message.
    if (m.type() === "error" && !m.text().includes("401")) errors.push(`${m.text()} ${m.location().url}`);
  });
}

export async function register(page: Page, email: string) {
  await page.getByRole("button", { name: "Create an account" }).click();
  await page.getByLabel("Name").fill(email.split("@")[0]);
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Create account", exact: true }).click();
}
