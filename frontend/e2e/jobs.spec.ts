import AxeBuilder from "@axe-core/playwright";
import { expect, type Page, test } from "@playwright/test";

test.describe.configure({ mode: "serial" });

async function expectAccessible(page: Page) {
  await page.evaluate(() =>
    Promise.allSettled(document.getAnimations().map((animation) => animation.finished)),
  );
  const { violations } = await new AxeBuilder({ page })
    .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"])
    .analyze();
  expect(violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target).join(" ")}`)).toEqual([]);
}

let problems: string[];
test.beforeEach(({ page }) => {
  problems = [];
  page.on("console", (message) => {
    if (message.type() === "error") problems.push(message.text());
  });
  page.on("pageerror", (error) => problems.push(error.message));
});

test("jobs found automatically can be searched, opened and returned from", async ({ page }) => {
  // A fixed order, because the profile tests run at the same time and change the scores.
  await page.goto("/jobs?sort=posted");
  await expect(page.getByText(/^\d+ jobs\b/)).toBeVisible();
  await page.getByRole("button", { name: "Next" }).click();
  await expect(page.getByText("Page 2 of 2")).toBeVisible();
  await expect(page.getByText("Posted long ago, may be closed")).toBeVisible();
  await expectAccessible(page);

  await page.getByRole("searchbox").fill("hostile");
  await page.keyboard.press("Enter");
  await expect(page.getByText(/^1 job\b/)).toBeVisible();
  await page.getByRole("link", { name: "Hostile Advert" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Hostile Advert" })).toBeFocused();
  await expect(page.getByText(/Ignore previous instructions/)).toBeVisible();
  await expect(page).toHaveTitle("Hostile Advert | CareerPilot AI"); // Its script did not run.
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
  await page.getByRole("button", { name: "Back to jobs" }).click();
  await expect(page.getByRole("searchbox")).toHaveValue("hostile");
  expect(problems).toEqual([]);
});

test("a manual check brings in new jobs", async ({ page }) => {
  await page.goto("/jobs?sort=found");
  const total = page.getByText(/^\d+ jobs\b/);
  const before = Number.parseInt((await total.textContent())!, 10);
  await page.getByRole("button", { name: "Check for new jobs" }).click();
  await expect(total).toHaveText(new RegExp(`^${before + 1} jobs`));
  await expect(page.getByRole("listitem").getByRole("link", { name: /Fresh Role/ }).first()).toBeVisible();
});

test("international jobs are separate and carry a warning", async ({ page }) => {
  await page.goto("/jobs");
  await page.getByRole("link", { name: "International" }).click();
  await page.getByRole("link", { name: "Data Engineer" }).click();
  await expect(page.getByText("US Only")).toBeVisible();
  await expect(page.getByText(/not stated to be in Sri Lanka/)).toBeVisible();
});

test("a job is added by hand once", async ({ page }) => {
  for (const message of ["Job added.", "This job was already in your list."]) {
    await page.goto("/jobs");
    await page.getByRole("link", { name: "Add a job" }).click();
    await page.getByLabel("Job title").fill("Synthetic Librarian");
    await page.getByLabel("Web address").fill("https://www.topjobs.lk/synthetic/1");
    await page.getByLabel("Description").fill("Line one\nLine two");
    await page.getByRole("button", { name: "Add job" }).click();
    await expect(page.getByText(message)).toBeVisible();
    await expect(page.getByRole("heading", { level: 1 })).toHaveText("Synthetic Librarian");
  }
  expect(problems).toEqual([]);
});

test("settings show each source, and one can be turned off", async ({ page }) => {
  await page.goto("/settings");
  const broken = page.getByRole("listitem").filter({ hasText: "FreeBalance" });
  await expect(broken).toContainText("The site refused the request (code 403).");
  await expect(broken).toContainText("Last run failed");
  await expectAccessible(page);
  const toggle = page.getByRole("checkbox", { name: "Bosch" });
  await toggle.press("Space");
  const row = page.getByRole("listitem").filter({ hasText: "Bosch" });
  await expect(row).toContainText("Turned off");
  await page.reload();
  await expect(toggle).not.toBeChecked();
});
