import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, test, vi } from "vitest";
import { App } from "./App";

const AI_OFF = { ai_enabled: false, ai_daily_limit: 20 };
// Synthetic data only.
const PROFILE = {
  full_name: "Nimal Testperson",
  email: "nimal@example.com",
  phone: "",
  location: "Colombo",
  links: [],
  summary: "",
  skills: ["Python"],
  experience: [
    {
      start: "2021",
      end: "2023",
      title: "Engineer",
      company: "Example Ltd",
      location: "",
      current: false,
      description: "",
    },
  ],
  education: [],
  certifications: [],
  languages: [],
  headline: "",
  show_photo: true,
  show_references: false,
  skill_groups: [],
  projects: [],
  achievements: [],
  references: [],
};
const PREFERENCES = {
  roles: [],
  locations: [],
  work_modes: [],
  salary: null,
  eligibility: { countries: [], willing_to_relocate: null },
};
const saved = { version: 3, updated_at: "2026-12-27T04:00:00Z", profile: PROFILE, has_photo: false };

type Reply = { body: unknown; status?: number };
let replies: Record<string, Reply>;
const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
  const reply = replies[`${init?.method ?? "GET"} ${url.replace("/api/v1", "")}`];
  if (!reply) throw new TypeError("offline");
  return new Response(JSON.stringify(reply.body), { status: reply.status ?? 200 });
});
const sent = (path: string) => {
  const call = fetchMock.mock.calls.findLast(
    ([url, init]) => url === `/api/v1${path}` && init?.method === "PUT",
  );
  return call && JSON.parse(String(call[1]?.body));
};

async function open() {
  window.history.pushState({}, "", "/profile");
  render(<App />);
  return screen.findByLabelText(/Full name/);
}

const cv = new File(["synthetic"], "cv.pdf");

beforeEach(() => {
  fetchMock.mockClear();
  vi.stubGlobal("fetch", fetchMock);
  replies = {
    "GET /settings": { body: { theme: "system", discovery_interval_hours: 12, ...AI_OFF } },
    "GET /profile": { body: saved },
    "GET /preferences": { body: PREFERENCES },
  };
});

test("an imported CV fills the form, keeps what it did not mention and saves nothing", async () => {
  replies["POST /profile/import"] = {
    body: {
      profile: { ...PROFILE, full_name: "Nimal T. Person", location: "", skills: ["Java", "SQL"] },
      unplaced: "Chess club",
      warnings: ["Not found in the CV: education."],
    },
  };
  const name = await open();
  await userEvent.upload(screen.getByLabelText("CV file"), cv);
  expect(await screen.findByText("Check the details from your CV")).toHaveFocus();
  expect(name).toHaveValue("Nimal T. Person");
  expect(screen.getByLabelText("Location")).toHaveValue("Colombo");
  expect(screen.getByLabelText("Skills")).toHaveValue("Java\nSQL");
  expect(screen.getByLabelText(/without a place/)).toHaveValue("Chess club");
  expect(screen.getByText("Not found in the CV: education.")).toBeVisible();
  expect(sent("/profile")).toBeUndefined();

  replies["PUT /profile"] = { body: { ...saved, version: 4 } };
  await userEvent.click(screen.getByRole("button", { name: "Confirm and save" }));
  expect(await screen.findByText("Profile saved.")).toBeVisible();
  expect(sent("/profile").version).toBe(3);
  expect(sent("/profile").profile.skills).toEqual(["Java", "SQL"]);
  expect(screen.queryByText("Check the details from your CV")).not.toBeInTheDocument();
});

test("an unreadable CV is explained and leaves the form alone", async () => {
  replies["POST /profile/import"] = { status: 422, body: { message: "This looks like a scan." } };
  const name = await open();
  await userEvent.upload(screen.getByLabelText("CV file"), cv);
  expect(await screen.findByRole("alert")).toHaveTextContent("This looks like a scan.");
  expect(name).toHaveValue("Nimal Testperson");
});

test("importing over unsaved changes asks first", async () => {
  const name = await open();
  await userEvent.type(name, " Edited");
  await userEvent.upload(screen.getByLabelText("CV file"), cv);
  const dialog = await screen.findByRole("alertdialog");
  await userEvent.click(within(dialog).getByRole("button", { name: "Cancel" }));
  expect(name).toHaveValue("Nimal Testperson Edited");
  expect(fetchMock.mock.calls.some(([url]) => url.endsWith("/import"))).toBe(false);
});

test("problems found by the server appear beside their fields", async () => {
  replies["PUT /profile"] = {
    status: 422,
    body: {
      message: "Some values are not valid.",
      details: [
        { field: ["body", "profile", "experience", 0], problem: "The end is before the start" },
        { field: ["body", "profile", "links", 1], problem: "Enter a full web address" },
      ],
    },
  };
  await open();
  await userEvent.type(screen.getByLabelText("Links"), "https://example.com{Enter}{Enter}oops");
  await userEvent.click(screen.getByRole("button", { name: "Confirm and save" }));
  expect(await screen.findByText("oops: Enter a full web address")).toBeVisible();
  const links = screen.getByLabelText("Links");
  expect(links).toHaveFocus();
  expect(links).toHaveAccessibleDescription(/oops: Enter a full web address/);
  const job = screen.getByRole("group", { name: "Experience 1" });
  expect(within(job).getByLabelText("End")).toHaveAccessibleDescription(/before the start/);
  expect(screen.getByRole("alert")).toHaveTextContent("Check the highlighted fields");
});

test("jobs can be added and removed, and a current job has no end date", async () => {
  await open();
  await userEvent.click(screen.getByRole("button", { name: "Add a job" }));
  const second = screen.getByRole("group", { name: "Experience 2" });
  expect(within(second).getByLabelText(/Job title/)).toHaveFocus();
  await userEvent.keyboard("Lead");
  await userEvent.type(within(second).getByLabelText("End"), "2024");
  await userEvent.click(within(second).getByLabelText("I work here now"));
  expect(within(second).getByLabelText("End")).toHaveValue("");
  expect(within(second).getByLabelText("End")).toBeDisabled();
  await userEvent.click(screen.getByRole("button", { name: "Remove experience 1" }));
  expect(screen.getByRole("button", { name: "Add a job" })).toHaveFocus();
  replies["PUT /profile"] = { body: saved };
  await userEvent.click(screen.getByRole("button", { name: "Confirm and save" }));
  await waitFor(() => expect(sent("/profile")).toBeDefined());
  expect(sent("/profile").profile.experience).toEqual([
    expect.objectContaining({ title: "Lead", current: true, end: null }),
  ]);
});

test("discarding goes back to the saved profile", async () => {
  const name = await open();
  expect(screen.queryByRole("button", { name: "Discard changes" })).not.toBeInTheDocument();
  await userEvent.clear(name);
  await userEvent.click(screen.getByRole("button", { name: "Discard changes" }));
  await userEvent.click(await screen.findByRole("button", { name: "Discard" }));
  expect(name).toHaveValue("Nimal Testperson");
  await waitFor(() => expect(screen.getByRole("heading", { level: 1 })).toHaveFocus());
});

test("leaving with unsaved changes asks first", async () => {
  await userEvent.type(await open(), " Edited");
  const event = new Event("beforeunload", { cancelable: true });
  window.dispatchEvent(event);
  expect(event.defaultPrevented).toBe(true);

  const settings = () => screen.getByRole("link", { name: "Settings", hidden: true });
  await userEvent.click(settings());
  await userEvent.click(await screen.findByRole("button", { name: "Stay here" }));
  expect(screen.getByLabelText(/Full name/)).toHaveValue("Nimal Testperson Edited");
  await userEvent.click(settings());
  await userEvent.click(await screen.findByRole("button", { name: "Leave" }));
  expect(await screen.findByRole("heading", { level: 1, name: "Settings" })).toBeVisible();
});

test("preferences are saved separately and keep unsaved profile edits", async () => {
  const name = await open();
  await userEvent.type(name, " Edited");
  await userEvent.click(screen.getByRole("tab", { name: "Job preferences" }));
  await userEvent.type(screen.getByLabelText("Job titles"), "Backend Engineer");
  await userEvent.click(screen.getByLabelText("Remote"));
  await userEvent.type(screen.getByLabelText("Amount"), "lots");
  await userEvent.click(screen.getByRole("button", { name: "Save preferences" }));
  expect(screen.getByLabelText("Amount")).toHaveAccessibleDescription(/whole number/);
  expect(sent("/preferences")).toBeUndefined();

  await userEvent.clear(screen.getByLabelText("Amount"));
  await userEvent.type(screen.getByLabelText("Amount"), "150,000");
  const expected = {
    ...PREFERENCES,
    roles: ["Backend Engineer"],
    work_modes: ["remote"],
    salary: { minimum: 150000, currency: "LKR", period: "month" },
  };
  replies["PUT /preferences"] = { body: expected };
  await userEvent.click(screen.getByRole("button", { name: "Save preferences" }));
  expect(await screen.findByText("Preferences saved.")).toBeVisible();
  expect(sent("/preferences")).toEqual(expected);
  expect(name).toHaveValue("Nimal Testperson Edited");
});

test("skill groups are edited as lines and keep commas in brackets", async () => {
  replies["GET /profile"] = {
    body: {
      ...saved,
      profile: {
        ...PROFILE,
        skills: ["Vitest", "Playwright", "Chess"],
        skill_groups: [{ name: "Testing", skills: ["Vitest", "Playwright"] }],
      },
    },
  };
  await open();
  const skills = screen.getByLabelText("Skills");
  expect(skills).toHaveValue("Testing: Vitest, Playwright\nChess");
  await userEvent.type(skills, "\nCloud: AWS (EC2, S3), Docker");
  replies["PUT /profile"] = { body: { ...saved, version: 4 } };
  await userEvent.click(screen.getByRole("button", { name: "Confirm and save" }));
  await waitFor(() => expect(sent("/profile")).toBeDefined());
  expect(sent("/profile").profile.skills).toEqual([
    "Vitest",
    "Playwright",
    "AWS (EC2, S3)",
    "Docker",
    "Chess",
  ]);
  expect(sent("/profile").profile.skill_groups).toEqual([
    { name: "Testing", skills: ["Vitest", "Playwright"] },
    { name: "Cloud", skills: ["AWS (EC2, S3)", "Docker"] },
  ]);
});

test("the photo of an imported CV is saved only when the user chooses it", async () => {
  replies["POST /profile/import"] = {
    body: { profile: PROFILE, unplaced: "", warnings: [], photo: btoa("synthetic") },
  };
  replies["PUT /profile/photo"] = { body: { ...saved, has_photo: true } };
  replies["DELETE /profile/photo"] = { body: saved };
  await open();
  const requests = (method: string) =>
    fetchMock.mock.calls.filter(
      ([url, init]) => url === "/api/v1/profile/photo" && init?.method === method,
    ).length;
  expect(screen.queryByRole("img", { name: /printed on your CV/ })).not.toBeInTheDocument();
  await userEvent.upload(screen.getByLabelText("CV file"), cv);
  const use = await screen.findByRole("button", { name: "Use the photo from this CV" });
  expect(requests("PUT")).toBe(0);
  await userEvent.click(use);
  expect(await screen.findByRole("img", { name: /printed on your CV/ })).toBeVisible();
  expect(requests("PUT")).toBe(1);
  await userEvent.click(screen.getByRole("button", { name: "Remove photo" }));
  await waitFor(() => expect(screen.queryByRole("img", { name: /printed/ })).toBeNull());
  expect(requests("DELETE")).toBe(1);
});
