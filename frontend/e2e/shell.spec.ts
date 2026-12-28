import AxeBuilder from "@axe-core/playwright";
import { expect, type Page, test } from "@playwright/test";

const PAGES = [
  ["/", "Dashboard"],
  ["/jobs", "Discover Jobs"],
  ["/jobs?country=other", "Discover Jobs"],
  ["/jobs/new", "Add a job"],
  ["/saved", "Saved Jobs"],
  ["/applications", "Applications"],
  ["/documents", "Documents"],
  ["/interviews", "Interview Prep"],
  ["/profile", "Profile"],
  ["/settings", "Settings"],
] as const;
const PHONE = { width: 360, height: 740 };

async function expectAccessible(page: Page) {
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

for (const colorScheme of ["light", "dark"] as const) {
  test(`every page is accessible in the ${colorScheme} theme`, async ({ page }) => {
    test.slow(); // It opens every page.
    await page.emulateMedia({ colorScheme });
    for (const [path, title] of PAGES) {
      await page.goto(path); // Also proves that each address works when opened directly.
      await expect(page.getByRole("heading", { level: 1, name: title })).toBeVisible();
      await expect(page.getByText("Loading…")).toHaveCount(0);
      await expect(page.locator("html")).toHaveAttribute("data-theme", colorScheme);
      await expectAccessible(page);
    }
    expect(problems).toEqual([]);
  });
}

test("pages fit at phone, tablet, laptop and zoomed sizes", async ({ page }) => {
  test.slow(); // It opens every page.
  for (const width of [320, 360, 768, 1023, 1024, 1440]) {
    await page.setViewportSize({ width, height: 700 });
    for (const [path] of PAGES) {
      await page.goto(path);
      await expect(page.getByText("Loading…")).toHaveCount(0);
      const overflow = await page.evaluate(
        () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
      );
      expect(overflow, `${path} at ${width}px`).toBeLessThanOrEqual(0);
    }
    await expect(page.getByRole("button", { name: "Open menu" })).toBeVisible({
      visible: width < 1024,
    });
  }
});

test("keyboard users can skip the navigation", async ({ page }) => {
  await page.goto("/settings");
  await expect(page.getByLabel("Theme")).toBeVisible();
  await page.keyboard.press("Tab");
  await expect(page.getByRole("link", { name: "Skip to content" })).toBeFocused();
  await page.keyboard.press("Enter");
  await page.keyboard.press("Tab");
  await expect(page.getByLabel("Theme")).toBeFocused();
});

test("the phone menu works by keyboard and returns focus", async ({ page }) => {
  await page.setViewportSize(PHONE);
  await page.goto("/");
  const open = page.getByRole("button", { name: "Open menu" });
  const menu = page.getByRole("dialog", { name: "CareerPilot AI" });
  await open.press("Enter");
  await expect(menu).toBeVisible();
  await expectAccessible(page);
  await page.keyboard.press("Escape");
  await expect(menu).toBeHidden();
  await expect(open).toBeFocused();

  await open.press("Enter");
  await menu.getByRole("link", { name: "Profile" }).press("Enter");
  await expect(menu).toBeHidden();
  await expect(page.getByRole("heading", { level: 1, name: "Profile" })).toBeFocused();
});

test("the phone menu closes when tapped outside or when the window widens", async ({ page }) => {
  await page.setViewportSize(PHONE);
  await page.goto("/");
  const menu = page.getByRole("dialog", { name: "CareerPilot AI" });
  await page.getByRole("button", { name: "Open menu" }).click();
  await page.mouse.click(345, 400);
  await expect(menu).toBeHidden();
  await page.getByRole("button", { name: "Open menu" }).click();
  await expect(menu).toBeVisible();
  await page.setViewportSize({ width: 1280, height: 800 });
  await expect(menu).toBeHidden();
  await page.getByRole("link", { name: "Documents" }).click();
  await expect(page).toHaveURL("/documents");
});

test("a lost connection is explained and can be retried", async ({ page }) => {
  await page.route("**/api/v1/dashboard", (route) => route.abort());
  await page.goto("/");
  await expect(page.getByRole("alert")).toContainText("not responding");
  await expectAccessible(page);
  await page.unroute("**/api/v1/dashboard");
  await page.getByRole("button", { name: "Try again" }).click();
  await expect(page.getByRole("link", { name: /New jobs/ })).toBeVisible();
});
