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
}

export interface SourceHealth {
  key: string;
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
  start: string | null;
  end: string | null;
  details: string;
}

export interface Profile {
  full_name: string;
  email: string | null;
  phone: string;
  location: string;
  links: string[];
  summary: string;
  skills: string[];
  experience: Experience[];
  education: Education[];
  certifications: string[];
  languages: string[];
}

/** Version 0 without a profile means that nothing has been confirmed yet. */
export interface SavedProfile {
  version: number;
  updated_at: string | null;
  profile: Profile | null;
}

export interface CvDraft {
  profile: Profile;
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

async function request<T>(path: string, init: RequestInit = {}, accept: number[] = []): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`/api/v1${path}`, init);
  } catch (error) {
    if (init.signal?.aborted) throw error;
    throw new ApiError("CareerPilot is not responding. Start it again, then retry.");
  }
  let body: unknown;
  try {
    body = await response.json();
  } catch {
    throw new ApiError("CareerPilot sent a reply that could not be read.");
  }
  if (!response.ok && !accept.includes(response.status)) {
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

const put = <T>(path: string, body: unknown) =>
  request<T>(path, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });

export const saveSettings = (settings: Settings) => put<Settings>("/settings", settings);
export const saveProfile = (version: number, profile: Profile) =>
  put<SavedProfile>("/profile", { version, profile });
export const savePreferences = (preferences: Preferences) =>
  put<Preferences>("/preferences", preferences);

/** Reads a CV on this PC and proposes details. Nothing is saved. */
export function importCv(file: File) {
  const body = new FormData();
  body.append("file", file);
  return request<CvDraft>("/profile/import", { method: "POST", body });
}
