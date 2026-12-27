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

/** An error whose message is safe and useful to show to the user. */
export class ApiError extends Error {}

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
    const message = (body as { message?: unknown } | null)?.message;
    throw new ApiError(typeof message === "string" ? message : "Something went wrong.");
  }
  return body as T;
}

/** A degraded app answers 503 with a normal health body. */
export const getHealth = (signal: AbortSignal) => request<Health>("/health", { signal }, [503]);
export const getDashboard = (signal: AbortSignal) => request<Dashboard>("/dashboard", { signal });
export const getSettings = (signal: AbortSignal) => request<Settings>("/settings", { signal });
export const saveSettings = (settings: Settings) =>
  request<Settings>("/settings", {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(settings),
  });
