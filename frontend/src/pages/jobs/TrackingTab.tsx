import { useState } from "react";
import { addReminder, type Application, editApplication } from "../../api";
import { Choice, Confirm, type Question, TextField, UnsavedGuard } from "../../components/form";
import { EmptyState, Section } from "../../components/page";
import { Button } from "../../components/ui/button";
import { fromDay, STATUSES, toDay } from "../applications/format";
import { Reminders } from "../applications/Reminders";
import type { ApplicationChange } from "../applications/useApplication";

export function TrackingTab({
  jobId,
  application,
  change,
}: {
  jobId: number;
  application: Application | null;
  change: ApplicationChange;
}) {
  if (application) return <Tracking key={application.id} data={application} change={change} />;
  return (
    <div className="space-y-4">
      <EmptyState title="Not tracked yet">
        Save this job to keep its status, notes and reminders here.
      </EmptyState>
      <div className="flex flex-wrap gap-3">
        <Button aria-busy={change.busy} onClick={() => void change.start(jobId, "preparing")}>
          Start preparing
        </Button>
        <Button
          variant="outline"
          aria-busy={change.busy}
          onClick={() => void change.start(jobId, "applied")}
        >
          I have already applied
        </Button>
      </div>
    </div>
  );
}

function Tracking({ data, change }: { data: Application; change: ApplicationChange }) {
  const [notes, setNotes] = useState(data.notes);
  const [question, setQuestion] = useState<Question | null>(null);
  const dirty = notes !== data.notes;

  return (
    <div className="space-y-6">
      <Section title="Status">
        <div className="grid gap-4 sm:grid-cols-2">
          <Choice
            label="Status"
            value={data.status}
            options={STATUSES}
            onChange={(status) => void change.setStatus(data.id, status)}
          />
          {data.applied_at && (
            <AppliedOn key={data.applied_at} data={data} value={data.applied_at} change={change} />
          )}
        </div>
      </Section>

      <Section title="Reminders">
        {data.reminders.length > 0 && <Reminders reminders={data.reminders} change={change} />}
        <NewReminder applicationId={data.id} change={change} />
      </Section>

      <Section title="Notes">
        <form
          onSubmit={(event) => {
            event.preventDefault();
            void change.run(() => editApplication(data.id, { notes }), "Notes saved.");
          }}
        >
          <TextField
            label="Your notes"
            hint="Such as who you spoke to and what was agreed. They stay on this PC."
            multiline
            value={notes}
            onChange={setNotes}
          />
          <div className="mt-3 flex flex-wrap items-center gap-3">
            <Button type="submit" variant="outline" aria-busy={change.busy}>
              Save notes
            </Button>
            {dirty && <p className="text-sm text-muted-foreground">You have unsaved changes.</p>}
          </div>
        </form>
      </Section>

      <Section title="History">
        <ol className="space-y-2 text-sm">
          {data.history.map((entry, index) => (
            <li key={data.history.length - index} className="flex flex-wrap gap-x-4">
              <span className="font-medium">{STATUSES[entry.new_status]}</span>
              <time dateTime={entry.changed_at} className="text-muted-foreground">
                {new Date(entry.changed_at).toLocaleString()}
              </time>
            </li>
          ))}
        </ol>
      </Section>

      <Button
        variant="ghost"
        className="text-destructive"
        onClick={() =>
          setQuestion({
            title: "Stop tracking this job?",
            text: "Its status history, notes, reminders and interview dates will be deleted. The job, its documents and your mock interviews stay.",
            confirm: "Delete",
            cancel: "Keep it",
            onConfirm: () => void change.remove(data.id),
          })
        }
      >
        Stop tracking
      </Button>
      <Confirm question={question} close={() => setQuestion(null)} />
      <UnsavedGuard dirty={dirty} />
    </div>
  );
}

function AppliedOn({
  data,
  value,
  change,
}: {
  data: Application;
  value: string;
  change: ApplicationChange;
}) {
  const saved = toDay(new Date(value));
  const [day, setDay] = useState(saved);
  return (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        if (!day) return;
        void change.run(
          () => editApplication(data.id, { applied_at: fromDay(day) }),
          "Date saved.",
        );
      }}
    >
      <TextField
        label="Applied on"
        type="date"
        max={toDay(new Date())}
        value={day}
        onChange={setDay}
      />
      {day && day !== saved && (
        <Button type="submit" variant="outline" className="mt-3" aria-busy={change.busy}>
          Save date
        </Button>
      )}
    </form>
  );
}

const WEEK = 7 * 86_400_000;

function NewReminder({
  applicationId,
  change,
}: {
  applicationId: number;
  change: ApplicationChange;
}) {
  const [day, setDay] = useState(() => toDay(new Date(Date.now() + WEEK)));
  const [note, setNote] = useState("Follow up");
  return (
    <form
      className="mt-4 grid items-end gap-4 sm:grid-cols-[1fr_12rem_auto]"
      onSubmit={(event) => {
        event.preventDefault();
        if (!day) return;
        void change.run(
          () => addReminder(applicationId, fromDay(day), note),
          "Reminder added.",
        );
      }}
    >
      <TextField label="Remind me to" value={note} onChange={setNote} />
      <TextField label="On" type="date" required value={day} onChange={setDay} />
      <Button type="submit" variant="outline" aria-busy={change.busy}>
        Add reminder
      </Button>
      <p className="text-sm text-muted-foreground sm:col-span-3">
        Reminders appear in CareerPilot while it is open. It does not send emails or messages.
      </p>
    </form>
  );
}
