import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import { App } from "./App";

const healthy = {
  app: "careerpilot",
  version: "0.1.0",
  status: "ok",
  database: "ok",
  schema_revision: "0001",
};

function reply(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status });
}

afterEach(() => vi.unstubAllGlobals());

test("shows that the app and database are ready", async () => {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue(reply(healthy)));
  render(<App />);
  expect(screen.getByRole("status")).toHaveTextContent("Checking");
  expect(await screen.findByText(/database is ready/)).toBeVisible();
  expect(screen.getByText("Version 0.1.0")).toBeVisible();
  expect(screen.queryByRole("button")).not.toBeInTheDocument();
});

test("explains a database problem", async () => {
  const body = { ...healthy, status: "degraded", database: "unavailable", schema_revision: null };
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue(reply(body, 503)));
  render(<App />);
  expect(await screen.findByText(/cannot read your local database/)).toBeVisible();
});

test("recovers by keyboard after the app was offline", async () => {
  const fetch = vi.fn().mockRejectedValueOnce(new TypeError("offline"));
  fetch.mockResolvedValue(reply(healthy));
  vi.stubGlobal("fetch", fetch);
  render(<App />);
  expect(await screen.findByText(/not responding/)).toBeVisible();
  await userEvent.tab();
  expect(screen.getByRole("button", { name: "Check again" })).toHaveFocus();
  await userEvent.keyboard("{Enter}");
  expect(await screen.findByText(/database is ready/)).toBeVisible();
});

test("does not trust an unexpected response", async () => {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue(reply({ hello: "world" })));
  render(<App />);
  expect(await screen.findByText(/not responding/)).toBeVisible();
});
