import { Link } from "react-router";
import { getDashboard, type SourceHealth } from "../api";
import { EmptyState, Loaded, PageHeader, Section } from "../components/page";
import { Badge } from "../components/ui/badge";
import { useLoad } from "../useLoad";
import { STRONG_SCORE } from "./jobs/format";

export function DashboardPage() {
  const [state, retry] = useLoad(getDashboard);
  return (
    <>
      <PageHeader title="Dashboard" />
      <Loaded state={state} retry={retry}>
        {(data) => (
          <div className="space-y-6">
            <ul className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
              <Stat to="/jobs" label="New jobs" note="In Sri Lanka, last 7 days" value={data.new_jobs} />
              <Stat
                to={`/jobs?min_score=${STRONG_SCORE}&hide_ineligible=true`}
                label="Strong matches"
                note={`In Sri Lanka, score of ${STRONG_SCORE} or more`}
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
            <Section title="Job sources">
              {data.sources.length === 0 ? (
                <EmptyState title="No job sources yet">
                  CareerPilot has no job sources to check.
                </EmptyState>
              ) : (
                <ul className="divide-y divide-border">
                  {data.sources.map((source) => (
                    <SourceRow key={source.key} source={source} />
                  ))}
                </ul>
              )}
            </Section>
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
        className="block h-full rounded-xl border bg-card p-5 hover:border-input"
      >
        <span className="block text-sm font-medium">{props.label}</span>
        <span className="mt-1 block text-3xl font-semibold">{props.value.toLocaleString()}</span>
        <span className="mt-1 block text-sm text-muted-foreground">{props.note}</span>
      </Link>
    </li>
  );
}

function SourceRow({ source }: { source: SourceHealth }) {
  const [text, variant] = describe(source);
  return (
    <li className="flex flex-wrap justify-between gap-2 py-3 first:pt-0 last:pb-0">
      <span className="font-medium">{source.name}</span>
      <span className="flex items-center gap-3 text-muted-foreground">
        {source.last_run_at && new Date(source.last_run_at).toLocaleString()}
        <Badge variant={variant}>{text}</Badge>
      </span>
    </li>
  );
}

export function describe({
  enabled,
  last_status,
}: Pick<SourceHealth, "enabled" | "last_status">): [string, "secondary" | "outline" | "destructive"] {
  if (!enabled) return ["Turned off", "outline"];
  switch (last_status) {
    case null:
      return ["Not run yet", "outline"];
    case "running":
      return ["Running", "secondary"];
    case "succeeded":
      return ["Working", "secondary"];
    case "failed":
      return ["Last run failed", "destructive"];
    case "interrupted":
      return ["Last run was interrupted", "destructive"];
  }
}
