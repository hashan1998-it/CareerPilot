import { useState } from "react";
import { toast } from "sonner";
import { ApiError, getHealth, getSettings, saveSettings, type Settings, type Theme } from "../api";
import { applyTheme } from "../theme";
import { Loaded, PageHeader, Section } from "../components/page";
import { Label } from "../components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "../components/ui/select";
import { useLoad } from "../useLoad";
import { AiSettings } from "./AiSettings";
import { BackupSettings } from "./BackupSettings";
import { JobSourceSettings } from "./JobSourceSettings";

export function SettingsPage() {
  const [settings, retrySettings] = useLoad(getSettings);
  const [health, retryHealth] = useLoad(getHealth);
  return (
    <>
      <PageHeader title="Settings" />
      <div className="space-y-6">
        <Loaded state={settings} retry={retrySettings}>
          {(data) => <SavedSettings initial={data} />}
        </Loaded>
        <BackupSettings />
        <Section title="App status">
          <Loaded state={health} retry={retryHealth}>
            {(data) => (
              <dl className="grid grid-cols-[auto_1fr] gap-x-6 gap-y-2 text-sm">
                <dt className="text-muted-foreground">Version</dt>
                <dd>{data.version}</dd>
                <dt className="text-muted-foreground">Local database</dt>
                <dd className={data.database === "ok" ? "text-success" : "text-destructive"}>
                  {data.database === "ok" ? "Ready" : "Cannot be read. Restart CareerPilot."}
                </dd>
              </dl>
            )}
          </Loaded>
        </Section>
      </div>
    </>
  );
}

/** Settings are saved together, so the sections share one copy. */
function SavedSettings({ initial }: { initial: Settings }) {
  const [settings, setSettings] = useState(initial);
  return (
    <>
      <Section title="Appearance">
        <ThemeSetting settings={settings} setSettings={setSettings} />
      </Section>
      <JobSourceSettings settings={settings} onChange={setSettings} />
      <AiSettings settings={settings} onChange={setSettings} />
    </>
  );
}

function ThemeSetting({
  settings,
  setSettings,
}: {
  settings: Settings;
  setSettings: (settings: Settings) => void;
}) {
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function change(theme: Theme) {
    const previous = settings;
    setError(null);
    setSaving(true);
    setSettings({ ...previous, theme });
    applyTheme(theme);
    try {
      setSettings(await saveSettings({ ...previous, theme }));
      toast("Theme saved.");
    } catch (reason) {
      setSettings(previous);
      applyTheme(previous.theme);
      const detail = reason instanceof ApiError ? reason.message : "Something went wrong.";
      setError(`The theme was not saved. ${detail}`);
    } finally {
      setSaving(false);
    }
  }

  return (
    <>
      <Label htmlFor="theme">Theme</Label>
      <Select
        value={settings.theme}
        onValueChange={(theme) => {
          if (!saving) void change(theme as Theme);
        }}
      >
        <SelectTrigger
          id="theme"
          aria-busy={saving}
          aria-describedby={error ? "theme-error" : undefined}
          className="mt-2 w-full max-w-xs"
        >
          <SelectValue />
        </SelectTrigger>
        <SelectContent position="popper">
          <SelectItem value="system">Match Windows</SelectItem>
          <SelectItem value="light">Light</SelectItem>
          <SelectItem value="dark">Dark</SelectItem>
        </SelectContent>
      </Select>
      {error && (
        <p id="theme-error" role="alert" className="mt-2 text-sm text-destructive">
          {error}
        </p>
      )}
    </>
  );
}
