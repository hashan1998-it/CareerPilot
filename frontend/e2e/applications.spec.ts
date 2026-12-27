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

/** Both themes, and every width down to a small phone. */
async function expectGood(page: Page, name: string) {
  for (const colorScheme of ["light", "dark"] as const) {
    await page.emulateMedia({ colorScheme });
    await expect(page.locator("html")).toHaveAttribute("data-theme", colorScheme);
    await expectAccessible(page);
  }
  await page.emulateMedia({ colorScheme: "light" });
  for (const width of [320, 768, 1280]) {
    await page.setViewportSize({ width, height: 800 });
    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
    );
    expect(overflow, `${name} at ${width}px`).toBeLessThanOrEqual(0);
    if (process.env.SHOTS) {
      await page.screenshot({ path: `${process.env.SHOTS}/${name}-${width}.png`, fullPage: true });
    }
  }
}

test("a job is saved, prepared, applied for, followed up and tracked", async ({
  page,
  baseURL,
}) => {
  test.setTimeout(60_000);
  const problems: string[] = [];
  page.on("console", (message) => {
    if (message.type() === "error") problems.push(message.text());
  });
  const added = await page.request.post("/api/v1/jobs/import", {
    headers: { Origin: baseURL! },
    data: {
      title: "Synthetic Ferry Planner",
      company: "Example Harbour",
      url: "https://lk.linkedin.com/jobs/synthetic",
      country: "Sri Lanka",
      description:
        "Plan ferries with Python.\nSend your CV to jobs@example.com with the code F7 in the subject line.\nA refundable training deposit is payable.",
    },
  });
  const { id } = await added.json();

  await page.goto(`/jobs/${id}`);
  await page.getByRole("button", { name: "Save this job" }).click();
  await expect(page.getByRole("button", { name: "Open tracking" })).toBeVisible();
  await page.goto("/saved");
  await page.getByRole("link", { name: "Synthetic Ferry Planner" }).click();

  await page.getByRole("tab", { name: "Apply" }).click();
  await expect(page.getByText(/Do not pay to apply/)).toBeVisible();
  await expect(page.getByText(/Open the advert on LinkedIn and apply there/)).toBeVisible();
  await page.getByLabel("1. Read the original advert").press("Space");
  await expect(page.getByText("1 of 6 done.")).toBeVisible();
  await expectGood(page, "apply");
  await page.getByRole("button", { name: "I have applied" }).click();
  await expect(page.getByText("2 of 6 done.")).toBeVisible();

  await page.getByRole("tab", { name: "Tracking" }).click();
  await page.getByRole("button", { name: "Add reminder" }).click();
  await expect(page.getByRole("button", { name: /^Done: Follow up/ })).toBeVisible();
  await page.getByLabel("Your notes").fill("Invented note");
  await page.getByRole("button", { name: "Save notes" }).click();
  await expect(page.getByText("You have unsaved changes.")).toHaveCount(0);
  await expectGood(page, "tracking");
  await page.reload();
  await expect(page.getByLabel("Your notes")).toHaveValue("Invented note");
  const history = page.getByRole("region", { name: "History" }).getByRole("listitem");
  await expect(history).toHaveText([/^Applied/, /^Preparing/, /^Saved/]);

  await page.goto("/applications");
  const status = page.getByRole("region", { name: "Applied" }).getByLabel("Status");
  await status.press("Enter");
  await page.getByRole("option", { name: "Interview" }).press("Enter");
  const moved = page.getByRole("region", { name: "In progress" }).getByLabel("Status");
  await expect(moved).toHaveText("Interview");
  await expect(moved).toBeFocused(); // Keyboard users stay with the card.
  await expectGood(page, "board");
  await page.getByRole("button", { name: "List" }).click();
  await expect(page.getByLabel("Status")).toHaveText("Interview");
  await expectGood(page, "list");
  await page.getByRole("button", { name: /^Done: Follow up/ }).click();
  await expect(page.getByRole("region", { name: "Reminders" })).toHaveCount(0);
  expect(problems).toEqual([]);
});
