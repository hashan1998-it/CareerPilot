import { Link } from "react-router";
import { getApplications } from "../../api";
import { EmptyState, Loaded, PageHeader } from "../../components/page";
import { Badge } from "../../components/ui/badge";
import { Button } from "../../components/ui/button";
import { useLoad } from "../../useLoad";
import { date } from "../jobs/format";
import { useApplication } from "./useApplication";

export function SavedPage() {
  const [state, reload] = useLoad(getApplications);
  const change = useApplication(reload);
  return (
    <>
      <PageHeader title="Saved Jobs" description="Jobs you kept for later and have not started on." />
      <Loaded state={state} retry={reload}>
        {(all) => {
          const saved = all.filter((row) => row.status === "saved");
          return saved.length === 0 ? (
            <EmptyState title="No saved jobs">
              Open a <Link to="/jobs">job</Link> and choose “Save this job”.
            </EmptyState>
          ) : (
            <ul className="divide-y divide-border rounded-xl border bg-card">
              {saved.map((row) => (
                <li key={row.id} className="flex flex-wrap items-center gap-3 p-4 text-sm">
                  <div className="min-w-0 flex-1 basis-56 space-y-1">
                    <Link
                      to={`/jobs/${row.job_id}`}
                      className="font-medium wrap-anywhere underline-offset-4 hover:underline"
                    >
                      {row.job_title}
                    </Link>
                    <p className="wrap-anywhere">{row.company ?? "Company not stated"}</p>
                    <p className="flex flex-wrap items-center gap-2 text-muted-foreground">
                      Saved {date(row.changed_at)}
                      {row.job_ended && <Badge variant="destructive">Vacancy closed</Badge>}
                    </p>
                  </div>
                  <Button
                    variant="outline"
                    aria-busy={change.busy}
                    aria-label={`Start preparing: ${row.job_title}`}
                    onClick={() => void change.setStatus(row.id, "preparing")}
                  >
                    Start preparing
                  </Button>
                </li>
              ))}
            </ul>
          );
        }}
      </Loaded>
    </>
  );
}
