export interface Health {
  app: "careerpilot";
  version: string;
  status: "ok" | "degraded";
  database: "ok" | "unavailable";
  schema_revision: string | null;
}

/** Resolves for a degraded app too; rejects only when the app cannot be reached. */
export async function getHealth(signal?: AbortSignal): Promise<Health> {
  const response = await fetch("/api/v1/health", { signal: signal ?? null });
  if (!response.ok && response.status !== 503) {
    throw new Error(`Health check failed with status ${response.status}`);
  }
  const body = (await response.json()) as Partial<Health>;
  if (body.app !== "careerpilot") throw new Error("Unexpected health response");
  return body as Health;
}
