import { Link } from "react-router";
import { getDashboard, type SourceHealth } from "../api";
import { Card, EmptyState, Loaded, PageHeader } from "../ui";
import { useLoad } from "../useLoad";

export function DashboardPage() {
  const [state, retry] = useLoad(getDashboard);
  return (
    <>
      <PageHeader title="Dashboard" />
      <Loaded state={state} retry={retry}>
        {(data) => (
          <div className="space-y-6">
            <ul className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
              <Stat to="/jobs" label="New jobs" note="Last 7 days" value={data.new_jobs} />
              <Stat
                to="/jobs"
                label="Strong matches"
                note="Score of 75 or more"
                value={data.strong_matches}
              />
              <Stat
                to="/applications"
                label="Active applications"
                note="In progress"
                value={data.active_applications}
              />
              <Stat
                to="/applications"
                label="Reminders"
                note="Overdue or due in 7 days"
                value={data.reminders_due}
              />
            </ul>
            <Card title="Job sources">
              {data.sources.length === 0 ? (
                <EmptyState title="No job sources yet">
                  Sources will appear here once job discovery is added.
                </EmptyState>
              ) : (
                <ul className="divide-y divide-line">
                  {data.sources.map((source) => (
                    <SourceRow key={source.key} source={source} />
                  ))}
                </ul>
              )}
            </Card>
          </div>
        )}
      </Loaded>
    </>
  );
}

function Stat(props: { to: string; label: string; note: string; value: number }) {
  return (
    <li>
      <Link
        to={props.to}
        className="block h-full rounded-lg border border-line bg-surface p-5 hover:border-control"
      >
        <span className="block text-sm font-medium">{props.label}</span>
        <span className="mt-1 block text-3xl font-semibold">{props.value.toLocaleString()}</span>
        <span className="mt-1 block text-sm text-muted">{props.note}</span>
      </Link>
    </li>
  );
}

function SourceRow({ source }: { source: SourceHealth }) {
  const [text, colour] = describe(source);
  return (
    <li className="flex flex-wrap justify-between gap-2 py-3 first:pt-0 last:pb-0">
      <span className="font-medium">{source.key}</span>
      <span className="text-sm text-muted">
        <span className={colour}>{text}</span>
        {source.last_run_at && `, ${new Date(source.last_run_at).toLocaleString()}`}
      </span>
    </li>
  );
}

function describe({ enabled, last_status }: SourceHealth): [string, string] {
  if (!enabled) return ["Turned off", "text-muted"];
  switch (last_status) {
    case null:
      return ["Not run yet", "text-muted"];
    case "running":
      return ["Running", "text-muted"];
    case "succeeded":
      return ["Working", "text-good"];
    case "failed":
      return ["Last run failed", "text-bad"];
    case "interrupted":
      return ["Last run was interrupted", "text-bad"];
  }
}
