import AxeBuilder from "@axe-core/playwright";
import { expect, type Page, test } from "@playwright/test";

async function expectAccessible(page: Page) {
  await page.evaluate(() =>
    Promise.allSettled(document.getAnimations().map((animation) => animation.finished)),
  );
  const { violations } = await new AxeBuilder({ page })
    .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"])
    .analyze();
  expect(violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target).join(" ")}`)).toEqual([]);
}

// The server runs with a stand-in for Codex.
test("Codex is turned on, tested and turned off again", async ({ page }) => {
  await page.goto("/settings");
  const section = page.getByRole("region", { name: "Codex connection" });
  const consent = section.getByRole("checkbox", { name: "Use Codex to analyse jobs" });
  await expect(consent).not.toBeChecked();
  await consent.press("Space");
  await section.getByRole("button", { name: "Test the connection" }).click();
  await expect(page.getByText("Codex answered. The connection works.")).toBeVisible();
  await expect(section.getByText("Completed")).toBeVisible();
  await expect(section.getByText("1 of 20")).toBeVisible();
  for (const colorScheme of ["light", "dark"] as const) {
    await page.emulateMedia({ colorScheme });
    await expect(page.locator("html")).toHaveAttribute("data-theme", colorScheme);
    await expectAccessible(page);
  }
  await page.setViewportSize({ width: 320, height: 700 });
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  );
  expect(overflow).toBeLessThanOrEqual(0);
  await page.reload();
  await expect(consent).toBeChecked();
  await consent.press("Space");
  await expect(section.getByRole("button", { name: "Test the connection" })).toHaveCount(0);
});
