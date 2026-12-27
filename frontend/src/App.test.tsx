import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, test, vi } from "vitest";
import { App } from "./App";

const AI_OFF = { ai_enabled: false, ai_daily_limit: 20 };

const health = {
  app: "careerpilot",
  version: "0.1.0",
  status: "ok",
  database: "ok",
  schema_revision: "0001",
};
const dashboard = {
  new_jobs: 1234,
  strong_matches: 5,
  active_applications: 2,
  reminders_due: 1,
  sources: [] as unknown[],
};
const settings = { theme: "system", discovery_interval_hours: 12, ...AI_OFF };

type Reply = { body: unknown; status?: number } | "offline";
let replies: Record<string, Reply>;
const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
  const reply = replies[`${init?.method ?? "GET"} ${url.replace("/api/v1", "")}`];
  if (!reply || reply === "offline") throw new TypeError("offline");
  return new Response(JSON.stringify(reply.body), { status: reply.status ?? 200 });
});

function open(path: string) {
  window.history.pushState({}, "", path);
  render(<App />);
}

async function chooseTheme(name: string) {
  await userEvent.click(await screen.findByLabelText("Theme"));
  await userEvent.click(await screen.findByRole("option", { name }));
}

beforeEach(() => {
  localStorage.clear();
  fetchMock.mockClear();
  vi.stubGlobal("fetch", fetchMock);
  replies = {
    "GET /backups": { body: { folder: "synthetic", restore_pending: false, backups: [] } },
    "GET /health": { body: health },
    "GET /dashboard": { body: dashboard },
    "GET /settings": { body: settings },
    "GET /sources": { body: [] },
    "GET /ai/status": { body: { enabled: false, ready: true, used_today: 0, daily_limit: 20 } },
  };
});

test("dashboard shows the counts from the database", async () => {
  open("/");
  const link = await screen.findByRole("link", { name: /New jobs/ });
  expect(link).toHaveTextContent((1234).toLocaleString());
  expect(link).toHaveAttribute("href", "/jobs");
  expect(screen.getByText("No job sources yet")).toBeVisible();
});

test("dashboard describes source health in words, not only colour", async () => {
  const base = { enabled: true, last_run_at: null };
  replies["GET /dashboard"] = {
    body: {
      ...dashboard,
      sources: [
        { ...base, key: "one", name: "One", last_status: "succeeded", last_run_at: "2026-12-27T04:00:00Z" },
        { ...base, key: "two", name: "Two", last_status: "failed" },
        { ...base, key: "three", name: "Three", last_status: null },
        { ...base, key: "four", name: "Four", last_status: "succeeded", enabled: false },
      ],
    },
  };
  open("/");
  const card = await screen.findByRole("region", { name: "Job sources" });
  const rows = within(card).getAllByRole("listitem");
  expect(rows.map((row) => row.textContent)).toEqual([
    `One${new Date("2026-12-27T04:00:00Z").toLocaleString()}Working`,
    "TwoLast run failed",
    "ThreeNot run yet",
    "FourTurned off",
  ]);
});

test("dashboard explains when the app is offline and can retry", async () => {
  replies["GET /dashboard"] = "offline";
  open("/");
  expect(await screen.findByRole("alert")).toHaveTextContent("not responding");
  replies["GET /dashboard"] = { body: dashboard };
  await userEvent.click(screen.getByRole("button", { name: "Try again" }));
  expect(await screen.findByRole("link", { name: /New jobs/ })).toBeVisible();
});

test("server error messages are shown", async () => {
  replies["GET /dashboard"] = { status: 500, body: { code: "x", message: "See the log file." } };
  open("/");
  expect(await screen.findByRole("alert")).toHaveTextContent("See the log file.");
});

test("navigation marks the page, sets the title and moves focus to the heading", async () => {
  open("/");
  await userEvent.click(screen.getByRole("link", { name: "Applications" }));
  const heading = screen.getByRole("heading", { level: 1, name: "Applications" });
  expect(heading).toHaveFocus();
  expect(document.title).toBe("Applications | CareerPilot AI");
  expect(screen.getByRole("link", { name: "Applications" })).toHaveAttribute(
    "aria-current",
    "page",
  );
  expect(screen.getByRole("link", { name: "Dashboard" })).not.toHaveAttribute("aria-current");
});

test("unknown addresses offer a way back", () => {
  open("/nowhere");
  expect(screen.getByRole("heading", { level: 1, name: "Page not found" })).toBeVisible();
  expect(screen.getByRole("link", { name: "Go to the dashboard" })).toHaveAttribute("href", "/");
});

test("changing the theme saves it without losing other settings", async () => {
  const saved = { ...settings, theme: "dark" };
  replies["PUT /settings"] = { body: saved };
  open("/settings");
  await chooseTheme("Dark");
  expect(await screen.findByText("Theme saved.")).toBeVisible();
  expect(document.documentElement.dataset.theme).toBe("dark");
  const put = fetchMock.mock.calls.find(([, init]) => init?.method === "PUT");
  expect(JSON.parse(String(put?.[1]?.body))).toEqual(saved);
});

test("a theme that cannot be saved is undone and explained", async () => {
  replies["PUT /settings"] = "offline";
  open("/settings");
  await chooseTheme("Dark");
  expect(await screen.findByRole("alert")).toHaveTextContent("The theme was not saved.");
  expect(screen.getByLabelText("Theme")).toHaveTextContent("Match Windows");
  expect(document.documentElement.dataset.theme).toBe("light");
});

test("settings show a database problem reported with status 503", async () => {
  const body = { ...health, status: "degraded", database: "unavailable", schema_revision: null };
  replies["GET /health"] = { status: 503, body };
  open("/settings");
  expect(await screen.findByText(/Cannot be read/)).toBeVisible();
});
