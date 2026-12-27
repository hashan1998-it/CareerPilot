import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, test, vi } from "vitest";
import { App } from "./App";

const SETTINGS = {
  theme: "dark",
  discovery_interval_hours: 4,
  ai_enabled: true,
  ai_daily_limit: 20,
};
const STATUS = {
  enabled: true,
  ready: true,
  version: "0.180.0",
  problem: null as string | null,
  used_today: 3,
  daily_limit: 20,
  last_test: null as unknown,
};
const TASK = {
  id: 9,
  kind: "connection_test",
  job_id: null,
  status: "queued",
  error_code: null,
  error: null as string | null,
  result_json: null,
  created_at: "2026-12-27T04:00:00Z",
  started_at: null,
  ended_at: null,
};

type Reply = { body: unknown; status?: number };
let replies: Record<string, Reply>;
const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
  const reply = replies[`${init?.method ?? "GET"} ${url.replace("/api/v1", "")}`];
  if (!reply) throw new TypeError("offline");
  return new Response(JSON.stringify(reply.body), { status: reply.status ?? 200 });
});
const sent = (method: string, path: string) =>
  fetchMock.mock.calls.filter(
    ([url, init]) => init?.method === method && url === `/api/v1${path}`,
  );

async function open() {
  window.history.pushState({}, "", "/settings");
  render(<App />);
  return within(await screen.findByRole("region", { name: "Codex connection" }));
}

beforeEach(() => {
  fetchMock.mockClear();
  vi.stubGlobal("fetch", fetchMock);
  replies = {
    "GET /settings": { body: SETTINGS },
    "GET /health": { body: { version: "0", database: "ok" } },
    "GET /sources": { body: [] },
    "GET /ai/status": { body: STATUS },
  };
});

test("Codex is off until the user agrees, and the text says what is sent", async () => {
  replies["GET /settings"] = { body: { ...SETTINGS, ai_enabled: false } };
  replies["PUT /settings"] = { body: SETTINGS };
  const section = await open();
  const consent = section.getByRole("checkbox", { name: "Use Codex to analyse jobs" });
  expect(consent).not.toBeChecked();
  expect(consent).toHaveAccessibleDescription(/parts of your profile it needs to OpenAI/);
  expect(await section.findByText(/Signed in with ChatGPT/)).toBeVisible();
  expect(section.queryByRole("button", { name: "Test the connection" })).not.toBeInTheDocument();

  await userEvent.click(consent);
  expect(await section.findByRole("button", { name: "Test the connection" })).toBeVisible();
  const [, init] = sent("PUT", "/settings")[0]!;
  expect(JSON.parse(String(init?.body))).toEqual(SETTINGS); // The other settings are kept.
});

test("a test can be followed to its end", async () => {
  const section = await open();
  expect(await section.findByText("3 of 20")).toBeVisible();
  replies["POST /ai/test"] = { status: 202, body: TASK };
  replies["GET /tasks/9"] = { body: { ...TASK, status: "running" } };
  await userEvent.click(section.getByRole("button", { name: "Test the connection" }));
  expect(await section.findByText("Running")).toBeVisible();
  const done = { ...TASK, status: "completed", ended_at: "2026-12-27T04:00:09Z" };
  replies["GET /tasks/9"] = { body: done };
  replies["GET /ai/status"] = { body: { ...STATUS, used_today: 4, last_test: done } };
  expect(await screen.findByText(/The connection works/, {}, { timeout: 3000 })).toBeVisible();
  expect(await section.findByText("4 of 20")).toBeVisible();
  expect(section.getByText("Completed")).toBeVisible();
});

test("a running test is picked up after a reload and can be cancelled", async () => {
  replies["GET /ai/status"] = { body: { ...STATUS, last_test: { ...TASK, status: "running" } } };
  replies["GET /tasks/9"] = { body: { ...TASK, status: "running" } };
  replies["POST /tasks/9/cancel"] = { status: 202, body: { ...TASK, status: "running" } };
  const section = await open();
  await userEvent.click(await section.findByRole("button", { name: "Cancel" }));
  expect(await section.findByText("Stopping")).toBeVisible();
  const ended = { ...TASK, status: "cancelled" };
  replies["GET /tasks/9"] = { body: ended };
  replies["GET /ai/status"] = { body: { ...STATUS, last_test: ended } };
  expect(await section.findByText("Cancelled", {}, { timeout: 3000 })).toBeVisible();
  await waitFor(() =>
    expect(section.queryByRole("button", { name: "Cancel" })).not.toBeInTheDocument(),
  );
});

test("an older running copy is recognised", async () => {
  replies["GET /ai/status"] = {
    status: 404,
    body: { code: "not_found", message: "There is nothing at this address.", details: null },
  };
  const section = await open();
  expect(await section.findByText(/Close its window, then start it again/)).toBeVisible();
});

test("problems are explained", async () => {
  const failed = { ...TASK, status: "failed", error: "Your Codex usage limit has been reached." };
  replies["GET /ai/status"] = {
    body: { ...STATUS, ready: false, problem: "Codex is not signed in.", last_test: failed },
  };
  const section = await open();
  expect(await section.findByText(/Codex is not signed in/)).toBeVisible();
  expect(section.getByText("Failed")).toBeVisible();
  expect(section.getByText(/usage limit has been reached/)).toBeVisible();
  expect(section.getByRole("button", { name: "Test the connection" })).toBeDisabled();
});
