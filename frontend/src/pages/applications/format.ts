import type { ApplicationStatus } from "../../api";

export const STATUSES: Record<ApplicationStatus, string> = {
  saved: "Saved",
  preparing: "Preparing",
  applied: "Applied",
  screening: "Screening",
  assessment: "Assessment",
  interview: "Interview",
  offer: "Offer",
  accepted: "Accepted",
  rejected: "Rejected",
  withdrawn: "Withdrawn",
  expired: "Expired",
  no_response: "No response",
};

/** The columns of the board. Saved jobs have their own page. */
export const COLUMNS: { title: string; statuses: ApplicationStatus[] }[] = [
  { title: "Preparing", statuses: ["preparing"] },
  { title: "Applied", statuses: ["applied", "no_response"] },
  { title: "In progress", statuses: ["screening", "assessment", "interview"] },
  { title: "Offer", statuses: ["offer", "accepted"] },
  { title: "Closed", statuses: ["rejected", "withdrawn", "expired"] },
];

/** A day as a date field holds it, in the user's own time zone. */
export function toDay(value: Date) {
  const two = (part: number) => String(part).padStart(2, "0");
  return `${value.getFullYear()}-${two(value.getMonth() + 1)}-${two(value.getDate())}`;
}
/** Nine in the morning of that day. */
export const fromDay = (day: string) => new Date(`${day}T09:00:00`).toISOString();

export function dueText(due_at: string, now = new Date()) {
  const due = toDay(new Date(due_at));
  const today = toDay(now);
  if (due < today) return "Overdue";
  return due === today ? "Today" : null;
}
