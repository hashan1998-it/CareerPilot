import { render, screen, waitFor, within } from "@testing-library/react";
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
    "GET /settings": { body: { theme: "system", discovery_interval_hours: 4 } },
    "GET /health": { body: { version: "0", database: "ok" } },
    "GET /sources": { body: [SOURCE] },
    "GET /jobs": { body: { total: 60, items: [JOB] } },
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
  replies["GET /jobs"] = { body: { total: 0, items: [] } };
  open("/jobs?search=nothing");
  expect(await screen.findByText("No jobs match")).toBeVisible();
  await userEvent.click(screen.getByRole("link", { name: "clear the filters" }));
  expect(await screen.findByText("No jobs yet")).toBeVisible();
});

test("checking reloads the list when it finishes", async () => {
  open("/jobs");
  await screen.findByRole("link", { name: "Synthetic Engineer" });
  replies["POST /discovery/runs"] = { status: 202, body: { started: [1], recent: [] } };
  replies["GET /jobs"] = { body: { total: 1, items: [{ ...JOB, title: "Fresh Job" }] } };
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
  replies["PUT /settings"] = { body: { theme: "dark", discovery_interval_hours: 12 } };
  replies["GET /settings"] = { body: { theme: "dark", discovery_interval_hours: 4 } };
  open("/settings");
  await userEvent.click(await screen.findByLabelText("Check for new jobs"));
  await userEvent.click(await screen.findByRole("option", { name: "Every 12 hours" }));
  expect(await screen.findByText("Schedule saved.")).toBeVisible();
  expect(sent("PUT")).toEqual({ theme: "dark", discovery_interval_hours: 12 });
});
