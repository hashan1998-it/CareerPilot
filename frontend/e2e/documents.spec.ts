import { readFileSync } from "node:fs";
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

async function expectFits(page: Page) {
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  );
  expect(overflow).toBeLessThanOrEqual(0);
}

async function download(page: Page, name: string) {
  const [file] = await Promise.all([
    page.waitForEvent("download"),
    page.getByRole("link", { name }).click(),
  ]);
  return { name: file.suggestedFilename(), data: readFileSync(await file.path()) };
}

// Runs after the reports, which turn Codex on. Codex is a stand-in, and the person is invented.
test("a CV and a letter are drafted, checked, edited, previewed and downloaded", async ({
  page,
  baseURL,
}) => {
  const problems: string[] = [];
  page.on("console", (message) => {
    if (message.type() === "error") problems.push(message.text());
  });
  const { version } = await (await page.request.get("/api/v1/profile")).json();
  const profile = {
    full_name: "Synthetic Person",
    skills: ["Python", "SQL"],
    experience: [
      {
        title: "Synthetic Engineer",
        company: "Example",
        start: "2020-01",
        current: true,
        description: "Built booking APIs with Python\nTuned SQL queries for 40 hotels",
      },
    ],
    headline: "Synthetic Engineer (Python)",
    skill_groups: [{ name: "Languages", skills: ["Python", "SQL"] }],
    projects: [
      {
        name: "Ferry Finder",
        links: ["https://ferry.example.com/a-long-address-that-has-to-fit-on-a-small-screen"],
        description: "Built a **timetable** with Python",
      },
    ],
    achievements: [{ text: "An invented prize", date: "2018-06" }],
    references: [{ name: "Kamala Sample", email: "kamala@example.com" }],
  };
  const saved = await page.request.put("/api/v1/profile", {
    headers: { Origin: baseURL! },
    data: { version, profile },
  });
  expect(saved.ok()).toBe(true);

  await page.goto("/jobs?search=Synthetic+Engineer");
  await page.getByRole("link", { name: /^Synthetic Engineer/ }).first().click();
  await page.getByRole("tab", { name: "Documents" }).click();
  const cv = page.getByRole("region", { name: "CV" });
  await cv.getByRole("button", { name: "Draft with Codex" }).click();
  await cv.getByRole("link", { name: "Open the CV" }).click();
  await expect(page.getByText(/found nothing that differs/)).toBeVisible();
  await expect(page.getByText(/kept in 1 place,/)).toBeVisible(); // The invented award.
  await expect(page.getByText(/covers 2 of the 2 things/)).toBeVisible();
  await expect(page.getByText("How many bookings did the APIs handle?")).toBeVisible();
  if (process.env.SHOTS) {
    await page.screenshot({ path: `${process.env.SHOTS}/cv.png`, fullPage: true });
  }
  await expect(page.getByLabel("Description", { exact: true })).toHaveValue(
    "Tuned SQL queries for 40 hotels\nBuilt booking APIs with Python",
  );

  // References are hidden until they are asked for.
  const references = page.getByRole("checkbox", { name: "Show references on the CV" });
  await expect(references).not.toBeChecked();
  if (process.env.SHOTS) {
    await references.scrollIntoViewIfNeeded();
    await page.screenshot({ path: `${process.env.SHOTS}/references.png` });
  }
  await page.getByLabel("Summary").fill("Developer with 9 years of experience.");
  await page.getByRole("button", { name: "Save as version 2" }).click();
  await expect(page.getByText(/Numbers that are not in your profile: 9/)).toBeVisible();
  for (const colorScheme of ["light", "dark"] as const) {
    await page.emulateMedia({ colorScheme });
    await expect(page.locator("html")).toHaveAttribute("data-theme", colorScheme);
    await expectAccessible(page);
  }
  const pdf = await download(page, "Download PDF");
  expect(pdf.name).toMatch(/^Synthetic_Person_CV.*\.pdf$/);
  expect(pdf.data.subarray(0, 5).toString()).toBe("%PDF-");
  const word = await download(page, "Download Word");
  expect(word.name).toMatch(/\.docx$/);
  expect(word.data.subarray(0, 2).toString()).toBe("PK");
  await page.getByRole("tab", { name: "Preview" }).click();
  const picture = page.getByRole("img", { name: /Page 1 of 1/ });
  await expect(picture).toBeVisible();
  await expect(page.getByText(/There is room for about \d+ more lines/)).toBeVisible();
  if (process.env.SHOTS) {
    await page.screenshot({ path: `${process.env.SHOTS}/preview.png`, fullPage: true });
  }
  expect(await picture.evaluate((img: HTMLImageElement) => img.naturalWidth)).toBeGreaterThan(500);
  await expectAccessible(page);

  await page.getByRole("combobox", { name: "Version" }).click();
  await page.getByRole("option", { name: /^Version 1/ }).click();
  await page.getByRole("button", { name: "Use this version again" }).click();
  await expect(page.getByRole("combobox", { name: "Version" })).toContainText("Version 3");

  await page.getByRole("link", { name: "Back to the job" }).click();
  const letter = page.getByRole("region", { name: "Cover letter" });
  await letter.getByRole("button", { name: "Draft with Codex" }).click();
  await letter.getByRole("link", { name: "Open the cover letter" }).click();
  await expect(page.getByText(/in brackets: \[why this company/)).toBeVisible();
  await expect(page.getByText(/not in your profile: Kubernetes/)).toBeVisible();
  await expectAccessible(page);
  await page.setViewportSize({ width: 320, height: 700 });
  await expectFits(page);
  await page.goto("/documents");
  await expect(page.getByRole("link", { name: /^CV for Synthetic Engineer/ })).toBeVisible();
  await expectAccessible(page);
  await expectFits(page);
  await page.getByRole("button", { name: /^Delete: Cover letter/ }).click();
  await page.getByRole("button", { name: "Delete", exact: true }).click();
  await expect(page.getByRole("link", { name: /^Cover letter/ })).toHaveCount(0);
  await expect(page.getByRole("link", { name: /^CV for Synthetic Engineer/ })).toBeVisible();
  expect(problems).toEqual([]);
});
