import { useEffect, useRef } from "react";
import { Link, useSearchParams } from "react-router";
import {
  type ApplicationRow,
  type ApplicationStatus,
  getApplications,
  getReminders,
} from "../../api";
import { Choice } from "../../components/form";
import { EmptyState, Loaded, PageHeader, Section } from "../../components/page";
import { Badge } from "../../components/ui/badge";
import { Button } from "../../components/ui/button";
import { useLoad } from "../../useLoad";
import { date } from "../jobs/format";
import { COLUMNS, STATUSES } from "./format";
import { Reminders } from "./Reminders";
import { useApplication } from "./useApplication";

const load = async (signal: AbortSignal) => {
  const [rows, reminders] = await Promise.all([getApplications(signal), getReminders(signal)]);
  return { rows: rows.filter((row) => row.status !== "saved"), reminders };
};
const statusId = (id: number) => `application-${id}-status`;

export function ApplicationsPage() {
  const [state, reload] = useLoad(load);
  const change = useApplication(reload);
  const [params, setParams] = useSearchParams();
  const view = params.get("view") === "list" ? "list" : "board";

  // A card that moves to another column is a new element, so the focus has to follow it.
  const moved = useRef<number | null>(null);
  useEffect(() => {
    if (moved.current === null || state.status !== "ready") return;
    const target =
      document.getElementById(statusId(moved.current)) ?? document.getElementById("page-title");
    moved.current = null;
    target?.focus();
  }, [state]);
  const setStatus = async (id: number, status: ApplicationStatus) => {
    if (await change.setStatus(id, status)) moved.current = id;
  };

  return (
    <>
      <PageHeader
        title="Applications"
        description="CareerPilot keeps track. You send each application yourself."
      />
      <Loaded state={state} retry={reload}>
        {({ rows, reminders }) => (
          <div className="space-y-6">
            {reminders.length > 0 && (
              <Section title="Reminders">
                <Reminders reminders={reminders} change={change} showJob />
              </Section>
            )}
            {rows.length === 0 ? (
              <EmptyState title="No applications yet">
                Open a <Link to="/jobs">job</Link> and choose its Apply tab to start one.
              </EmptyState>
            ) : (
              <>
                <div role="group" aria-label="View" className="flex gap-2">
                  {(["board", "list"] as const).map((name) => (
                    <Button
                      key={name}
                      variant={view === name ? "default" : "outline"}
                      aria-pressed={view === name}
                      onClick={() =>
                        setParams(name === "board" ? {} : { view: name }, { replace: true })
                      }
                    >
                      {name === "board" ? "Board" : "List"}
                    </Button>
                  ))}
                </div>
                {view === "board" ? (
                  <div className="grid items-start gap-4 md:grid-cols-2 xl:grid-cols-5">
                    {COLUMNS.map(({ title, statuses }) => {
                      const cards = rows.filter((row) => statuses.includes(row.status));
                      return (
                        <section
                          key={title}
                          aria-label={title}
                          className="min-w-0 rounded-xl border bg-muted/40 p-3"
                        >
                          <h2 className="mb-3 text-sm font-semibold">
                            {title} ({cards.length})
                          </h2>
                          {cards.length === 0 ? (
                            <p className="text-sm text-muted-foreground">None</p>
                          ) : (
                            <Cards rows={cards} setStatus={setStatus} />
                          )}
                        </section>
                      );
                    })}
                  </div>
                ) : (
                  <Cards rows={rows} setStatus={setStatus} wide />
                )}
              </>
            )}
          </div>
        )}
      </Loaded>
    </>
  );
}

function Cards({
  rows,
  setStatus,
  wide = false,
}: {
  rows: ApplicationRow[];
  setStatus: (id: number, status: ApplicationStatus) => Promise<void>;
  wide?: boolean;
}) {
  return (
    <ul className="space-y-3">
      {rows.map((row) => (
        <li
          key={row.id}
          className={`rounded-lg border bg-card p-3 text-sm ${
            wide ? "grid items-center gap-3 sm:grid-cols-[1fr_12rem]" : "space-y-3"
          }`}
        >
          <div className="min-w-0 space-y-1">
            <Link
              to={`/jobs/${row.job_id}?tab=tracking`}
              className="font-medium wrap-anywhere underline-offset-4 hover:underline"
            >
              {row.job_title}
            </Link>
            <p className="wrap-anywhere">{row.company ?? "Company not stated"}</p>
            <p className="text-muted-foreground">
              {row.applied_at ? `Applied ${date(row.applied_at)}` : "Not applied yet"}
            </p>
            {row.next_reminder && (
              <p className="text-muted-foreground">Reminder {date(row.next_reminder)}</p>
            )}
            {row.job_ended && <Badge variant="outline">Vacancy closed</Badge>}
          </div>
          <Choice
            id={statusId(row.id)}
            label={
              <span>
                Status<span className="sr-only"> of {row.job_title}</span>
              </span>
            }
            value={row.status}
            options={STATUSES}
            onChange={(status) => void setStatus(row.id, status)}
          />
        </li>
      ))}
    </ul>
  );
}
