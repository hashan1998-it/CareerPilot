import { Check, Trash2 } from "lucide-react";
import { Link } from "react-router";
import { completeReminder, type Reminder, removeReminder } from "../../api";
import { Badge } from "../../components/ui/badge";
import { Button } from "../../components/ui/button";
import { date } from "../jobs/format";
import { dueText } from "./format";
import type { ApplicationChange } from "./useApplication";

export function Reminders({
  reminders,
  change,
  showJob = false,
}: {
  reminders: Reminder[];
  change: ApplicationChange;
  showJob?: boolean;
}) {
  return (
    <ul className="divide-y divide-border">
      {reminders.map((reminder) => {
        const text = reminder.note || "Reminder";
        const urgent = reminder.completed_at ? null : dueText(reminder.due_at);
        const about = `${text}, ${reminder.job_title}`;
        return (
          <li
            key={reminder.id}
            className="flex flex-wrap items-center gap-x-4 gap-y-2 py-3 text-sm first:pt-0"
          >
            <div className="min-w-0 flex-1 basis-48">
              <p className={`wrap-anywhere ${reminder.completed_at ? "line-through" : "font-medium"}`}>
                {text}
              </p>
              {showJob && (
                <p className="wrap-anywhere">
                  <Link
                    to={`/jobs/${reminder.job_id}?tab=tracking`}
                    className="text-primary underline underline-offset-4"
                  >
                    {reminder.job_title}
                  </Link>
                  {reminder.company && `, ${reminder.company}`}
                </p>
              )}
              <p className="mt-1 flex flex-wrap items-center gap-2 text-muted-foreground">
                {date(reminder.due_at)}
                {reminder.completed_at && " · Done"}
                {urgent && (
                  <Badge variant={urgent === "Overdue" ? "destructive" : "secondary"}>{urgent}</Badge>
                )}
              </p>
            </div>
            <div className="flex gap-2">
              <Button
                type="button"
                variant="outline"
                aria-busy={change.busy}
                aria-label={`${reminder.completed_at ? "Not done" : "Done"}: ${about}`}
                onClick={() =>
                  void change.run(() => completeReminder(reminder.id, !reminder.completed_at))
                }
              >
                <Check aria-hidden />
                {reminder.completed_at ? "Not done" : "Done"}
              </Button>
              <Button
                type="button"
                variant="ghost"
                size="icon"
                aria-busy={change.busy}
                aria-label={`Delete: ${about}`}
                onClick={() =>
                  void change.run(() => removeReminder(reminder.id), "Reminder deleted.")
                }
              >
                <Trash2 aria-hidden />
              </Button>
            </div>
          </li>
        );
      })}
    </ul>
  );
}
