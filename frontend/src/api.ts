export interface Health {
  app: "careerpilot";
  version: string;
  status: "ok" | "degraded";
  database: "ok" | "unavailable";
  schema_revision: string | null;
}

export type Theme = "system" | "light" | "dark";

export interface Settings {
  theme: Theme;
  discovery_interval_hours: number;
  /** Also the consent to send text to Codex. */
  ai_enabled: boolean;
  ai_daily_limit: number;
}

export interface SourceHealth {
  key: string;
  name: string;
  enabled: boolean;
  last_status: "running" | "succeeded" | "failed" | "interrupted" | null;
  last_run_at: string | null;
}

export interface Dashboard {
  new_jobs: number;
  strong_matches: number;
  active_applications: number;
  reminders_due: number;
  sources: SourceHealth[];
}

export interface Experience {
  title: string;
  company: string;
  location: string;
  start: string | null;
  end: string | null;
  current: boolean;
  description: string;
}

export interface Education {
  qualification: string;
  institution: string;
  grade: string;
  score: string;
  start: string | null;
  end: string | null;
  details: string;
}

export interface Project {
  name: string;
  technologies: string;
  links: string[];
  description: string;
}

export interface Achievement {
  text: string;
  date: string | null;
}

export interface Reference {
  name: string;
  role: string;
  organisation: string;
  email: string | null;
  phone: string;
}

export type FirstSection = "auto" | "experience" | "projects" | "education" | "skills";
export type CvSection = Exclude<FirstSection, "auto"> | "summary" | "languages" | "achievements" | "certifications";

export interface Profile {
  full_name: string;
  headline: string;
  show_photo: boolean;
  /** What a CV starts with after the summary. */
  first_section: FirstSection;
  cv_theme?: "classic" | "navy" | "minimal";
  hidden_sections?: CvSection[];
  section_order?: CvSection[];
  academic_awards?: boolean;
  email: string | null;
  phone: string;
  location: string;
  links: string[];
  summary: string;
  /** All of them, those in a group first. */
  skills: string[];
  skill_groups: { name: string; skills: string[] }[];
  experience: Experience[];
  education: Education[];
  projects: Project[];
  certifications: string[];
  languages: string[];
  achievements: Achievement[];
  /** Kept in the profile only. A CV never has any. */
  references: Reference[];
}

/** Version 0 without a profile means that nothing has been confirmed yet. */
export interface SavedProfile {
  has_photo: boolean;
  version: number;
  updated_at: string | null;
  profile: Profile | null;
}

/** A line, a project or skills. The place is a job, a project, "Summary", "Projects" or "Skills". */
export interface LeftOut {
  place: string;
  text: string;
  /** The line with its marks for bold words. */
  marked?: string;
  project?: Project;
  skills?: string[];
  skill_groups?: Profile["skill_groups"];
}

export interface CvDraft {
  /** Without the choices of what to show, which a CV does not say. */
  profile: Omit<Profile, "show_photo" | "first_section" | "cv_theme" | "hidden_sections" | "section_order" | "academic_awards">;
  /** A PNG picture as base64 text. */
  photo: string | null;
  unplaced: string;
  warnings: string[];
}

export type WorkMode = "onsite" | "hybrid" | "remote";

export interface Preferences {
  roles: string[];
  locations: string[];
  work_modes: WorkMode[];
  salary: { minimum: number; currency: string; period: "month" | "year" } | null;
  eligibility: { countries: string[]; willing_to_relocate: boolean | null };
}

export type JobMode = WorkMode | "unknown";

/** Null and "unknown" mean that the source did not say. */
export interface Job {
  id: number;
  title: string;
  company: string | null;
  country: string | null;
  city: string | null;
  location_text: string | null;
  work_mode: JobMode;
  employment_type: string | null;
  salary: {
    min: number | null;
    max: number | null;
    currency: string | null;
    period: string | null;
  } | null;
  published_at: string | null;
  expires_at: string | null;
  first_seen: string;
  last_seen: string;
  state: "active" | "expired" | "archived";
  listings: { source: string; name: string; url: string | null }[];
  match: MatchSummary | null;
  /** Null if the user has not saved this job. */
  application_status: ApplicationStatus | null;
}

export type Eligibility = "pass" | "fail" | "unknown";

export interface MatchSummary {
  score: number;
  eligibility: Eligibility;
}

export type MatchPart =
  | "skills"
  | "experience"
  | "preferences"
  | "education"
  | "direction"
  | "industry";

/** How the fixed rules reached the score. */
export interface Match extends MatchSummary {
  parts: { key: MatchPart; weight: number; points: number; known: boolean; reasons: string[] }[];
  matched_skills: { name: string; via: string | null }[];
  missing_skills: { name: string; optional: boolean }[];
  checks: { status: Eligibility; reason: string; quote: string | null }[];
}

export interface JobDetail extends Job {
  description: string | null;
  match: Match | null;
  /** A score is on its way. */
  scoring: boolean;
}

export interface JobPage {
  total: number;
  items: Job[];
  /** Open jobs still waiting for a score. Null until a profile has been saved. */
  unscored: number | null;
}

export interface NewJob {
  title: string;
  company: string;
  url: string;
  country: string;
  city: string;
  work_mode: JobMode;
  description: string;
}

export interface JobSource {
  id: number;
  key: string;
  name: string;
  homepage: string | null;
  kind: "feed" | "employer";
  enabled: boolean;
  activity: "idle" | "waiting" | "running";
  last_status: SourceHealth["last_status"];
  last_run_at: string | null;
  last_error: string | null;
  found: number | null;
  added: number | null;
  next_run_at: string | null;
}

/** Work that Codex does in the background. */
export interface Task {
  id: number;
  kind: string;
  job_id: number | null;
  status: "queued" | "running" | "failed" | "cancelled" | "completed";
  error_code: string | null;
  error: string | null;
  result_json: Record<string, unknown> | null;
  created_at: string;
  started_at: string | null;
  ended_at: string | null;
}

export type RequirementStatus = "met" | "partly" | "not_shown" | "unclear";

export interface JobReport {
  summary: string;
  requirements: {
    requirement: string;
    importance: "required" | "advantage";
    status: RequirementStatus;
    advert_quote: string;
    profile_quote: string | null;
    explanation: string;
  }[];
  conditions: { condition: string; advert_quote: string }[];
  keywords: { term: string; in_profile: boolean }[];
  unknowns: string[];
  recommendation: "apply" | "consider" | "skip" | "unclear";
  reasons: string[];
  /** Statements left out because their quote was not found. */
  removed: number;
}

export interface CompanyReport {
  summary: string;
  facts: { topic: string; statement: string; advert_number: number; quote: string }[];
  concerns: { concern: string; advert_number: number; quote: string }[];
  not_found: string[];
  questions: string[];
  removed: number;
  sources: { number: number; job_id: number; title: string; posted: string | null }[];
}

export interface Report<T> {
  result: T | null;
  created_at: string | null;
  /** The advert, the profile or the preferences have changed since. */
  outdated: boolean;
  task: Task | null;
  /** Why a report cannot be made now. */
  unavailable: string | null;
}

export interface Reports {
  enabled: boolean;
  job: Report<JobReport>;
  company: Report<CompanyReport>;
}

export type DocumentKind = "cv" | "cover_letter";

export interface Version {
  id: number;
  version: number;
  origin: "profile" | "codex" | "edited";
  created_at: string;
}

/** The newest version of a document. */
export interface DocumentRow extends Version {
  kind: DocumentKind;
  job_id: number;
  job_title: string;
  company: string | null;
}

export interface Letter {
  full_name: string;
  email: string | null;
  phone: string;
  location: string;
  date: string;
  recipient: string;
  subject: string;
  greeting: string;
  body: string;
  closing: string;
}

export interface Term {
  priority?: "required" | "core" | "preferred" | "unspecified";
  term: string;
  /** In the same words, or as a known skill. */
  in_cv: boolean;
  /** Otherwise the passage of the CV that says it in other words. */
  proof?: string | null;
}

interface DocumentBase extends DocumentRow {
  /** For a CV drafted by Codex: what it reworded, how much was not used, and more help. */
  changes: {
    reworded: { place: string; before: string; after: string }[];
    refused: number;
    /** What matters most in the advert. Older drafts do not have it. */
    terms?: Term[];
    /** Facts that only the user knows and that would make a line stronger. */
    questions?: { place: string; line: string; question: string }[];
    /** What does not help for this job. The profile still has it. */
    left_out?: LeftOut[];
  } | null;
  /** What the fact check found. */
  notes: string[];
  versions: Version[];
}
export type CareerDocument =
  | (DocumentBase & { kind: "cv"; content: Profile })
  | (DocumentBase & { kind: "cover_letter"; content: Letter });

export interface JobDocument {
  latest: Version | null;
  task: Task | null;
}

export interface JobDocuments {
  prompts?: string[];
  enabled: boolean;
  /** Why no document can be started. */
  unavailable: string | null;
  /** Why Codex cannot write a draft. */
  draft_unavailable: string | null;
  cv: JobDocument;
  cover_letter: JobDocument;
}

export type ApplicationStatus =
  | "saved"
  | "preparing"
  | "applied"
  | "screening"
  | "assessment"
  | "interview"
  | "offer"
  | "accepted"
  | "rejected"
  | "withdrawn"
  | "expired"
  | "no_response";

export interface Reminder {
  id: number;
  application_id: number;
  job_id: number;
  job_title: string;
  company: string | null;
  due_at: string;
  note: string;
  completed_at: string | null;
}

/** A saved job or an application. */
export interface ApplicationRow {
  id: number;
  job_id: number;
  job_title: string;
  company: string | null;
  job_ended: boolean;
  status: ApplicationStatus;
  applied_at: string | null;
  changed_at: string;
  next_reminder: string | null;
}

export interface Application extends ApplicationRow {
  notes: string;
  done_steps: string[];
  history: {
    old_status: ApplicationStatus | null;
    new_status: ApplicationStatus;
    changed_at: string;
  }[];
  reminders: Reminder[];
}

export interface ApplyStep {
  id: string;
  title: string;
  points: string[];
  warnings: string[];
  /** The advert's own words. */
  quotes: string[];
  links: { label: string; url: string }[];
}

export interface JobApplication {
  application: Application | null;
  steps: ApplyStep[];
}

export type QuestionKind = "experience" | "technical" | "behavioural" | "company" | "practical";
export interface InterviewQuestion {
  question: string;
  kind: QuestionKind;
  tip: string;
}

export interface InterviewPrep {
  questions: (InterviewQuestion & {
    why: string;
    advert_quote: string | null;
    profile_quote: string | null;
  })[];
  /** Each part of the story is a question to the user. */
  stories: {
    theme: string;
    profile_quote: string;
    situation: string;
    task: string;
    action: string;
    result: string;
  }[];
  review: string[];
  to_ask: string[];
  removed: number;
}

export interface InterviewFeedback {
  summary: string;
  priorities: string[];
  answers: {
    number: number;
    question: string;
    /** As it was sent. */
    answer: string;
    not_in_profile: string[];
    rating: "strong" | "good_start" | "needs_work";
    good: string[];
    improve: string[];
    missing: string[];
    quote: string | null;
    follow_up: string;
  }[];
  removed: number;
}

export interface InterviewDate {
  id: number;
  job_id: number;
  job_title: string;
  company: string | null;
  scheduled_at: string;
  notes: string;
}

export interface MockInterview {
  id: number;
  created_at: string;
  items: (InterviewQuestion & { answer: string })[];
  feedback: InterviewFeedback | null;
  feedback_at: string | null;
}

export interface JobInterview {
  enabled: boolean;
  interviews: InterviewDate[];
  prep: Report<InterviewPrep>;
  /** General questions, which need no Codex. */
  basic: InterviewQuestion[];
  /** Newest first. Only the newest can be answered. */
  mocks: MockInterview[];
  feedback_task: Task | null;
}

export interface InterviewOverview {
  upcoming: InterviewDate[];
  jobs: {
    job_id: number;
    job_title: string;
    company: string | null;
    prepared: boolean;
    mocks: number;
  }[];
}

export interface Backup {
  name: string;
  /** "update" and "restore" were made by CareerPilot before it did that. */
  reason: "manual" | "update" | "restore" | "damaged" | "other";
  created_at: string;
  size: number;
}

export interface Backups {
  folder: string;
  /** It takes place at the next start. */
  restore_pending: boolean;
  /** Newest first. */
  backups: Backup[];
}

export interface AiStatus {
  enabled: boolean;
  ready: boolean;
  version: string | null;
  problem: string | null;
  used_today: number;
  daily_limit: number;
  last_test: Task | null;
}

/** Problems by field, for example `experience.0.title`. */
export type FieldErrors = Record<string, string>;

/** An error whose message is safe and useful to show to the user. */
export class ApiError extends Error {
  readonly fields: FieldErrors;

  constructor(message: string, fields: FieldErrors = {}) {
    super(message);
    this.fields = fields;
  }
}

function fieldErrors(details: unknown): FieldErrors {
  if (!Array.isArray(details)) return {};
  return Object.fromEntries(
    (details as { field: (string | number)[]; problem: string }[]).map((detail) => [
      detail.field.slice(1).join("."), // Without the leading "body".
      detail.problem,
    ]),
  );
}

const NO_ADDRESS = "There is nothing at this address.";

async function request<T>(path: string, init: RequestInit = {}, accept: number[] = []): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`/api/v1${path}`, init);
  } catch (error) {
    if (init.signal?.aborted) throw error;
    throw new ApiError("CareerPilot is not responding. Start it again, then retry.");
  }
  if (response.status === 204) return undefined as T; // Deleted.
  let body: unknown;
  try {
    body = await response.json();
  } catch {
    throw new ApiError("CareerPilot sent a reply that could not be read.");
  }
  if (!response.ok && !accept.includes(response.status)) {
    if (response.status === 404 && (body as { message?: unknown })?.message === NO_ADDRESS) {
      // This page asks for something the running program does not know yet.
      throw new ApiError(
        "CareerPilot was updated while it was running. Close its window, then start it again.",
      );
    }
    const { message, details } = (body ?? {}) as { message?: unknown; details?: unknown };
    throw new ApiError(
      typeof message === "string" ? message : "Something went wrong.",
      fieldErrors(details),
    );
  }
  return body as T;
}

/** A degraded app answers 503 with a normal health body. */
export const getHealth = (signal: AbortSignal) => request<Health>("/health", { signal }, [503]);
export const getDashboard = (signal: AbortSignal) => request<Dashboard>("/dashboard", { signal });
export const getSettings = (signal: AbortSignal) => request<Settings>("/settings", { signal });
export const getProfile = (signal: AbortSignal) => request<SavedProfile>("/profile", { signal });
export const getPreferences = (signal: AbortSignal) =>
  request<Preferences>("/preferences", { signal });

export const getJobs = (query: URLSearchParams, signal: AbortSignal) =>
  request<JobPage>(`/jobs?${query}`, { signal });
export const getJob = (id: string, signal: AbortSignal) =>
  request<JobDetail>(`/jobs/${encodeURIComponent(id)}`, { signal });
export const getSources = (signal?: AbortSignal) => request<JobSource[]>("/sources", { signal });

const send = <T>(method: "PUT" | "POST" | "PATCH", path: string, body: unknown) =>
  request<T>(path, {
    method,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });

export const saveSettings = (settings: Settings) => send<Settings>("PUT", "/settings", settings);
export const saveProfile = (version: number, profile: Profile) =>
  send<SavedProfile>("PUT", "/profile", { version, profile });
export const savePreferences = (preferences: Preferences) =>
  send<Preferences>("PUT", "/preferences", preferences);

export const getAiStatus = (signal: AbortSignal) => request<AiStatus>("/ai/status", { signal });
export const testAi = () => send<Task>("POST", "/ai/test", {});
export const getReports = (jobId: number, signal: AbortSignal) =>
  request<Reports>(`/jobs/${jobId}/analyses`, { signal });
export const makeReport = (jobId: number, kind: "job" | "company", fresh: boolean) =>
  send<Task>("POST", `/jobs/${jobId}/analyses`, { kind, fresh });
export const getDocuments = (signal: AbortSignal) =>
  request<DocumentRow[]>("/documents", { signal });
export const getJobDocuments = (jobId: number, signal: AbortSignal) =>
  request<JobDocuments>(`/jobs/${jobId}/documents`, { signal });
export const startDocument = (jobId: number, kind: DocumentKind) =>
  send<CareerDocument>("POST", `/jobs/${jobId}/documents`, { kind });
export const draftDocument = (jobId: number, kind: DocumentKind) =>
  send<Task>("POST", `/jobs/${jobId}/documents/draft`, { kind });
export const getDocument = (id: string, signal: AbortSignal) =>
  request<CareerDocument>(`/documents/${encodeURIComponent(id)}`, { signal });
/** Saves as the newest version. */
export const saveDocument = (id: number, content: Profile | Letter) =>
  send<CareerDocument>("PATCH", `/documents/${id}`, { content });
/** One version, or all of them. */
export const removeDocument = (id: number, all: boolean) =>
  request<void>(`/documents/${id}?all_versions=${all}`, { method: "DELETE" });
export const getPreview = (id: number, signal: AbortSignal) =>
  request<{ total: number; pages: string[]; room: number; extracted?: string }>(`/documents/${id}/preview`, { signal });
export const downloadAddress = (id: number, format: "pdf" | "docx") =>
  `/api/v1/documents/${id}/download?format=${format}`;

export const getJobApplication = (jobId: number, signal: AbortSignal) =>
  request<JobApplication>(`/jobs/${jobId}/application`, { signal });
export const getApplications = (signal: AbortSignal) =>
  request<ApplicationRow[]>("/applications", { signal });
export const startApplication = (job_id: number, status: ApplicationStatus) =>
  send<Application>("POST", "/applications", { job_id, status });
export const editApplication = (
  id: number,
  changes: Partial<Pick<Application, "status" | "applied_at" | "notes" | "done_steps">>,
) => send<Application>("PATCH", `/applications/${id}`, changes);
export const removeApplication = (id: number) =>
  request<void>(`/applications/${id}`, { method: "DELETE" });
export const getReminders = (signal: AbortSignal) => request<Reminder[]>("/reminders", { signal });
export const addReminder = (application_id: number, due_at: string, note: string) =>
  send<Reminder>("POST", "/reminders", { application_id, due_at, note });
export const completeReminder = (id: number, completed: boolean) =>
  send<Reminder>("PATCH", `/reminders/${id}`, { completed });
export const removeReminder = (id: number) =>
  request<void>(`/reminders/${id}`, { method: "DELETE" });

export const getJobInterview = (jobId: number, signal: AbortSignal) =>
  request<JobInterview>(`/jobs/${jobId}/interview`, { signal });
export const getInterviews = (signal: AbortSignal) =>
  request<InterviewOverview>("/interviews", { signal });
export const addInterview = (jobId: number, scheduled_at: string, notes: string) =>
  send<InterviewDate>("POST", `/jobs/${jobId}/interviews`, { scheduled_at, notes });
export const removeInterview = (id: number) =>
  request<void>(`/interviews/${id}`, { method: "DELETE" });
export const prepareInterview = (jobId: number, fresh: boolean) =>
  send<Task>("POST", `/jobs/${jobId}/interview-prep`, { fresh });
export const startMock = (jobId: number) =>
  send<MockInterview>("POST", `/jobs/${jobId}/mock-interviews`, {});
export const saveAnswers = (id: number, answers: string[]) =>
  send<MockInterview>("PATCH", `/mock-interviews/${id}`, { answers });
export const askFeedback = (id: number) =>
  send<Task>("POST", `/mock-interviews/${id}/feedback`, {});
export const removeMock = (id: number) =>
  request<void>(`/mock-interviews/${id}`, { method: "DELETE" });

export const getBackups = (signal: AbortSignal) => request<Backups>("/backups", { signal });
export const createBackup = () => send<Backups>("POST", "/backups", {});
export const removeBackup = (name: string) =>
  request<Backups>(`/backups/${encodeURIComponent(name)}`, { method: "DELETE" });
export const restoreBackup = (name: string) =>
  send<Backups>("POST", `/backups/${encodeURIComponent(name)}/restore`, {});
export const cancelRestore = () => request<Backups>("/restore", { method: "DELETE" });

export const getTask = (id: number, signal: AbortSignal) =>
  request<Task>(`/tasks/${id}`, { signal });
export const cancelTask = (id: number) => send<Task>("POST", `/tasks/${id}/cancel`, {});

export const addJob = (job: NewJob) =>
  send<{ id: number; created: boolean }>("POST", "/jobs/import", job);
export const setSourceEnabled = (id: number, enabled: boolean) =>
  send<JobSource>("PATCH", `/sources/${id}`, { enabled });
export const checkSources = () =>
  send<{ started: number[]; recent: number[] }>("POST", "/discovery/runs", {});

/** Reads a CV on this PC and proposes details. Nothing is saved. */
export function importCv(file: File) {
  const body = new FormData();
  body.append("file", file);
  return request<CvDraft>("/profile/import", { method: "POST", body });
}

export const PHOTO_ADDRESS = "/api/v1/profile/photo";
export function savePhoto(file: Blob) {
  const body = new FormData();
  body.append("file", file, "photo");
  return request<SavedProfile>("/profile/photo", { method: "PUT", body });
}
export const removePhoto = () => request<SavedProfile>("/profile/photo", { method: "DELETE" });
