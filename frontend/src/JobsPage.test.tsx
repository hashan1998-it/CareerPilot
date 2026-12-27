import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, test, vi } from "vitest";
import { App } from "./App";

const AI_OFF = { ai_enabled: false, ai_daily_limit: 20 };
// Synthetic data only.
const JOB = {
  id: 7,
  title: "Synthetic Engineer",
  company: "Example Ltd",
  country: "Sri Lanka",
  city: "Colombo",
  location_text: "Colombo",
  work_mode: "unknown",
  employment_type: null,
  salary: null,
  published_at: new Date().toISOString(),
  expires_at: null,
  first_seen: new Date().toISOString(),
  last_seen: new Date().toISOString(),
  state: "active",
  listings: [{ source: "itpro", name: "ITPro.lk", url: "https://itpro.lk/job/7/" }],
  match: null as unknown,
  scoring: false,
  description: "First line\n<b>not markup</b>",
};
const SOURCE = {
  id: 1,
  key: "itpro",
  name: "ITPro.lk",
  homepage: "https://itpro.lk/",
  kind: "feed",
  enabled: true,
  activity: "idle",
  last_status: "succeeded",
  last_run_at: "2026-12-27T04:00:00Z",
  last_error: null,
  found: 25,
  added: 3,
  next_run_at: null,
};

type Reply = { body: unknown; status?: number };
let replies: Record<string, Reply | (() => Reply)>;
const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
  const path = url.replace("/api/v1", "").split("?")[0];
  const found = replies[`${init?.method ?? "GET"} ${path}`];
  const reply = typeof found === "function" ? found() : found;
  if (!reply) throw new TypeError("offline");
  return new Response(JSON.stringify(reply.body), { status: reply.status ?? 200 });
});
const queries = () =>
  fetchMock.mock.calls
    .filter(([url]) => url.startsWith("/api/v1/jobs?"))
    .map(([url]) => new URLSearchParams(url.split("?")[1]));
const sent = (method: string) => {
  const call = fetchMock.mock.calls.findLast(([, init]) => init?.method === method);
  return call && JSON.parse(String(call[1]?.body));
};

function open(path: string) {
  window.history.pushState({}, "", path);
  render(<App />);
}

beforeEach(() => {
  fetchMock.mockClear();
  vi.stubGlobal("fetch", fetchMock);
  replies = {
    "GET /settings": { body: { theme: "system", discovery_interval_hours: 4, ...AI_OFF } },
    "GET /health": { body: { version: "0", database: "ok" } },
    "GET /sources": { body: [SOURCE] },
    "GET /ai/status": { body: { enabled: false, ready: true, used_today: 0, daily_limit: 20 } },
    "GET /jobs": { body: { total: 60, items: [JOB], unscored: null } },
    "GET /jobs/7": { body: JOB },
  };
});

test("the list shows Sri Lankan jobs first and keeps filters in the address", async () => {
  open("/jobs");
  const card = (await screen.findByRole("link", { name: "Synthetic Engineer" })).closest("li")!;
  expect(card).toHaveTextContent("Colombo, Sri Lanka");
  expect(card).toHaveTextContent("ITPro.lk");
  expect(queries()[0]?.get("country")).toBe("sri_lanka");

  await userEvent.click(screen.getByRole("button", { name: "Next" }));
  await waitFor(() => expect(queries().at(-1)?.get("offset")).toBe("25"));
  await userEvent.type(await screen.findByRole("searchbox"), "python{Enter}");
  await waitFor(() => expect(queries().at(-1)?.get("search")).toBe("python"));
  expect(queries().at(-1)?.get("offset")).toBe("0"); // A new search starts at the first page.
  await userEvent.click(screen.getByLabelText("Source"));
  await userEvent.click(await screen.findByRole("option", { name: "ITPro.lk" }));
  await waitFor(() => expect(queries().at(-1)?.get("source")).toBe("itpro"));
  expect(window.location.search).toBe("?search=python&source=itpro");
});

test("empty lists say what to do next", async () => {
  replies["GET /jobs"] = { body: { total: 0, items: [], unscored: 0 } };
  open("/jobs?search=nothing");
  expect(await screen.findByText("No jobs match")).toBeVisible();
  await userEvent.click(screen.getByRole("link", { name: "clear the filters" }));
  expect(await screen.findByText("No jobs yet")).toBeVisible();
});

test("checking reloads the list when it finishes", async () => {
  open("/jobs");
  await screen.findByRole("link", { name: "Synthetic Engineer" });
  replies["POST /discovery/runs"] = { status: 202, body: { started: [1], recent: [] } };
  replies["GET /jobs"] = { body: { total: 1, items: [{ ...JOB, title: "Fresh Job" }], unscored: 0 } };
  await userEvent.click(screen.getByRole("button", { name: "Check for new jobs" }));
  expect(await screen.findByRole("link", { name: "Fresh Job" })).toBeVisible();
});

test("a job states what is unknown and shows its text as plain text", async () => {
  open("/jobs/7");
  expect(
    await screen.findByRole("heading", { level: 1, name: "Synthetic Engineer" }),
  ).toBeVisible();
  const closing = screen.getByText("Closing date").parentElement!;
  expect(within(closing).getByText("Not stated")).toBeVisible();
  expect(screen.getByText(/<b>not markup<\/b>/)).toBeVisible();
  const link = screen.getByRole("link", { name: /Open on ITPro.lk/ });
  expect(link).toHaveAttribute("href", "https://itpro.lk/job/7/");
  expect(screen.queryByRole("note")).not.toBeInTheDocument();
});

test("old, closed and foreign jobs carry a warning", async () => {
  const old = "2025-01-30T00:00:00Z";
  replies["GET /jobs/7"] = { body: { ...JOB, published_at: old, country: null, city: null } };
  open("/jobs/7");
  const notes = (await screen.findAllByRole("note")).map((note) => note.textContent);
  expect(notes[0]).toContain("may be closed");
  expect(notes[1]).toContain("not stated to be in Sri Lanka");
});

const MATCH = {
  score: 62,
  eligibility: "unknown",
  parts: [
    { key: "skills", weight: 35, points: 20.5, known: true, reasons: ["You have 2 of the 4."] },
    { key: "industry", weight: 5, points: 2.5, known: false, reasons: ["Not compared."] },
  ],
  matched_skills: [
    { name: "Python", via: null },
    { name: "JavaScript", via: "React" },
  ],
  missing_skills: [{ name: "Terraform", optional: true }],
  checks: [
    { status: "pass", reason: "You can work in Sri Lanka.", quote: null },
    { status: "unknown", reason: "The advert mentions an age limit.", quote: "Age <b>below</b> 30" },
  ],
};

test("scores are shown in words, and lists can be filtered by them", async () => {
  const foreign = { ...JOB, id: 8, title: "Other", match: { score: 80, eligibility: "fail" } };
  const items = [{ ...JOB, match: MATCH }, foreign];
  replies["GET /jobs"] = { body: { total: 2, items, unscored: 0 } };
  open("/jobs");
  const card = (await screen.findByRole("link", { name: "Synthetic Engineer" })).closest("li")!;
  expect(card).toHaveTextContent("62 · Possible match");
  expect(card).toHaveTextContent("Check eligibility");
  const other = screen.getByRole("link", { name: "Other" }).closest("li")!;
  expect(other).toHaveTextContent("80 · Strong match");
  expect(other).toHaveTextContent("Not eligible");
  expect(screen.queryByRole("link", { name: "Save your profile" })).not.toBeInTheDocument();

  await userEvent.click(screen.getByLabelText("Match"));
  await userEvent.click(await screen.findByRole("option", { name: /Strong/ }));
  await waitFor(() => expect(queries().at(-1)?.get("min_score")).toBe("75"));
  await userEvent.click(screen.getByRole("checkbox", { name: "Hide jobs I cannot apply for" }));
  await waitFor(() => expect(queries().at(-1)?.get("hide_ineligible")).toBe("true"));
  await userEvent.click(screen.getByLabelText("Sort by"));
  await userEvent.click(await screen.findByRole("option", { name: "Newest posted" }));
  await waitFor(() => expect(queries().at(-1)?.get("sort")).toBe("posted"));
  expect(window.location.search).toBe("?min_score=75&hide_ineligible=true&sort=posted");
});

test("the list refreshes itself while scores are worked out", async () => {
  replies["GET /jobs"] = { body: { total: 1, items: [JOB], unscored: 1 } };
  open("/jobs");
  expect(await screen.findByText(/Scores are being updated/)).toBeVisible();
  replies["GET /jobs"] = { body: { total: 1, items: [{ ...JOB, match: MATCH }], unscored: 0 } };
  expect(await screen.findByText("62 · Possible match", {}, { timeout: 4000 })).toBeVisible();
  expect(screen.queryByText(/Scores are being updated/)).not.toBeInTheDocument();
});

test("without a saved profile there is a hint instead of a score", async () => {
  open("/jobs");
  expect(await screen.findByRole("link", { name: "Save your profile" })).toBeVisible();
  await userEvent.click(screen.getByRole("link", { name: "Synthetic Engineer" }));
  const section = await screen.findByRole("region", { name: "Your match" });
  expect(within(section).getByRole("link", { name: "Save your profile" })).toBeVisible();
});

test("a job explains its score and quotes conditions as plain text", async () => {
  replies["GET /jobs/7"] = { body: { ...JOB, match: MATCH } };
  open("/jobs/7");
  const section = await screen.findByRole("region", { name: "Your match" });
  for (const text of [
    "62out of 100Possible match",
    "says little that can be compared",
    "CheckThe advert mentions an age limit.Age <b>below</b> 30",
    "Skills20.5 of 35 pointsYou have 2 of the 4.",
    "Not compared. Unknown, so it counts as half.",
    "JavaScript (from React)",
    "Terraform (optional)",
  ]) {
    expect(section).toHaveTextContent(text);
  }
});

test("a job can be added by hand", async () => {
  open("/jobs/new");
  await userEvent.type(await screen.findByLabelText(/Job title/), "Clerk");
  await userEvent.type(screen.getByLabelText("Web address"), "topjobs");
  replies["POST /jobs/import"] = {
    status: 422,
    body: { message: "x", details: [{ field: ["body", "url"], problem: "Enter a full address" }] },
  };
  await userEvent.click(screen.getByRole("button", { name: "Add job" }));
  const address = screen.getByLabelText("Web address");
  await waitFor(() => expect(address).toHaveFocus());
  expect(address).toHaveAccessibleDescription(/Enter a full address/);

  replies["POST /jobs/import"] = { body: { id: 7, created: false } };
  await userEvent.click(screen.getByRole("button", { name: "Add job" }));
  expect(await screen.findByText("This job was already in your list.")).toBeVisible();
  expect(sent("POST")).toMatchObject({ title: "Clerk", country: "Sri Lanka", url: "topjobs" });
  expect(window.location.pathname).toBe("/jobs/7");
});

test("a source can be turned off, and a failed change is undone", async () => {
  open("/settings");
  const toggle = await screen.findByRole("checkbox", { name: "ITPro.lk" });
  expect(toggle).toHaveAccessibleDescription(/25 found, 3 new/);
  await userEvent.click(toggle);
  expect(await screen.findByText(/^Not saved/)).toBeVisible();
  expect(toggle).toBeChecked();
  replies["PATCH /sources/1"] = { body: { ...SOURCE, enabled: false } };
  replies["GET /sources"] = { body: [{ ...SOURCE, enabled: false }] };
  await userEvent.click(toggle);
  expect(await screen.findByText("Turned off")).toBeVisible();
  expect(sent("PATCH")).toEqual({ enabled: false });
});

test("the schedule is saved without losing the theme", async () => {
  replies["PUT /settings"] = { body: { theme: "dark", discovery_interval_hours: 12, ...AI_OFF } };
  replies["GET /settings"] = { body: { theme: "dark", discovery_interval_hours: 4, ...AI_OFF } };
  open("/settings");
  await userEvent.click(await screen.findByLabelText("Check for new jobs"));
  await userEvent.click(await screen.findByRole("option", { name: "Every 12 hours" }));
  expect(await screen.findByText("Schedule saved.")).toBeVisible();
  expect(sent("PUT")).toEqual({ theme: "dark", discovery_interval_hours: 12, ...AI_OFF });
});
