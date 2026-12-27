import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

// The release gate: one automatically found job from the list to the interview, and a backup.
// The CV import before it is in profile.spec.ts. Codex and the job sites are stand-ins.
test("a found job is analysed, applied for, practised and backed up", async ({ page }) => {
  test.setTimeout(60_000);
  const problems: string[] = [];
  page.on("console", (message) => {
    if (message.type() === "error") problems.push(message.text());
  });
  page.on("pageerror", (error) => problems.push(error.message));

  await page.goto("/jobs?search=Synthetic+Engineer+12");
  await page.getByRole("link", { name: "Synthetic Engineer 12" }).click();
  await expect(page.getByRole("link", { name: /Open on ITPro.lk/ })).toHaveAttribute(
    "href",
    /^https:\/\/itpro\.lk\//,
  );
  await page.getByRole("tab", { name: "Job report" }).click();
  await page.getByRole("button", { name: "Make the report" }).click();
  await expect(page.getByRole("heading", { name: "Advice" })).toBeVisible();

  await page.getByRole("tab", { name: "Documents" }).click();
  const cv = page.getByRole("region", { name: "CV" });
  await cv.getByRole("button", { name: "Draft with Codex" }).click();
  await cv.getByRole("link", { name: "Open the CV" }).click();
  for (const name of ["Download PDF", "Download Word"]) {
    const [file] = await Promise.all([
      page.waitForEvent("download"),
      page.getByRole("link", { name }).click(),
    ]);
    expect(await file.failure()).toBeNull();
  }
  await page.getByRole("link", { name: "Back to the job" }).click();

  await page.getByRole("tab", { name: "Apply" }).click();
  await page.getByRole("button", { name: "I have applied" }).click();
  await page.getByRole("tab", { name: "Interview" }).click();
  await page.getByRole("button", { name: "Prepare questions" }).click();
  await expect(page.getByText("Your work with Python")).toBeVisible();
  await page.getByRole("button", { name: "Start a mock interview" }).click();
  await page
    .getByRole("region", { name: "Mock interview" })
    .getByRole("textbox")
    .fill("An invented answer");
  await page.getByRole("button", { name: "Get feedback" }).click();
  await expect(page.getByText("An invented summary of the interview.")).toBeVisible();
  await page.goto("/applications");
  await expect(
    page.getByRole("region", { name: "Applied" }).getByRole("link", { name: /Engineer 12/ }),
  ).toBeVisible();

  await page.goto("/settings");
  const backups = page.getByRole("region", { name: "Backups" });
  await backups.getByRole("button", { name: "Back up now" }).click();
  await expect(backups.getByText(/Made by you/)).toBeVisible();
  await backups.getByRole("button", { name: /^Restore the backup/ }).click();
  await page.getByRole("button", { name: "Restore at next start" }).click();
  await expect(backups.getByText(/A restore is waiting/)).toBeVisible();
  for (const colorScheme of ["light", "dark"] as const) {
    await page.emulateMedia({ colorScheme });
    await expect(page.locator("html")).toHaveAttribute("data-theme", colorScheme);
    await page.evaluate(() =>
      Promise.allSettled(document.getAnimations().map((animation) => animation.finished)),
    );
    const { violations } = await new AxeBuilder({ page }).analyze();
    expect(violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target).join(" ")}`)).toEqual([]);
  }
  await page.setViewportSize({ width: 320, height: 800 });
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  );
  expect(overflow).toBeLessThanOrEqual(0);
  if (process.env.SHOTS) {
    await backups.screenshot({ path: `${process.env.SHOTS}/backups.png` });
  }
  await backups.getByRole("button", { name: "Cancel the restore" }).click();
  await expect(backups.getByText(/A restore is waiting/)).toHaveCount(0);
  expect(problems).toEqual([]);
});
