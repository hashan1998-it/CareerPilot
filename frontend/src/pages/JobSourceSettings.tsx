import { useId, useState } from "react";
import { toast } from "sonner";
import { ApiError, type JobSource, saveSettings, setSourceEnabled, type Settings } from "../api";
import { Choice } from "../components/form";
import { Loaded, Section } from "../components/page";
import { Badge } from "../components/ui/badge";
import { Button } from "../components/ui/button";
import { Checkbox } from "../components/ui/checkbox";
import { Label } from "../components/ui/label";
import { useSources } from "../useSources";
import { describe } from "./DashboardPage";

const INTERVALS = {
  "2": "Every 2 hours",
  "4": "Every 4 hours",
  "8": "Every 8 hours",
  "12": "Every 12 hours",
  "24": "Once a day",
};

const failure = (error: unknown) =>
  toast(`Not saved. ${error instanceof ApiError ? error.message : "Something went wrong."}`);

export function JobSourceSettings({
  settings,
  onChange,
}: {
  settings: Settings;
  onChange: (settings: Settings) => void;
}) {
  const { state, busy, reload, check } = useSources();
  const hours = String(settings.discovery_interval_hours);

  async function changeInterval(value: string) {
    try {
      onChange(await saveSettings({ ...settings, discovery_interval_hours: Number(value) }));
      toast("Schedule saved.");
      reload();
    } catch (error) {
      failure(error);
    }
  }

  return (
    <Section title="Job sources">
      <p className="mb-4 text-sm text-muted-foreground">
        CareerPilot checks these public job feeds while it is running, and catches up after it was
        closed. It sends them no information about you.
      </p>
      <div className="flex flex-wrap items-end gap-4">
        <div className="w-56">
          <Choice
            label="Check for new jobs"
            value={hours}
            options={hours in INTERVALS ? INTERVALS : { ...INTERVALS, [hours]: `Every ${hours} hours` }}
            onChange={(value) => void changeInterval(value)}
          />
        </div>
        <Button variant="outline" aria-busy={busy} onClick={() => !busy && void check()}>
          {busy ? "Checking…" : "Check now"}
        </Button>
      </div>
      <div className="mt-6">
        <Loaded state={state} retry={reload}>
          {(sources) => (
            <ul className="divide-y divide-border">
              {sources.map((source) => (
                <SourceRow key={source.id} source={source} onChange={reload} />
              ))}
            </ul>
          )}
        </Loaded>
      </div>
    </Section>
  );
}

function SourceRow({ source, onChange }: { source: JobSource; onChange: () => void }) {
  const id = useId();
  const [enabled, setEnabled] = useState(source.enabled);
  const [text, variant] =
    source.activity === "running"
      ? (["Checking", "secondary"] as const)
      : source.activity === "waiting"
        ? (["Waiting", "secondary"] as const)
        : describe({ ...source, enabled });

  async function toggle(next: boolean) {
    setEnabled(next);
    try {
      await setSourceEnabled(source.id, next);
      onChange();
    } catch (error) {
      setEnabled(!next);
      failure(error);
    }
  }

  return (
    <li className="flex items-start gap-3 py-3 first:pt-0 last:pb-0">
      <Checkbox
        id={id}
        className="mt-0.5"
        checked={enabled}
        aria-describedby={`${id}-about`}
        onCheckedChange={(checked) => void toggle(checked === true)}
      />
      <div className="min-w-0 flex-1">
        <Label htmlFor={id}>{source.name}</Label>
        <p id={`${id}-about`} className="mt-1 text-sm text-muted-foreground">
          {source.kind === "employer" ? "Employer's own vacancies in Sri Lanka. " : ""}
          {source.last_run_at
            ? `Checked ${new Date(source.last_run_at).toLocaleString()}: ${source.found ?? 0} found, ${source.added ?? 0} new.`
            : "Not checked yet."}
          {source.last_error && ` ${source.last_error}`}
        </p>
      </div>
      <Badge variant={variant}>{text}</Badge>
    </li>
  );
}
