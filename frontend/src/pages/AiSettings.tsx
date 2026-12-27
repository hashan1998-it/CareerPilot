import { useId } from "react";
import { toast } from "sonner";
import {
  type AiStatus,
  ApiError,
  getAiStatus,
  saveSettings,
  type Settings,
  testAi,
} from "../api";
import { Choice } from "../components/form";
import { Loaded, Section } from "../components/page";
import { isActive, TaskStatus, useTask } from "../components/TaskStatus";
import { Button } from "../components/ui/button";
import { Checkbox } from "../components/ui/checkbox";
import { Label } from "../components/ui/label";
import { useLoad } from "../useLoad";

const LIMITS = { "5": "5 requests", "10": "10 requests", "20": "20 requests", "50": "50 requests" };
const message = (error: unknown) =>
  error instanceof ApiError ? error.message : "Something went wrong.";

export function AiSettings({
  settings,
  onChange,
}: {
  settings: Settings;
  onChange: (settings: Settings) => void;
}) {
  const id = useId();
  const [status, reload] = useLoad(getAiStatus);
  const limit = String(settings.ai_daily_limit);

  async function change(values: Partial<Settings>, done: string) {
    try {
      onChange(await saveSettings({ ...settings, ...values }));
      toast(done);
      reload();
    } catch (error) {
      toast(`Not saved. ${message(error)}`);
    }
  }

  return (
    <Section title="Codex connection">
      <div className="flex items-start gap-3">
        <Checkbox
          id={id}
          className="mt-0.5"
          checked={settings.ai_enabled}
          aria-describedby={`${id}-about`}
          onCheckedChange={(on) =>
            void change(
              { ai_enabled: on === true },
              on === true ? "Codex is on." : "Codex is off. Any running request was stopped.",
            )
          }
        />
        <div className="max-w-prose">
          <Label htmlFor={id}>Use Codex to analyse jobs</Label>
          <div id={`${id}-about`} className="mt-1 space-y-2 text-sm text-muted-foreground">
            <p>
              When you ask for an analysis, CareerPilot sends the advert and the parts of your
              profile it needs to OpenAI, through the Codex program and your own ChatGPT account.
              It sends nothing by itself.
            </p>
            <p>
              Each request uses your plan&rsquo;s Codex allowance. If your account has extra
              credits, OpenAI may use them after the allowance runs out.
            </p>
          </div>
        </div>
      </div>
      <div className="mt-6">
        <Loaded state={status} retry={reload}>
          {(data) => (
            <div className="space-y-6">
              <dl className="grid grid-cols-[auto_1fr] gap-x-6 gap-y-2 text-sm">
                <dt className="text-muted-foreground">Codex program</dt>
                <dd>
                  {data.version && `Version ${data.version}. `}
                  {data.ready ? "Signed in with ChatGPT." : data.problem}
                </dd>
                <dt className="text-muted-foreground">Used in 24 hours</dt>
                <dd>
                  {data.used_today} of {data.daily_limit}
                </dd>
              </dl>
              {settings.ai_enabled && (
                <>
                  <div className="w-56">
                    <Choice
                      label="Limit in 24 hours"
                      value={limit}
                      options={limit in LIMITS ? LIMITS : { ...LIMITS, [limit]: `${limit} requests` }}
                      onChange={(value) =>
                        void change({ ai_daily_limit: Number(value) }, "Limit saved.")
                      }
                    />
                  </div>
                  <ConnectionTest status={data} onEnded={reload} />
                </>
              )}
            </div>
          )}
        </Loaded>
      </div>
    </Section>
  );
}

function ConnectionTest({ status, onEnded }: { status: AiStatus; onEnded: () => void }) {
  const [task, setTask] = useTask(status.last_test, (ended) => {
    toast(ended.status === "completed" ? "Codex answered. The connection works." : "Test ended.");
    onEnded();
  });
  const busy = !!task && isActive(task);

  async function start() {
    try {
      setTask(await testAi());
    } catch (error) {
      toast(message(error));
    }
  }

  return (
    <div className="space-y-3">
      <Button
        variant="outline"
        aria-busy={busy}
        disabled={!status.ready}
        onClick={() => !busy && void start()}
      >
        {busy ? "Testing…" : "Test the connection"}
      </Button>
      <p className="text-sm text-muted-foreground">
        Sends one short invented text. It counts as one request.
      </p>
      {task && <TaskStatus task={task} />}
    </div>
  );
}
