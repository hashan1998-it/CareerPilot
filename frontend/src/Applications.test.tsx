import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, test, vi } from "vitest";
import { App } from "./App";
import { dueText, fromDay, toDay } from "./pages/applications/format";

// Synthetic data only.
const NOW = "2026-12-20T04:00:00Z";
const JOB = {
  id: 7,
  title: "Synthetic Engineer",
  company: "Example Ltd",
  country: "Sri Lanka",
  city: "Colombo",
  location_text: null,
  work_mode: "unknown",
  employment_type: null,
  salary: null,
  published_at: null,
  expires_at: null,
  first_seen: new Date().toISOString(),
  last_seen: new Date().toISOString(),
  state: "active",
  listings: [],
  match: null,
  scoring: false,
  description: "Synthetic advert",
  application_status: null,
};
const step = (id: string, title: string, more = {}) => ({
  id,
  title,
  points: [`About ${id}`],
  warnings: [],
  quotes: [],
  links: [],
  ...more,
});
const STEPS = [
  step("advert", "Read the original advert", {
    links: [{ label: "Open on ITPro.lk", url: "https://itpro.lk/job/7/" }],
  }),
  step("send", "Send your application", { quotes: ["Send your <b>CV</b>"], warnings: ["Careful"] }),
  step("record", "Record it"),
];
const ROW = {
  id: 3,
  job_id: 7,
  job_title: "Synthetic Engineer",
  company: "Example Ltd",
  job_ended: false,
  status: "preparing",
  applied_at: null as string | null,
  changed_at: NOW,
  next_reminder: null,
};
const REMINDER = {
  id: 5,
  application_id: 3,
  job_id: 7,
  job_title: "Synthetic Engineer",
  company: "Example Ltd",
  due_at: NOW,
  note: "Call Example",
  completed_at: null,
};
const APPLICATION = {
  ...ROW,
  notes: "",
  done_steps: ["advert"],
  history: [{ old_status: null, new_status: "preparing", changed_at: NOW }],
  reminders: [REMINDER],
};

type Reply = { body?: unknown; status?: number };
let replies: Record<string, Reply>;
const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
  const reply = replies[`${init?.method ?? "GET"} ${url.replace("/api/v1", "")}`];
  if (!reply) throw new TypeError("offline");
  const status = reply.status ?? 200;
  return new Response(status === 204 ? null : JSON.stringify(reply.body), { status });
});
const sent = (method: string) =>
  fetchMock.mock.calls
    .filter(([, init]) => init?.method === method)
    .map(([url, init]) => [
      url.replace("/api/v1", ""),
      init?.body ? JSON.parse(String(init.body)) : null,
    ]);

function open(path: string) {
  window.history.pushState({}, "", path);
  render(<App />);
}

beforeEach(() => {
  fetchMock.mockClear();
  vi.stubGlobal("fetch", fetchMock);
  replies = {
    "GET /settings": { body: { theme: "system", discovery_interval_hours: 4 } },
    "GET /jobs/7": { body: JOB },
    "GET /jobs/7/application": { body: { application: APPLICATION, steps: STEPS } },
    "GET /applications": { body: [ROW] },
    "GET /reminders": { body: [REMINDER] },
    "PATCH /applications/3": { body: APPLICATION },
  };
});

test("a job is saved from its page", async () => {
  replies["GET /jobs/7/application"] = { body: { application: null, steps: STEPS } };
  replies["POST /applications"] = { body: APPLICATION, status: 201 };
  open("/jobs/7");
  await userEvent.click(await screen.findByRole("button", { name: "Save this job" }));
  await waitFor(() =>
    expect(sent("POST")).toEqual([["/applications", { job_id: 7, status: "saved" }]]),
  );
});

test("the checklist shows the advert's words as text, and ticks are kept", async () => {
  open("/jobs/7?tab=apply");
  expect(await screen.findByLabelText("1. Read the original advert")).toBeChecked();
  expect(screen.getByText("Send your <b>CV</b>")).toBeVisible();
  expect(screen.getByText("Careful")).toBeVisible();
  expect(screen.getByText("1 of 3 done.")).toBeVisible();
  expect(screen.getByRole("link", { name: /Open on ITPro.lk/ })).toHaveAttribute("rel", "noopener");
  await userEvent.click(screen.getByLabelText("2. Send your application"));
  await waitFor(() =>
    expect(sent("PATCH")).toEqual([["/applications/3", { done_steps: ["advert", "send"] }]]),
  );
});

test("ticking the first step starts the application", async () => {
  replies["GET /jobs/7/application"] = { body: { application: null, steps: STEPS } };
  replies["POST /applications"] = { body: { ...APPLICATION, done_steps: [] }, status: 201 };
  open("/jobs/7?tab=apply");
  await userEvent.click(await screen.findByLabelText("1. Read the original advert"));
  await waitFor(() =>
    expect(sent("PATCH")).toEqual([["/applications/3", { done_steps: ["advert"] }]]),
  );
  expect(sent("POST")).toEqual([["/applications", { job_id: 7, status: "preparing" }]]);
});

test("applying is recorded only when the user says so", async () => {
  open("/jobs/7?tab=apply");
  await userEvent.click(await screen.findByRole("button", { name: "I have applied" }));
  await waitFor(() => expect(sent("PATCH")).toEqual([["/applications/3", { status: "applied" }]]));
});

test("unsaved notes survive another tab and are guarded", async () => {
  open("/jobs/7?tab=tracking");
  const notes = await screen.findByLabelText("Your notes");
  await userEvent.type(notes, "Ask about Galle");
  await userEvent.click(screen.getByRole("tab", { name: "Overview" }));
  await userEvent.click(screen.getByRole("tab", { name: "Tracking" }));
  expect(screen.getByLabelText("Your notes")).toHaveValue("Ask about Galle");
  await userEvent.click(screen.getByRole("link", { name: "Saved Jobs" }));
  expect(await screen.findByText("Leave without saving?")).toBeVisible();
  await userEvent.click(screen.getByRole("button", { name: "Stay here" }));
  await userEvent.click(screen.getByRole("button", { name: "Save notes" }));
  await waitFor(() =>
    expect(sent("PATCH")).toEqual([["/applications/3", { notes: "Ask about Galle" }]]),
  );
});

test("reminders are added, finished and deleted", async () => {
  replies["POST /reminders"] = { body: REMINDER, status: 201 };
  replies["PATCH /reminders/5"] = { body: REMINDER };
  replies["DELETE /reminders/5"] = { status: 204 };
  open("/jobs/7?tab=tracking");
  await userEvent.click(await screen.findByRole("button", { name: "Add reminder" }));
  await waitFor(() => expect(sent("POST")).toHaveLength(1));
  const [, body] = sent("POST")[0]!;
  expect(body.note).toBe("Follow up");
  const days = (new Date(body.due_at).getTime() - Date.now()) / 86_400_000;
  expect(Math.round(days)).toBeGreaterThanOrEqual(6);
  await userEvent.click(screen.getByRole("button", { name: /^Done: Call Example/ }));
  await waitFor(() => expect(sent("PATCH")).toEqual([["/reminders/5", { completed: true }]]));
  await userEvent.click(screen.getByRole("button", { name: /^Delete: Call Example/ }));
  expect(await screen.findByText("Reminder deleted.")).toBeVisible();
});

test("stopping asks first", async () => {
  replies["DELETE /applications/3"] = { status: 204 };
  open("/jobs/7?tab=tracking");
  await userEvent.click(await screen.findByRole("button", { name: "Stop tracking" }));
  expect(sent("DELETE")).toEqual([]);
  await userEvent.click(await screen.findByRole("button", { name: "Delete" }));
  await waitFor(() => expect(sent("DELETE")).toEqual([["/applications/3", null]]));
});

test("the board has a column for each stage, and saved jobs have their own page", async () => {
  const saved = { ...ROW, id: 4, job_id: 8, job_title: "Synthetic Baker", status: "saved" };
  replies["GET /applications"] = { body: [ROW, saved] };
  open("/applications");
  const column = await screen.findByRole("region", { name: "Preparing" });
  expect(within(column).getByRole("link", { name: "Synthetic Engineer" })).toBeVisible();
  expect(screen.queryByRole("link", { name: "Synthetic Baker" })).not.toBeInTheDocument();
  expect(screen.getByText("Overdue")).toBeVisible();
  await userEvent.click(screen.getByRole("button", { name: "List" }));
  expect(screen.queryByRole("region", { name: "Preparing" })).not.toBeInTheDocument();
  expect(window.location.search).toBe("?view=list");
  await userEvent.click(screen.getByRole("link", { name: "Saved Jobs" }));
  expect(await screen.findByRole("link", { name: "Synthetic Baker" })).toBeVisible();
  expect(screen.queryByRole("link", { name: "Synthetic Engineer" })).not.toBeInTheDocument();
});

test("days follow the user's own clock", () => {
  expect(toDay(new Date(fromDay("2026-12-31")))).toBe("2026-12-31");
  const now = new Date(2026, 11, 31, 23, 30);
  expect(dueText(fromDay("2026-12-31"), now)).toBe("Today");
  expect(dueText(fromDay("2026-12-30"), now)).toBe("Overdue");
  expect(dueText(fromDay("2027-01-01"), now)).toBeNull();
});
