import { expect, test } from "@playwright/test";

// Changes a saved setting, so it runs after the other tests and restores the default.
test("the chosen theme is stored in the database, not only the browser", async ({ page }) => {
  await page.goto("/settings");
  const html = page.locator("html");
  await page.getByLabel("Theme").selectOption("dark");
  await expect(page.getByText("Theme saved.")).toBeVisible();
  try {
    await page.evaluate(() => localStorage.clear());
    await page.reload();
    await expect(html).toHaveAttribute("data-theme", "dark");
    await expect(page.getByLabel("Theme")).toHaveValue("dark");
  } finally {
    await page.request.put("/api/v1/settings", { data: {} });
  }
});
