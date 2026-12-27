import AxeBuilder from "@axe-core/playwright";
import { expect, type Page, test } from "@playwright/test";

// Runs after the other tests, because it replaces the invented profile.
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

const overflow = (page: Page) =>
  page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);

test("jobs are scored after the profile is saved, and the score is explained", async ({
  page,
  baseURL,
}) => {
  const problems: string[] = [];
  page.on("console", (message) => {
    if (message.type() === "error") problems.push(message.text());
  });
  const { version } = await (await page.request.get("/api/v1/profile")).json();
  const headers = { Origin: baseURL! };
  const profile = {
    full_name: "Synthetic Person",
    skills: ["Python", "SQL"],
    experience: [
      { title: "Synthetic Engineer", company: "Example", start: "2020-01", current: true },
    ],
  };
  const preferences = {
    roles: ["Synthetic Engineer"],
    locations: ["Colombo"],
    eligibility: { countries: ["Sri Lanka"] },
  };
  const saved = await Promise.all([
    page.request.put("/api/v1/profile", { headers, data: { version, profile } }),
    page.request.put("/api/v1/preferences", { headers, data: preferences }),
  ]);
  expect(saved.map((response) => response.status())).toEqual([200, 200]);

  await page.goto("/");
  await page.getByRole("link", { name: /Strong matches/ }).click();
  await expect(page).toHaveURL(/min_score=75&hide_ineligible=true/);
  await expect(page.getByText(/^\d+ jobs\b/)).toBeVisible();
  await expect(page.getByText("Scores are being updated")).toHaveCount(0);
  await expect(page.getByText(/Strong match$/).first()).toBeVisible();
  await expectAccessible(page);

  await page.getByRole("link", { name: /^Synthetic Engineer/ }).first().click();
  const section = page.getByRole("region", { name: "Your match" });
  await expect(section).toContainText("You can work in Sri Lanka.");
  await expect(section).toContainText("You have 2 of the 2 skills found in the advert.");
  for (const colorScheme of ["light", "dark"] as const) {
    await page.emulateMedia({ colorScheme });
    await expect(page.locator("html")).toHaveAttribute("data-theme", colorScheme);
    await expectAccessible(page);
  }
  await page.setViewportSize({ width: 320, height: 700 });
  expect(await overflow(page)).toBeLessThanOrEqual(0);
  await page.goBack();
  await expect(page.getByText(/Strong match$/).first()).toBeVisible();
  expect(await overflow(page)).toBeLessThanOrEqual(0);
  expect(problems).toEqual([]);
});

test("jobs for other countries are marked and can be hidden", async ({ page }) => {
  await page.goto("/jobs?country=other");
  const card = page.getByRole("listitem").filter({ hasText: "Data Engineer" });
  await expect(card).toContainText("Not eligible");
  await page.getByRole("checkbox", { name: "Hide jobs I cannot apply for" }).click();
  await expect(card).toHaveCount(0);
  await page.goBack();
  await card.getByRole("link").click();
  await expect(page.getByRole("region", { name: "Your match" })).toContainText(
    "which does not include your country",
  );
});
