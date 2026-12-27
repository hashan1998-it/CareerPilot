import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, test, vi } from "vitest";
import { App } from "./App";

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
  first_seen: NOW,
  last_seen: NOW,
  state: "active",
  listings: [],
  match: null,
  scoring: false,
  description: "Synthetic advert",
  application_status: null,
};
const item = (question: string, answer = "") => ({
  question,
  kind: "behavioural",
  tip: "Tell one story.",
  answer,
});
const MOCK = {
  id: 4,
  created_at: NOW,
  items: [item("First question?", "My first answer"), item("Second question?"), item("Third?")],
  feedback: null as unknown,
  feedback_at: null as string | null,
};
const FEEDBACK = {
  summary: "A fair start.",
  priorities: ["End with the result"],
  answers: [
    {
      number: 1,
      question: "First question?",
      answer: "My <b>first</b> answer",
      not_in_profile: ["Kubernetes"],
      rating: "good_start",
      good: ["Clear"],
      improve: ["Say what changed"],
      missing: ["result"],
      quote: null,
      follow_up: "And then?",
    },
  ],
  removed: 0,
};
const PREP = {
  questions: [
    {
      question: "How do you use Python?",
      kind: "technical",
      why: "It is required.",
      advert_quote: "Good <i>Python</i>",
      profile_quote: null,
      tip: "Be concrete.",
    },
  ],
  stories: [
    {
      theme: "Booking APIs",
      profile_quote: "Build booking APIs",
      situation: "Why was it needed?",
      task: "What was yours?",
      action: "What did you do?",
      result: "What changed?",
    },
  ],
  review: ["SQL"],
  to_ask: ["Who is in the team?"],
  removed: 0,
};
const NO_PREP = {
  result: null as unknown,
  created_at: null,
  outdated: false,
  task: null,
  unavailable: null as string | null,
};
const PAGE = {
  enabled: true,
  interviews: [] as unknown[],
  prep: NO_PREP,
  basic: [{ question: "Tell me about yourself.", kind: "experience", tip: "Two minutes." }],
  mocks: [MOCK],
  feedback_task: null as unknown,
};
const TASK = {
  id: 9,
  kind: "interview_feedback",
  status: "queued",
  created_at: NOW,
  started_at: null,
  ended_at: null,
  error: null,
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

function open(path = "/jobs/7?tab=interview") {
  window.history.pushState({}, "", path);
  render(<App />);
}
const show = (more: Partial<typeof PAGE>) => {
  replies["GET /jobs/7/interview"] = { body: { ...PAGE, ...more } };
};

beforeEach(() => {
  fetchMock.mockClear();
  vi.stubGlobal("fetch", fetchMock);
  replies = {
    "GET /settings": { body: { theme: "system", discovery_interval_hours: 4 } },
    "GET /jobs/7": { body: JOB },
    "GET /jobs/7/application": { body: { application: null, steps: [] } },
    "GET /interviews": { body: { upcoming: [], jobs: [] } },
    "PATCH /mock-interviews/4": { body: MOCK },
  };
  show({});
});

test("answers are saved while typing, without a button", async () => {
  open();
  const field = await screen.findByLabelText("Second question?");
  expect(screen.getByText("Question 2 of 3")).toBeVisible(); // The first one without an answer.
  await userEvent.type(field, "I asked for help");
  await waitFor(
    () =>
      expect(sent("PATCH")).toEqual([
        ["/mock-interviews/4", { answers: ["My first answer", "I asked for help", ""] }],
      ]),
    { timeout: 3000 },
  );
  expect(await screen.findByText(/2 of 3 answered. Saved./)).toBeVisible();
  await userEvent.click(screen.getByRole("button", { name: "Next" }));
  expect(screen.getByLabelText("Third?")).toHaveFocus();
});

test("leaving the page at once still saves the answer", async () => {
  open();
  fireEvent.change(await screen.findByLabelText("Second question?"), {
    target: { value: "Last words" },
  });
  fireEvent.click(screen.getByRole("link", { name: "Interview Prep" }));
  expect(await screen.findByText("Nothing prepared yet")).toBeVisible();
  await waitFor(() => expect(sent("PATCH")[0]?.[1].answers[1]).toBe("Last words"));
});

test("a failed save is shown, guarded and can be repeated", async () => {
  delete replies["PATCH /mock-interviews/4"];
  open();
  await userEvent.type(await screen.findByLabelText("Second question?"), "Kept");
  await userEvent.click(screen.getByRole("button", { name: "Get feedback" }));
  expect(await screen.findByText(/Not saved. CareerPilot is not responding/)).toBeVisible();
  expect(sent("POST")).toEqual([]); // Never feedback on an older text.
  await userEvent.click(screen.getByRole("link", { name: "Interview Prep" }));
  expect(await screen.findByText("Leave without saving?")).toBeVisible();
  await userEvent.click(screen.getByRole("button", { name: "Stay here" }));
  replies["PATCH /mock-interviews/4"] = { body: MOCK };
  await userEvent.click(screen.getByRole("button", { name: "Try again" }));
  await waitFor(() => expect(screen.queryByText(/Not saved/)).toBeNull());
  expect(screen.getByLabelText("Second question?")).toHaveValue("Kept");
});

test("feedback is asked for all answers together and then shown", async () => {
  replies["POST /mock-interviews/4/feedback"] = { body: TASK, status: 202 };
  replies["GET /tasks/9"] = { body: { ...TASK, status: "completed", ended_at: NOW } };
  open();
  const ask = await screen.findByRole("button", { name: "Get feedback" });
  show({ mocks: [{ ...MOCK, feedback: FEEDBACK, feedback_at: NOW }] });
  await userEvent.click(ask);
  expect(await screen.findByText("A fair start.")).toBeVisible();
  expect(screen.getByText("My <b>first</b> answer")).toBeVisible();
  expect(screen.getByText(/Not in your profile: Kubernetes. Only say it if it is/)).toBeVisible();
  expect(screen.getByText("Missing from the story: result.")).toBeVisible();
  expect(sent("POST")).toEqual([["/mock-interviews/4/feedback", {}]]);
});

test("without Codex there are general questions and practice, but no feedback", async () => {
  show({ enabled: false });
  open();
  expect(await screen.findByText("Tell me about yourself.")).toBeVisible();
  expect(screen.getByLabelText("Second question?")).toBeEnabled();
  expect(screen.getAllByText(/Codex is turned off/)).toHaveLength(2);
  expect(screen.queryByRole("button", { name: "Get feedback" })).toBeNull();
});

test("the preparation shows quotes as text and asks for the user's own story", async () => {
  show({ prep: { ...NO_PREP, result: PREP } });
  open();
  expect(await screen.findByText("How do you use Python?")).toBeVisible();
  expect(screen.getByText("Good <i>Python</i>")).toBeVisible();
  expect(screen.getByText("What changed?")).toBeVisible();
  expect(screen.getByText("Who is in the team?")).toBeVisible();
  expect(screen.queryByText("Tell me about yourself.")).toBeNull();
});

test("an interview date is added in the user's own time zone", async () => {
  replies["POST /jobs/7/interviews"] = { body: {}, status: 201 };
  open();
  fireEvent.change(await screen.findByLabelText(/^Date and time/), {
    target: { value: "2027-01-05T10:30" },
  });
  await userEvent.type(screen.getByLabelText("Place, link or people"), "Online");
  await userEvent.click(screen.getByRole("button", { name: "Add date" }));
  const scheduled_at = new Date("2027-01-05T10:30").toISOString();
  await waitFor(() =>
    expect(sent("POST")).toEqual([["/jobs/7/interviews", { scheduled_at, notes: "Online" }]]),
  );
});

test("an earlier mock interview can be deleted after a question", async () => {
  replies["DELETE /mock-interviews/2"] = { status: 204 };
  show({ mocks: [MOCK, { ...MOCK, id: 2, items: [item("Old question?", "Old answer")] }] });
  open();
  await userEvent.click(await screen.findByText(/1 of 1 answered/));
  expect(screen.getByText("Old answer")).toBeVisible();
  await userEvent.click(screen.getByRole("button", { name: "Delete" }));
  const dialog = within(await screen.findByRole("alertdialog"));
  await userEvent.click(dialog.getByRole("button", { name: "Delete" }));
  await waitFor(() => expect(sent("DELETE")).toEqual([["/mock-interviews/2", null]]));
});

test("the overview lists dates and practised jobs", async () => {
  const job = { job_id: 7, job_title: "Synthetic Engineer", company: "Example Ltd" };
  replies["GET /interviews"] = {
    body: {
      upcoming: [{ ...job, id: 1, scheduled_at: "2027-01-05T05:00:00Z", notes: "Online" }],
      jobs: [{ ...job, prepared: true, mocks: 1 }],
    },
  };
  open("/interviews");
  const next = within(await screen.findByRole("region", { name: "Coming up" }));
  expect(next.getByRole("link")).toHaveAttribute("href", "/jobs/7?tab=interview");
  expect(screen.getByText("Questions prepared, 1 mock interview")).toBeVisible();
});
