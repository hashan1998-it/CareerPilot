import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

// Changes a saved setting, so it runs after the other tests and restores the default.
test("the chosen theme is stored in the database, not only the browser", async ({ page }) => {
  await page.goto("/settings");
  const html = page.locator("html");
  const problems: string[] = [];
  page.on("console", (message) => {
    if (message.type() === "error") problems.push(message.text());
  });
  await page.getByLabel("Theme").press("Enter");
  await expect(page.getByRole("option", { name: "Dark" })).toBeVisible();
  // While the list is open, Radix hides the page behind it from assistive technology. That is
  // only safe if the keyboard cannot reach the hidden page, so check the list and then Tab.
  const { violations } = await new AxeBuilder({ page }).include("[role=listbox]").analyze();
  expect(violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target).join(" ")}`)).toEqual([]);
  for (const key of ["Tab", "Shift+Tab"]) {
    await page.keyboard.press(key);
    await expect(page.locator("[role=listbox] :focus")).toHaveCount(1);
  }
  await page.getByRole("option", { name: "Dark" }).press("Enter");
  await expect(page.getByText("Theme saved.")).toBeVisible();
  try {
    expect(problems, "the security policy must allow the components' styles").toEqual([]);
    await page.evaluate(() => localStorage.clear());
    await page.reload();
    await expect(html).toHaveAttribute("data-theme", "dark");
    await expect(page.getByLabel("Theme")).toHaveText("Dark");
  } finally {
    await page.request.put("/api/v1/settings", { data: {} });
  }
});
