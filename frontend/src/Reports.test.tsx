import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, test, vi } from "vitest";
import { App } from "./App";

// Synthetic data only.
const JOB = {
  id: 7,
  title: "Synthetic Engineer",
  company: "Example Ltd",
  country: "Sri Lanka",
  city: "Colombo",
  work_mode: "unknown",
  salary: null,
  published_at: new Date().toISOString(),
  expires_at: null,
  first_seen: new Date().toISOString(),
  last_seen: new Date().toISOString(),
  state: "active",
  listings: [],
  match: null,
  scoring: false,
  description: "We need Python",
};
const NONE = { result: null, created_at: null, outdated: false, task: null, unavailable: null };
const TASK = {
  id: 3,
  kind: "job_report",
  job_id: 7,
  status: "queued",
  error_code: null,
  error: null,
  created_at: "2026-12-27T04:00:00Z",
  started_at: null,
  ended_at: null,
};
const JOB_REPORT = {
  summary: "A <b>short</b> summary.",
  requirements: [
    {
      requirement: "Python",
      importance: "required",
      status: "met",
      advert_quote: "We need Python",
      profile_quote: "Python since 2020",
      explanation: "You use it at work.",
    },
    {
      requirement: "SQL",
      importance: "advantage",
      status: "not_shown",
      advert_quote: "SQL is a plus",
      profile_quote: null,
      explanation: "Your profile does not mention it.",
    },
  ],
  conditions: [{ condition: "Night shifts", advert_quote: "night shift required" }],
  keywords: [
    { term: "Python", in_profile: true },
    { term: "SQL", in_profile: false },
  ],
  unknowns: ["The salary"],
  recommendation: "consider",
  reasons: ["One skill is missing."],
  removed: 2,
};
const COMPANY_REPORT = {
  summary: "It makes software.",
  facts: [{ topic: "size", statement: "It has 50 staff.", advert_number: 2, quote: "a team of 50" }],
  concerns: [],
  not_found: ["Who owns it"],
  questions: ["Who would I report to?"],
  removed: 0,
  sources: [{ number: 2, job_id: 12, title: "Synthetic Tester", posted: "2026-12-20" }],
};

type Reply = { body: unknown; status?: number };
let replies: Record<string, Reply>;
const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
  const reply = replies[`${init?.method ?? "GET"} ${url.replace("/api/v1", "")}`];
  if (!reply) throw new TypeError("offline");
  return new Response(JSON.stringify(reply.body), { status: reply.status ?? 200 });
});
const reports = (values: object) => ({ body: { enabled: true, job: NONE, company: NONE, ...values } });
const posted = () =>
  fetchMock.mock.calls
    .filter(([, init]) => init?.method === "POST")
    .map(([, init]) => JSON.parse(String(init?.body)));

function open(tab: string) {
  window.history.pushState({}, "", `/jobs/7?tab=${tab}`);
  render(<App />);
}

beforeEach(() => {
  fetchMock.mockClear();
  vi.stubGlobal("fetch", fetchMock);
  replies = {
    "GET /settings": { body: { theme: "system" } },
    "GET /jobs/7": { body: JOB },
    "GET /jobs/7/analyses": reports({}),
  };
});

test("a job report is made on request and shown with its evidence", async () => {
  window.history.pushState({}, "", "/jobs/7");
  render(<App />);
  await userEvent.click(await screen.findByRole("tab", { name: "Job report" }));
  expect(window.location.search).toBe("?tab=report");
  const section = within(await screen.findByRole("region", { name: "Job report" }));
  expect(await section.findByText(/without your name, contact details/)).toBeVisible();
  expect(posted()).toEqual([]); // Nothing is sent by opening the page.

  replies["POST /jobs/7/analyses"] = { status: 202, body: TASK };
  replies["GET /tasks/3"] = { body: { ...TASK, status: "running" } };
  await userEvent.click(section.getByRole("button", { name: "Make the report" }));
  expect(await section.findByText("Running")).toBeVisible();
  expect(section.getByRole("button", { name: "Cancel" })).toBeVisible();
  const done = { ...TASK, status: "completed" };
  replies["GET /tasks/3"] = { body: done };
  const ready = { ...NONE, result: JOB_REPORT, created_at: "2026-12-27T04:00:09Z", task: done };
  replies["GET /jobs/7/analyses"] = reports({ job: ready });

  expect(await section.findByText("Consider it", {}, { timeout: 3000 })).toBeVisible();
  expect(posted()).toEqual([{ kind: "job", fresh: false }]);
  expect(section.getByText("A <b>short</b> summary.")).toBeVisible(); // Plain text only.
  const [python, sql] = section.getAllByText(/^(Python|SQL)$/).map((node) => node.closest("li")!);
  expect(python).toHaveTextContent("Met");
  expect(python).toHaveTextContent("AdvertWe need Python");
  expect(python).toHaveTextContent("Your profilePython since 2020");
  expect(sql).toHaveTextContent("Not in profile");
  expect(sql).toHaveTextContent("(an advantage)");
  expect(section.getByText(/It can be wrong/)).toHaveTextContent("quote was not found: 2");
  expect(section.getByText("SQL (not in your profile)")).toBeVisible();
  expect(section.queryByText("Completed")).not.toBeInTheDocument();

  await userEvent.click(section.getByRole("button", { name: "Make a new report" }));
  expect(posted().at(-1)).toEqual({ kind: "job", fresh: true });
});

test("a company report names the advert behind each fact", async () => {
  replies["GET /jobs/7/analyses"] = reports({
    company: { ...NONE, result: COMPANY_REPORT, outdated: true },
  });
  open("company");
  const section = within(await screen.findByRole("region", { name: "Company report" }));
  expect(await section.findByText("It has 50 staff.", { exact: false })).toHaveTextContent("Size:");
  expect(section.getByText("a team of 50")).toBeVisible();
  expect(section.getByRole("link", { name: "Synthetic Tester" })).toHaveAttribute("href", "/jobs/12");
  expect(section.getByText(/, posted .*2026/)).toBeVisible();
  expect(section.getByText(/own description/)).toBeVisible();
  expect(section.getByText("Who owns it")).toBeVisible();
  expect(section.getByRole("note")).toHaveTextContent("have changed since this report");
  replies["POST /jobs/7/analyses"] = { status: 202, body: TASK };
  await userEvent.click(section.getByRole("button", { name: "Make a new report" }));
  expect(posted()).toEqual([{ kind: "company", fresh: false }]);
});

test("what is missing is explained, and an older report stays readable", async () => {
  replies["GET /jobs/7/analyses"] = reports({
    enabled: false,
    job: { ...NONE, result: JOB_REPORT },
    company: { ...NONE, unavailable: "This job does not state the company." },
  });
  open("report");
  expect(await screen.findByRole("link", { name: "Turn it on in Settings" })).toBeVisible();
  expect(screen.queryByRole("button", { name: /report/ })).not.toBeInTheDocument();
  expect(screen.getByText("Night shifts")).toBeVisible();
  await userEvent.click(screen.getByRole("tab", { name: "Company" }));
  expect(await screen.findByText(/does not state the company/)).toBeVisible();
});

test("a failed report says why and can be tried again", async () => {
  const failed = { ...TASK, status: "failed", error: "Your Codex usage limit has been reached." };
  replies["GET /jobs/7/analyses"] = reports({ job: { ...NONE, task: failed } });
  open("report");
  expect(await screen.findByText(/usage limit has been reached/)).toBeVisible();
  replies["POST /jobs/7/analyses"] = { status: 429, body: { message: "Your own limit." } };
  await userEvent.click(screen.getByRole("button", { name: "Make the report" }));
  expect(await screen.findByText("Your own limit.")).toBeVisible();
});
