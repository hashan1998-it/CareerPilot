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

// Runs after the matching tests, which save an invented profile. Codex is a stand-in.
test("reports are made, checked, kept and shown", async ({ page }) => {
  const problems: string[] = [];
  page.on("console", (message) => {
    if (message.type() === "error") problems.push(message.text());
  });
  await page.goto("/jobs?search=Synthetic+Engineer");
  await page.getByRole("link", { name: /^Synthetic Engineer/ }).first().click();
  await page.getByRole("tab", { name: "Job report" }).click();
  await page.getByRole("link", { name: "Turn it on in Settings" }).click();
  await page.getByRole("checkbox", { name: "Use Codex to analyse jobs" }).click();
  await expect(page.getByText("Codex is on.")).toBeVisible();
  await page.goBack();

  const job = page.getByRole("region", { name: "Job report" });
  await job.getByRole("button", { name: "Make the report" }).click();
  await expect(job.getByText("Consider it")).toBeVisible();
  await expect(job.getByText("Ten years of juggling")).toHaveCount(0); // Its quote was invented.
  await expect(job.getByText(/quote was not found: 1/)).toBeVisible();
  for (const colorScheme of ["light", "dark"] as const) {
    await page.emulateMedia({ colorScheme });
    await expect(page.locator("html")).toHaveAttribute("data-theme", colorScheme);
    await expectAccessible(page);
  }
  await page.reload();
  await expect(job.getByText("Consider it")).toBeVisible();

  await page.getByRole("tab", { name: "Company" }).click();
  const company = page.getByRole("region", { name: "Company report" });
  await company.getByRole("button", { name: "Make the report" }).click();
  await expect(company.getByText("It uses Python.")).toBeVisible();
  await expect(company.getByText("It has 900 staff.")).toHaveCount(0);
  await expectAccessible(page);
  await page.setViewportSize({ width: 320, height: 700 });
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  );
  expect(overflow).toBeLessThanOrEqual(0);
  expect(problems).toEqual([]);
});
