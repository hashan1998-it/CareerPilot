import { useState } from "react";
import { ApiError, getHealth, getSettings, saveSettings, type Settings, type Theme } from "../api";
import { applyTheme } from "../theme";
import { Card, Loaded, PageHeader, useToast } from "../ui";
import { useLoad } from "../useLoad";

export function SettingsPage() {
  const [settings, retrySettings] = useLoad(getSettings);
  const [health, retryHealth] = useLoad(getHealth);
  return (
    <>
      <PageHeader title="Settings" />
      <div className="space-y-6">
        <Card title="Appearance">
          <Loaded state={settings} retry={retrySettings}>
            {(data) => <ThemeSetting initial={data} />}
          </Loaded>
        </Card>
        <Card title="App status">
          <Loaded state={health} retry={retryHealth}>
            {(data) => (
              <dl className="grid grid-cols-[auto_1fr] gap-x-6 gap-y-2 text-sm">
                <dt className="text-muted">Version</dt>
                <dd>{data.version}</dd>
                <dt className="text-muted">Local database</dt>
                <dd className={data.database === "ok" ? "text-good" : "text-bad"}>
                  {data.database === "ok" ? "Ready" : "Cannot be read. Restart CareerPilot."}
                </dd>
              </dl>
            )}
          </Loaded>
        </Card>
      </div>
    </>
  );
}

function ThemeSetting({ initial }: { initial: Settings }) {
  const [settings, setSettings] = useState(initial);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const toast = useToast();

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
      <label htmlFor="theme" className="block text-sm font-medium">
        Theme
      </label>
      <select
        id="theme"
        value={settings.theme}
        aria-busy={saving}
        aria-describedby={error ? "theme-error" : undefined}
        onChange={(event) => {
          if (!saving) void change(event.target.value as Theme);
        }}
        className="mt-1 w-full max-w-xs rounded-lg border border-control bg-surface px-3 py-2 text-sm"
      >
        <option value="system">Match Windows</option>
        <option value="light">Light</option>
        <option value="dark">Dark</option>
      </select>
      {error && (
        <p id="theme-error" role="alert" className="mt-2 text-sm text-bad">
          {error}
        </p>
      )}
    </>
  );
}
