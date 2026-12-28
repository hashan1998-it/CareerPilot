import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, test, vi } from "vitest";
import { App } from "./App";

// Synthetic data only.
const NOW = "2026-12-27T04:00:00Z";
const version = (n: number, origin = "edited") => ({
  id: n + 10,
  version: n,
  origin,
  created_at: NOW,
});
const CV = {
  full_name: "Nimal Testperson",
  email: null,
  phone: "",
  location: "",
  links: [],
  summary: "A developer.",
  skills: ["Python"],
  experience: [
    {
      title: "Engineer",
      company: "Example",
      location: "",
      start: "2020",
      end: null,
      current: true,
      description: "Built APIs",
    },
  ],
  education: [],
  certifications: [],
  languages: [],
  headline: "",
  show_photo: true,
  first_section: "auto",
  skill_groups: [],
  projects: [],
  achievements: [],
  references: [],
};
const LETTER = {
  full_name: "Nimal Testperson",
  email: null,
  phone: "",
  location: "",
  date: "27 December 2026",
  recipient: "Example Ltd",
  subject: "Application",
  greeting: "Dear Hiring Manager,",
  body: "One.\n\n[why]",
  closing: "Yours faithfully,",
};
const DOCUMENT = {
  ...version(2, "codex"),
  kind: "cv",
  job_id: 7,
  job_title: "Synthetic Engineer",
  company: "Example Ltd",
  content: CV,
  changes: {
    reworded: [{ place: "Summary", before: "", after: "A developer." }],
    refused: 1,
    terms: [
      { term: "Python", in_cv: true },
      { term: "Kubernetes", in_cv: false, proof: null },
      { term: "a degree", in_cv: false, proof: "BSc" },
    ],
    questions: [{ place: "Engineer, Example", line: "Built APIs", question: "How many?" }],
    left_out: [{ place: "Projects", text: "Lamp" }],
  },
  notes: ["Numbers that are not in your profile: 9."],
  versions: [version(2, "codex"), version(1, "profile")],
};
const NONE = { latest: null, task: null };
const STATE = {
  enabled: true,
  unavailable: null,
  draft_unavailable: null,
  cv: NONE,
  cover_letter: NONE,
};
const TASK = { id: 3, kind: "cv_draft", job_id: 7, status: "queued", error: null, created_at: NOW };

type Reply = { body: unknown; status?: number };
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
    .map(([, init]) => JSON.parse(String(init?.body)));

function open(path: string) {
  window.history.pushState({}, "", path);
  render(<App />);
}

beforeEach(() => {
  fetchMock.mockClear();
  vi.stubGlobal("fetch", fetchMock);
  replies = {
    "GET /settings": { body: { theme: "system" } },
    "GET /jobs/7": {
      body: {
        id: 7, title: "Synthetic Engineer", company: "Example Ltd", country: null, city: null,
        work_mode: "unknown", salary: null, published_at: NOW, expires_at: null, first_seen: NOW,
        last_seen: NOW, state: "active", listings: [], match: null, scoring: false,
        description: "x",
      },
    },
    "GET /jobs/7/documents": { body: STATE },
    "GET /documents/12": { body: DOCUMENT },
  };
});

test("a draft is asked for on request and can be opened", async () => {
  open("/jobs/7?tab=documents");
  const section = within(await screen.findByRole("region", { name: "CV" }));
  expect(section.getByText(/without your name, contact details/)).toBeVisible();
  expect(sent("POST")).toEqual([]);
  replies["POST /jobs/7/documents/draft"] = { status: 202, body: TASK };
  replies["GET /tasks/3"] = { body: { ...TASK, status: "completed" } };
  replies["GET /jobs/7/documents"] = {
    body: { ...STATE, cv: { latest: version(2, "codex"), task: { ...TASK, status: "completed" } } },
  };
  await userEvent.click(section.getByRole("button", { name: "Draft with Codex" }));
  const link = await section.findByRole("link", { name: "Open the CV" });
  expect(link).toHaveAttribute("href", "/documents/12");
  expect(sent("POST")).toEqual([{ kind: "cv" }]);
  expect(section.getByRole("button", { name: "New draft with Codex" })).toBeVisible();
});

test("documents can be started without Codex, but not without a profile", async () => {
  replies["GET /jobs/7/documents"] = { body: { ...STATE, enabled: false } };
  open("/jobs/7?tab=documents");
  const section = within(await screen.findByRole("region", { name: "CV" }));
  expect(section.getByRole("link", { name: "Turn it on in Settings" })).toBeVisible();
  expect(section.queryByRole("button", { name: /Codex$/ })).toHaveTextContent("Start without Codex");
  replies["POST /jobs/7/documents"] = { status: 201, body: DOCUMENT };
  await userEvent.click(section.getByRole("button", { name: "Start without Codex" }));
  expect(await screen.findByRole("heading", { name: "CV for Synthetic Engineer" })).toBeVisible();
});

test("a missing profile is explained", async () => {
  const unavailable = "Save your profile first.";
  replies["GET /jobs/7/documents"] = {
    body: { ...STATE, unavailable, draft_unavailable: unavailable },
  };
  open("/jobs/7?tab=documents");
  expect(await screen.findAllByRole("link", { name: "Go to your profile" })).toHaveLength(2);
  expect(screen.queryByRole("button", { name: /Codex/ })).not.toBeInTheDocument();
});

test("CV layout supports custom order and evidence review", async () => {
  open("/documents/12");
  expect(await screen.findByText(/Evidence estimate/)).toBeVisible();
  await userEvent.click(screen.getByText("Section order and visibility"));
  await userEvent.click(screen.getByRole("button", { name: "Move skills up" }));
  expect(screen.getByText("Reset section order")).toBeVisible();
  await userEvent.click(screen.getByText("Reset section order"));
  expect(screen.getByLabelText("First section on the CV")).toBeVisible();
});

test("a CV shows its check and changes, and an edit becomes a new version", async () => {
  open("/documents/12");
  expect(await screen.findByText("Numbers that are not in your profile: 9.")).toBeVisible();
  const changes = within(screen.getByRole("region", { name: "What Codex reworded" }));
  expect(changes.getByText(/kept in 1 place,/)).toBeVisible();
  expect(changes.getByText("(empty)")).toBeVisible();
  expect(screen.getByText(/covers 2 of the 3 things/)).toBeVisible();
  expect(screen.getByText("Kubernetes")).toBeVisible();
  expect(screen.getByText("In the CV in other words")).toBeVisible();
  expect(screen.getByText("How many?")).toBeVisible();
  expect(screen.getByRole("region", { name: "Left out for this job" })).toHaveTextContent("Lamp");
  expect(screen.getByRole("link", { name: "Download PDF" })).toHaveAttribute(
    "href",
    "/api/v1/documents/12/download?format=pdf",
  );

  const summary = screen.getByLabelText("Summary");
  await userEvent.clear(summary);
  await userEvent.type(summary, "Better.");
  expect(screen.getByText(/do not contain your unsaved changes/)).toBeVisible();
  replies["PATCH /documents/12"] = {
    status: 422,
    body: {
      message: "Some values are not valid.",
      details: [{ field: ["body", "content", "experience", 0, "start"], problem: "Use a year" }],
    },
  };
  const button = screen.getByRole("button", { name: "Save as version 3" });
  await userEvent.click(button);
  expect(await screen.findByText("Use a year")).toBeVisible();
  expect(screen.getByLabelText("Start")).toHaveFocus();
  expect(summary).toHaveValue("Better.");

  const content = { ...CV, summary: "Better." };
  const saved = {
    ...DOCUMENT,
    ...version(3),
    content,
    changes: null,
    notes: [],
    versions: [version(3), ...DOCUMENT.versions],
  };
  replies["PATCH /documents/12"] = { body: saved };
  replies["GET /documents/13"] = { body: saved };
  await userEvent.click(button);
  expect(await screen.findByText(/found nothing that differs/)).toBeVisible();
  expect(window.location.pathname).toBe("/documents/13"); // Without asking about lost changes.
  expect(sent("PATCH").at(-1)).toEqual({ content });
});

test("what was left out can be added back, and a CV has no references", async () => {
  const lamp = { name: "Lamp", technologies: "", links: [], description: "Made a lamp" };
  const left_out = [
    { place: "Projects", text: "Lamp", project: lamp },
    { place: "Summary", text: "Makes lamps", marked: "Makes **lamps**" },
    { place: "Engineer, Example", text: "Fixed bugs", marked: "Fixed **bugs**" },
    {
      place: "Skills",
      text: "Pottery",
      skills: ["Pottery"],
      skill_groups: [{ name: "Hobbies", skills: ["Pottery"] }],
    },
    { place: "Job that is gone", text: "A line" },
  ];
  replies["GET /documents/12"] = {
    body: {
      ...DOCUMENT,
      content: { ...CV, summary: "" },
      changes: { ...DOCUMENT.changes, left_out },
    },
  };
  replies["PATCH /documents/12"] = { status: 500, body: { message: "Synthetic problem." } };
  open("/documents/12");
  expect(await screen.findAllByRole("button", { name: /^Add back/ })).toHaveLength(4);
  for (const name of ["Lamp", "Makes lamps", "Fixed bugs", "Pottery"]) {
    await userEvent.click(screen.getByRole("button", { name: `Add back: ${name}` }));
    expect(screen.getByRole("button", { name: `Added: ${name}` })).toHaveFocus();
  }
  await userEvent.click(screen.getByRole("button", { name: "Added: Fixed bugs" })); // Not twice.
  expect(screen.queryByText(/references/i)).not.toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Save as version 3" }));
  const { content } = sent("PATCH").at(-1);
  expect(content.projects).toEqual([lamp]);
  expect(content.experience[0].description).toBe("Built APIs\nFixed **bugs**");
  expect([...content.skills].sort()).toEqual(["Pottery", "Python"]);
  expect(content.skill_groups).toEqual([{ name: "Hobbies", skills: ["Pottery"] }]);
  expect(content.summary).toBe("Makes **lamps**");
  expect(content.references).toEqual([]);
});

test("the preview says how much more fits", async () => {
  replies["GET /documents/12/preview"] = {
    body: { total: 1, pages: ["data:image/png;base64,AAAA"], room: 6 },
  };
  open("/documents/12");
  await userEvent.click(await screen.findByRole("tab", { name: "Preview" }));
  expect(await screen.findByText(/room for about 6 more lines/)).toBeVisible();
});

test("an older letter can be used again, and leaving with changes asks first", async () => {
  const letter = {
    ...DOCUMENT,
    kind: "cover_letter",
    content: LETTER,
    changes: null,
    versions: [version(3), version(2)],
  };
  replies["GET /documents/12"] = { body: letter };
  replies["PATCH /documents/12"] = { status: 500, body: { message: "Synthetic problem." } };
  open("/documents/12");
  expect(await screen.findByText(/older version. The newest is version 3/)).toBeVisible();
  await userEvent.click(screen.getByRole("button", { name: "Use this version again" }));
  expect(sent("PATCH")).toEqual([{ content: LETTER }]);
  expect(await screen.findByText(/Synthetic problem/)).toBeVisible();

  await userEvent.type(screen.getByLabelText("Text"), " More");
  expect(screen.queryByRole("button", { name: "Use this version again" })).not.toBeInTheDocument();
  await userEvent.click(screen.getByRole("link", { name: "Back to the job" }));
  expect(await screen.findByText("Leave without saving?")).toBeVisible();
});

test("the preview shows the pages, and the list names each document", async () => {
  replies["GET /documents/12/preview"] = {
    body: { total: 12, pages: ["data:image/png;base64,AAAA"], room: 0 },
  };
  open("/documents/12");
  await userEvent.click(await screen.findByRole("tab", { name: "Preview" }));
  expect(await screen.findByRole("img", { name: /Page 1 of 12/ })).toBeVisible();
  expect(screen.getByText(/Only the first 1 are shown/)).toBeVisible();
  expect(screen.getByText(/shorten the summary first/)).toBeVisible();
  replies["GET /documents"] = { body: [DOCUMENT] };
  await userEvent.click(screen.getByRole("link", { name: "Documents" }));
  expect(await screen.findByRole("link", { name: "CV for Synthetic Engineer" })).toBeVisible();
});

test("one version is deleted after a question, and the next one opens", async () => {
  replies["DELETE /documents/12?all_versions=false"] = { status: 204, body: null };
  replies["GET /documents/11"] = {
    body: { ...DOCUMENT, ...version(1, "profile"), versions: [version(1, "profile")] },
  };
  open("/documents/12");
  await userEvent.type(await screen.findByLabelText("Summary"), " Unsaved");
  await userEvent.click(screen.getByRole("button", { name: "Delete this version" }));
  await userEvent.click(screen.getByRole("button", { name: "Keep it" }));
  expect(screen.getByLabelText("Summary")).toHaveValue("A developer. Unsaved");
  await userEvent.click(screen.getByRole("button", { name: "Delete this version" }));
  await userEvent.click(screen.getByRole("button", { name: "Delete" }));
  await waitFor(() => expect(window.location.pathname).toBe("/documents/11"));
  // The last version can only be deleted as the whole document.
  await waitFor(() =>
    expect(screen.queryByRole("button", { name: "Delete this version" })).toBeNull(),
  );
  expect(await screen.findByRole("button", { name: "Delete the whole CV" })).toBeVisible();
});

test("a document is deleted from the list", async () => {
  replies["GET /documents"] = { body: [DOCUMENT] };
  replies["DELETE /documents/12?all_versions=true"] = { status: 204, body: null };
  open("/documents");
  await userEvent.click(
    await screen.findByRole("button", { name: "Delete: CV for Synthetic Engineer" }),
  );
  replies["GET /documents"] = { body: [] };
  await userEvent.click(screen.getByRole("button", { name: "Delete" }));
  expect(await screen.findByText("No documents yet")).toBeVisible();
});
