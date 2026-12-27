import { Link } from "react-router";
import { getInterviews } from "../api";
import { EmptyState, Loaded, PageHeader, Section } from "../components/page";
import { useLoad } from "../useLoad";
import { dateTime } from "./interviews/format";

const LINK = "font-medium text-primary underline underline-offset-4 wrap-anywhere";

export function InterviewsPage() {
  const [state, reload] = useLoad(getInterviews);
  return (
    <>
      <PageHeader
        title="Interview Prep"
        description="Your interview dates, and the jobs you have practised for."
      />
      <Loaded state={state} retry={reload}>
        {({ upcoming, jobs }) =>
          upcoming.length + jobs.length === 0 ? (
            <EmptyState title="Nothing prepared yet">
              Open a <Link to="/jobs">job</Link> and choose its Interview tab.
            </EmptyState>
          ) : (
            <div className="space-y-6 text-sm">
              {upcoming.length > 0 && (
                <Section title="Coming up">
                  <ul className="divide-y divide-border">
                    {upcoming.map((item) => (
                      <li key={item.id} className="space-y-1 py-3 first:pt-0 last:pb-0">
                        <p className="font-medium">{dateTime(item.scheduled_at)}</p>
                        <JobLink {...item} />
                        {item.notes && <p className="wrap-anywhere">{item.notes}</p>}
                      </li>
                    ))}
                  </ul>
                </Section>
              )}
              {jobs.length > 0 && (
                <Section title="Practised jobs">
                  <ul className="divide-y divide-border">
                    {jobs.map((job) => (
                      <li key={job.job_id} className="space-y-1 py-3 first:pt-0 last:pb-0">
                        <JobLink {...job} />
                        <p className="text-muted-foreground">
                          {job.prepared ? "Questions prepared" : "General questions"},{" "}
                          {job.mocks === 1 ? "1 mock interview" : `${job.mocks} mock interviews`}
                        </p>
                      </li>
                    ))}
                  </ul>
                </Section>
              )}
            </div>
          )
        }
      </Loaded>
    </>
  );
}

function JobLink(job: { job_id: number; job_title: string; company: string | null }) {
  return (
    <p className="wrap-anywhere">
      <Link to={`/jobs/${job.job_id}?tab=interview`} className={LINK}>
        {job.job_title}
      </Link>
      {job.company && `, ${job.company}`}
    </p>
  );
}
