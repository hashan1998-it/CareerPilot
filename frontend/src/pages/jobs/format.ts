import type { Job, JobMode } from "../../api";

export const STRONG_SCORE = 75;
export const POSSIBLE_SCORE = 50;

export const matchLabel = (score: number) =>
  score >= STRONG_SCORE
    ? "Strong match"
    : score >= POSSIBLE_SCORE
      ? "Possible match"
      : "Weak match";

export const MODES: Record<JobMode, string> = {
  onsite: "On site",
  hybrid: "Hybrid",
  remote: "Remote",
  unknown: "Not stated",
};

export const date = (value: string) =>
  new Date(value).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" });

export function place(job: Job) {
  const known = [job.city, job.country].filter(Boolean).join(", ");
  return known || job.location_text || "Location not stated";
}

const OLD_DAYS = 45;
/** Many sources never say when a vacancy closes, so point out the ones posted long ago. */
export const isOld = (job: Job) =>
  !job.expires_at &&
  Date.now() - new Date(job.published_at ?? job.first_seen).getTime() > OLD_DAYS * 86_400_000;

export function salary({ salary }: Job) {
  if (!salary || (salary.min === null && salary.max === null)) return null;
  const amount = [salary.min, salary.max]
    .filter((value) => value !== null)
    .map((value) => value.toLocaleString())
    .join(" to ");
  const currency = salary.currency ?? "(currency not stated)";
  return `${amount} ${currency}${salary.period ? ` per ${salary.period}` : ""}`;
}
