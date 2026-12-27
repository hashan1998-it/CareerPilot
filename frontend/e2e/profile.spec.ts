import { execFileSync } from "node:child_process";
import AxeBuilder from "@axe-core/playwright";
import { expect, type Page, test } from "@playwright/test";

// These share one profile, so they run in order.
test.describe.configure({ mode: "serial" });

/** Builds an invented CV with the same code as the backend tests. */
function cv(name: string, extension: string) {
  const code = `import sys, cvs; sys.stdout.buffer.write(cvs.${name}())`;
  const buffer = execFileSync("../backend/.venv/Scripts/python.exe", ["-c", code], {
    env: { ...process.env, PYTHONPATH: "../backend/tests" },
  });
  return { name: `cv.${extension}`, mimeType: "application/octet-stream", buffer };
}

async function expectAccessible(page: Page) {
  // Colours measured halfway through a fade are not the ones people read.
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

test("a CV is imported, corrected, confirmed and still there after a reload", async ({ page }) => {
  await page.goto("/profile");
  await expect(page.getByText("Nothing is saved until you confirm.")).toBeVisible();
  await page.getByLabel("CV file").setInputFiles(cv("simple_pdf", "pdf"));
  await expect(page.getByRole("heading", { name: "Check the details from your CV" })).toBeFocused();
  await expect(page.getByLabel("Full name")).toHaveValue("Nimal Testperson");
  await expect(page.getByLabel("Text without a place in the form")).toHaveValue(/Colombo/);
  const referee = page.getByRole("group", { name: "References 1" });
  await expect(referee.getByLabel(/^Name/)).toHaveValue("Dr. Kamala Sample");
  for (const colorScheme of ["light", "dark"] as const) {
    await page.emulateMedia({ colorScheme });
    await expect(page.locator("html")).toHaveAttribute("data-theme", colorScheme);
    await expectAccessible(page);
  }
  for (const width of [320, 768, 1440]) {
    await page.setViewportSize({ width, height: 700 });
    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
    );
    expect(overflow, `at ${width}px`).toBeLessThanOrEqual(0);
  }

  await page.getByLabel("Location", { exact: true }).fill("Colombo");
  const job = page.getByRole("group", { name: "Experience 2" });
  await job.getByLabel("Start").fill("June 2022");
  await page.getByRole("button", { name: "Confirm and save" }).click();
  await expect(job.getByLabel("Start")).toBeFocused();
  await expect(job.getByText(/Use a year such as 2024/)).toBeVisible();
  await expect(job.getByLabel("Start")).toBeInViewport();
  await expectAccessible(page);
  expect(problems.filter((text) => !text.includes("422"))).toEqual([]);

  await job.getByLabel("Start").fill("2022-05");
  await page.getByRole("button", { name: "Confirm and save" }).click();
  await expect(page.getByText("Profile saved.")).toBeVisible();
  await page.getByLabel("Photo file").setInputFiles(cv("photo", "png"));
  const photo = page.getByRole("img", { name: "You, as printed on your CV" });
  await expect(photo).toBeVisible();
  expect(await photo.evaluate((img: HTMLImageElement) => img.naturalWidth)).toBe(480);
  await expectAccessible(page);
  await page.reload();
  await expect(photo).toBeVisible();
  await expect(page.getByLabel("Location", { exact: true })).toHaveValue("Colombo");
  await expect(job.getByLabel("Start")).toHaveValue("2022-05");
  await expect(page.getByLabel("Text without a place in the form")).toHaveCount(0);
});

test("a Word CV can be read and a scan is explained", async ({ page }) => {
  await page.goto("/profile");
  await page.getByLabel("CV file").setInputFiles(cv("scanned_pdf", "pdf"));
  await expect(page.getByRole("alert")).toContainText("scan");
  await expect(page.getByLabel("Full name")).toHaveValue("Nimal Testperson");
  await page.getByLabel("CV file").setInputFiles(cv("table_docx", "docx"));
  await expect(page.getByLabel("Full name")).toHaveValue("Ruwan Sample-Perera");
  await page.getByRole("button", { name: "Discard changes" }).press("Enter");
  const dialog = page.getByRole("alertdialog", { name: "Discard your changes?" });
  await expect(dialog).toBeVisible();
  await expectAccessible(page);
  await dialog.getByRole("button", { name: "Discard" }).press("Enter");
  await expect(page.getByLabel("Full name")).toHaveValue("Nimal Testperson");
});

test("an older tab cannot overwrite newer facts", async ({ page, context }) => {
  const other = await context.newPage();
  await page.goto("/profile");
  await other.goto("/profile");
  await page.getByLabel("Phone", { exact: true }).fill("011 000 0000");
  await page.getByRole("button", { name: "Confirm and save" }).click();
  await expect(page.getByText("Profile saved.")).toBeVisible();
  await other.getByLabel("Phone", { exact: true }).fill("011 999 9999");
  await other.getByRole("button", { name: "Confirm and save" }).click();
  await expect(other.getByRole("alert")).toContainText("changed somewhere else");
});

test("preferences are saved, and leaving with changes asks first on a phone", async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 740 });
  await page.goto("/profile");
  await expect(page.getByLabel("Full name")).toBeVisible();
  await page.getByRole("tab", { name: "Your details" }).focus();
  await page.keyboard.press("ArrowRight");
  await page.getByLabel("Job titles").fill("Backend Engineer\nPython Developer");
  await page.getByLabel("Hybrid").press("Space");
  await page.getByLabel("Amount").fill("200,000");
  await page.getByLabel("Willing to relocate").press("Enter");
  await page.getByRole("option", { name: "No", exact: true }).press("Enter");
  await expectAccessible(page);
  await page.getByRole("button", { name: "Save preferences" }).click();
  await expect(page.getByText("Preferences saved.")).toBeVisible();
  await page.reload();
  await page.getByRole("tab", { name: "Job preferences" }).click();
  await expect(page.getByLabel("Job titles")).toHaveValue("Backend Engineer\nPython Developer");
  await expect(page.getByLabel("Hybrid")).toBeChecked();
  await expect(page.getByLabel("Amount")).toHaveValue("200000");
  await expect(page.getByLabel("Willing to relocate")).toHaveText("No");

  await page.getByLabel("Amount").fill("1");
  const toSettings = async () => {
    await page.getByRole("button", { name: "Open menu" }).click();
    await page.getByRole("link", { name: "Settings" }).click();
  };
  await toSettings();
  const dialog = page.getByRole("alertdialog", { name: "Leave without saving?" });
  await expect(dialog.getByRole("button", { name: "Stay here" })).toBeFocused();
  await page.keyboard.press("Escape");
  await expect(dialog).toBeHidden();
  await expect(page.getByLabel("Amount")).toHaveValue("1");
  await toSettings();
  await dialog.getByRole("button", { name: "Leave" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Settings" })).toBeFocused();
  expect(problems).toEqual([]);
});
