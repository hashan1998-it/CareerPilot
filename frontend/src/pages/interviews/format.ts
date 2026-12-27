import type { InterviewFeedback, QuestionKind } from "../../api";

export const KINDS: Record<QuestionKind, string> = {
  experience: "Experience",
  technical: "Technical",
  behavioural: "Behaviour",
  company: "Company",
  practical: "Practical",
};

type Rating = InterviewFeedback["answers"][number]["rating"];
export const RATINGS: Record<Rating, [string, "default" | "secondary" | "outline"]> = {
  strong: ["Strong", "default"],
  good_start: ["Good start", "secondary"],
  needs_work: ["Needs work", "outline"],
};

export const dateTime = (value: string) =>
  new Date(value).toLocaleString([], { dateStyle: "full", timeStyle: "short" });
