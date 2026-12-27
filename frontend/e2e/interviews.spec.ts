import AxeBuilder from "@axe-core/playwright";
import { expect, type Page, test } from "@playwright/test";

/** Both themes, and every width down to a small phone. */
async function expectGood(page: Page, name: string) {
  for (const colorScheme of ["light", "dark"] as const) {
    await page.emulateMedia({ colorScheme });
    await expect(page.locator("html")).toHaveAttribute("data-theme", colorScheme);
    await page.evaluate(() =>
      Promise.allSettled(document.getAnimations().map((animation) => animation.finished)),
    );
    const { violations } = await new AxeBuilder({ page })
      .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"])
      .analyze();
    expect(violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target).join(" ")}`)).toEqual([]);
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

test("an interview is planned, prepared, practised and reviewed", async ({ page, baseURL }) => {
  test.setTimeout(60_000);
  const problems: string[] = [];
  page.on("console", (message) => {
    if (message.type() === "error") problems.push(message.text());
  });
  const added = await page.request.post("/api/v1/jobs/import", {
    headers: { Origin: baseURL! },
    data: {
      title: "Synthetic Lighthouse Developer",
      company: "Example Lighthouse",
      country: "Sri Lanka",
      description: "Look after lighthouse software. You need Python and SQL for this work.",
    },
  });
  const { id } = await added.json();
  await page.goto(`/jobs/${id}?tab=interview`);

  await page.getByLabel(/^Date and time/).fill("2030-01-05T10:30");
  await page.getByLabel("Place, link or people").fill("Online with Example");
  await page.getByRole("button", { name: "Add date" }).click();
  await expect(page.getByRole("button", { name: /^Delete: .*2030/ })).toBeVisible();
  await expect(page.getByRole("button", { name: "Open tracking" })).toBeVisible();

  await page.getByRole("button", { name: "Prepare questions" }).click();
  await expect(page.getByText("Your work with Python")).toBeVisible();
  await expect(page.getByText(/juggl/)).toHaveCount(0); // Without real evidence.

  await page.getByRole("button", { name: "Start a mock interview" }).click();
  await expect(page.getByText("Question 1 of 5")).toBeVisible();
  const answer = page.getByRole("region", { name: "Mock interview" }).getByRole("textbox");
  await answer.fill("I built an invented lamp API with Python.");
  await page.getByRole("button", { name: "Next" }).press("Enter");
  await expect(answer).toBeFocused();
  await page.keyboard.type("Second answer");
  // Another tab, and even another page, keep the text.
  await page.getByRole("tab", { name: "Overview" }).click();
  await page.getByRole("tab", { name: "Interview" }).click();
  await expect(answer).toHaveValue("Second answer");
  await page.goto("/interviews");
  await expectGood(page, "interviews");
  await page.getByRole("link", { name: "Synthetic Lighthouse Developer" }).first().click();
  await expect(page.getByText(/2 of 5 answered/)).toBeVisible();

  await page.getByRole("button", { name: "Get feedback" }).click();
  await expect(page.getByText("An invented summary of the interview.")).toBeVisible();
  await expect(page.getByText("never said this")).toHaveCount(0);
  await expectGood(page, "interview-tab");
  expect(problems).toEqual([]);
});
