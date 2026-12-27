import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, test, vi } from "vitest";
import { createMemoryRouter } from "react-router";
import { RouterProvider } from "react-router/dom";
import { BackupSettings } from "./pages/BackupSettings";

// Synthetic data only.
const row = (name: string, reason: string) => ({
  name,
  reason,
  created_at: "2026-12-20T04:00:00Z",
  size: 2_340_000,
});
const STATE = {
  folder: "C:\\Synthetic\\backups",
  restore_pending: false,
  backups: [row("a.db", "manual"), row("b.db", "damaged")],
};
let replies: Record<string, { body: unknown; status?: number }>;
const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
  const reply = replies[`${init?.method ?? "GET"} ${url.replace("/api/v1", "")}`];
  if (!reply) throw new TypeError("offline");
  return new Response(JSON.stringify(reply.body), { status: reply.status ?? 200 });
});
const called = (method: string) =>
  fetchMock.mock.calls.filter(([, init]) => init?.method === method).map(([url]) => url);

beforeEach(() => {
  fetchMock.mockClear();
  vi.stubGlobal("fetch", fetchMock);
  replies = { "GET /backups": { body: STATE } };
  const router = createMemoryRouter([{ path: "/", element: <BackupSettings /> }]);
  render(<RouterProvider router={router} />);
});

test("a restore needs a yes, waits for the next start and can be cancelled", async () => {
  replies["POST /backups/a.db/restore"] = { body: { ...STATE, restore_pending: true } };
  replies["DELETE /restore"] = { body: STATE };
  // A damaged copy can only be deleted.
  const restore = await screen.findByRole("button", { name: /^Restore the backup/ });
  await userEvent.click(restore);
  await userEvent.click(screen.getByRole("button", { name: "Keep my present data" }));
  expect(called("POST")).toEqual([]);
  await userEvent.click(restore);
  await userEvent.click(screen.getByRole("button", { name: "Restore at next start" }));
  expect(await screen.findByText(/A restore is waiting/)).toBeVisible();
  await userEvent.click(screen.getByRole("button", { name: "Cancel the restore" }));
  await waitFor(() => expect(screen.queryByText(/A restore is waiting/)).toBeNull());
});

test("backups are made and deleted", async () => {
  replies["GET /backups"] = { body: STATE };
  replies["POST /backups"] = { body: { ...STATE, backups: [] }, status: 201 };
  replies["DELETE /backups/a.db"] = { body: { ...STATE, backups: [] } };
  expect(await screen.findByText("C:\\Synthetic\\backups")).toBeVisible();
  const [first] = screen.getAllByRole("button", { name: /^Delete the backup/ });
  await userEvent.click(first!);
  const dialog = within(await screen.findByRole("alertdialog"));
  await userEvent.click(dialog.getByRole("button", { name: "Delete" }));
  expect(await screen.findByText("There are no backups yet.")).toBeVisible();
  await userEvent.click(screen.getByRole("button", { name: "Back up now" }));
  await waitFor(() => expect(called("POST")).toEqual(["/api/v1/backups"]));
});
