import { type ReactNode, useCallback, useState } from "react";
import { Link } from "react-router";
import { toast } from "sonner";
import {
  ApiError,
  type CompanyReport,
  getReports,
  type JobReport,
  makeReport,
  type Report,
  type RequirementStatus,
  type Task,
} from "../../api";
import { Loaded, Section } from "../../components/page";
import { isActive, TaskStatus, useTask } from "../../components/TaskStatus";
import { Alert, AlertDescription } from "../../components/ui/alert";
import { Badge } from "../../components/ui/badge";
import { Button } from "../../components/ui/button";
import { useLoad } from "../../useLoad";
import { date } from "./format";

type BadgeVariant = "default" | "secondary" | "outline" | "destructive";
const STATUS: Record<RequirementStatus, [string, BadgeVariant]> = {
  met: ["Met", "default"],
  partly: ["Partly met", "secondary"],
  not_shown: ["Not in profile", "outline"],
  unclear: ["Unclear", "outline"],
};
const ADVICE: Record<JobReport["recommendation"], [string, BadgeVariant]> = {
  apply: ["Worth applying", "default"],
  consider: ["Consider it", "secondary"],
  skip: ["Probably not a fit", "outline"],
  unclear: ["Cannot tell", "outline"],
};
const TOPICS: Record<string, string> = {
  business: "Business",
  size: "Size",
  locations: "Locations",
  customers: "Customers",
  technology: "Technology",
  culture: "Culture",
  benefits: "Benefits",
  hiring: "Hiring",
};
const LINK = "font-medium text-primary underline underline-offset-4";

export function JobReportTab({ jobId }: { jobId: number }) {
  return (
    <ReportTab
      jobId={jobId}
      kind="job"
      title="Job report"
      about="Compares the advert with your profile. Sends both to Codex, without your name, contact details, address and links."
    >
      {(report) => <JobReportView report={report as JobReport} />}
    </ReportTab>
  );
}

export function CompanyReportTab({ jobId }: { jobId: number }) {
  return (
    <ReportTab
      jobId={jobId}
      kind="company"
      title="Company report"
      about="Sums up what this employer says about itself in its own adverts. Sends up to five of them to Codex, and nothing about you."
    >
      {(report) => <CompanyReportView report={report as CompanyReport} />}
    </ReportTab>
  );
}

interface TabProps {
  jobId: number;
  kind: "job" | "company";
  title: string;
  about: string;
  children: (report: JobReport | CompanyReport) => ReactNode;
}

function ReportTab({ jobId, kind, title, about, children }: TabProps) {
  const load = useCallback((signal: AbortSignal) => getReports(jobId, signal), [jobId]);
  const [state, reload] = useLoad(load);
  return (
    <Section title={title}>
      <Loaded state={state} retry={reload}>
        {(data) => (
          <ReportBody<JobReport | CompanyReport>
            title={title}
            about={about}
            report={data[kind]}
            enabled={data.enabled}
            reload={reload}
            ask={(fresh) => makeReport(jobId, kind, fresh)}
            actions={["Make the report", "Make a new report"]}
            changed={
              kind === "job"
                ? "The advert, your profile or your preferences have changed since this report."
                : "This employer's adverts have changed since this report."
            }
          >
            {children}
          </ReportBody>
        )}
      </Loaded>
    </Section>
  );
}

/** Why Codex cannot be asked now, or null. */
export function cannotAsk(unavailable: string | null, enabled: boolean) {
  if (unavailable) {
    return (
      <p>
        {unavailable}{" "}
        {unavailable.includes("profile") && (
          <Link to="/profile" className={LINK}>
            Open your profile
          </Link>
        )}
      </p>
    );
  }
  if (enabled) return null;
  return (
    <p>
      Codex is turned off.{" "}
      <Link to="/settings" className={LINK}>
        Turn it on in Settings
      </Link>{" "}
      to use this.
    </p>
  );
}

/** Asks for something that Codex writes, and shows the newest answer. */
export function ReportBody<T extends { removed: number }>({
  title,
  about,
  report,
  enabled,
  reload,
  ask,
  actions,
  changed,
  children,
}: {
  title: string;
  about: string;
  report: Report<T>;
  enabled: boolean;
  reload: () => void;
  ask: (fresh: boolean) => Promise<Task>;
  /** The words on the button for the first time, and for later. */
  actions: [string, string];
  /** Says what makes the answer outdated. */
  changed: string;
  children: (report: T) => ReactNode;
}) {
  const [task, setTask] = useTask(report.task, (ended) => {
    toast(ended.status === "completed" ? `${title} is ready.` : `${title} was not made.`);
    reload();
  });
  const [asking, setAsking] = useState(false);
  const busy = asking || (!!task && isActive(task));

  async function start() {
    setAsking(true);
    try {
      // Without a change, the stored report would only come back again.
      const next = await ask(!!report.result && !report.outdated);
      setTask(next);
      if (!isActive(next)) reload();
    } catch (error) {
      toast(error instanceof ApiError ? error.message : "Something went wrong.");
    } finally {
      setAsking(false);
    }
  }

  return (
    <div className="space-y-6 text-sm">
      <div className="space-y-3">
        <p className="max-w-prose text-muted-foreground">{about}</p>
        {cannotAsk(report.unavailable, enabled) ?? (
          <Button
            variant={report.result ? "outline" : "default"}
            aria-busy={busy}
            onClick={() => !busy && void start()}
          >
            {busy ? "Working…" : actions[report.result ? 1 : 0]}
          </Button>
        )}
        {task && task.status !== "completed" && <TaskStatus task={task} />}
      </div>
      {report.result && (
        <div className="space-y-6 border-t pt-6">
          {report.outdated && (
            <Alert role="note">
              <AlertDescription>{changed}</AlertDescription>
            </Alert>
          )}
          <p className="max-w-prose text-muted-foreground">
            Written by Codex
            {report.created_at && ` on ${new Date(report.created_at).toLocaleString()}`}. It can be
            wrong. CareerPilot checked that the quotes are real, not that the conclusions are right.
            {report.result.removed > 0 &&
              ` Left out or changed because a quote was not found: ${report.result.removed}.`}
          </p>
          {children(report.result)}
        </div>
      )}
    </div>
  );
}

function JobReportView({ report }: { report: JobReport }) {
  const [advice, variant] = ADVICE[report.recommendation];
  return (
    <>
      <Block title="Advice">
        <Badge variant={variant}>{advice}</Badge>
        <p className="mt-3 max-w-prose wrap-anywhere">{report.summary}</p>
        <Bullets items={report.reasons} />
      </Block>
      {report.requirements.length > 0 && (
        <Block title="Requirements">
          <ul className="divide-y divide-border">
            {report.requirements.map((item, index) => {
              const [label, badge] = STATUS[item.status];
              return (
                <li key={index} className="space-y-2 py-4 first:pt-0 last:pb-0">
                  <p className="flex flex-wrap items-center gap-2">
                    <Badge variant={badge}>{label}</Badge>
                    <span className="min-w-0 font-medium wrap-anywhere">{item.requirement}</span>
                    {item.importance === "advantage" && (
                      <span className="text-muted-foreground">(an advantage)</span>
                    )}
                  </p>
                  <p className="max-w-prose wrap-anywhere">{item.explanation}</p>
                  <Quote source="Advert">{item.advert_quote}</Quote>
                  {item.profile_quote && <Quote source="Your profile">{item.profile_quote}</Quote>}
                </li>
              );
            })}
          </ul>
        </Block>
      )}
      {report.conditions.length > 0 && (
        <Block title="Conditions to check">
          <ul className="space-y-4">
            {report.conditions.map((item, index) => (
              <li key={index} className="space-y-2">
                <p className="max-w-prose wrap-anywhere">{item.condition}</p>
                <Quote source="Advert">{item.advert_quote}</Quote>
              </li>
            ))}
          </ul>
        </Block>
      )}
      {report.unknowns.length > 0 && (
        <Block title="What the advert does not say">
          <Bullets items={report.unknowns} />
        </Block>
      )}
      {report.keywords.length > 0 && (
        <Block title="Words to consider for your CV">
          <ul className="flex flex-wrap gap-2">
            {report.keywords.map(({ term, in_profile }) => (
              <li key={term} className="max-w-full">
                <Badge
                  variant={in_profile ? "secondary" : "outline"}
                  className="h-auto max-w-full whitespace-normal"
                >
                  {term} {in_profile ? "(in your profile)" : "(not worded this way)"}
                </Badge>
              </li>
            ))}
          </ul>
          <p className="mt-2 max-w-prose text-muted-foreground">
            Compared word for word, so your profile may say the same in other words. Use only the
            ones that are true for you.
          </p>
        </Block>
      )}
    </>
  );
}

function CompanyReportView({ report }: { report: CompanyReport }) {
  const source = (number: number) => {
    const found = report.sources.find((item) => item.number === number);
    if (!found) return "Advert";
    return (
      <>
        <Link to={`/jobs/${found.job_id}`}>{found.title}</Link>
        {found.posted && `, posted ${date(found.posted)}`}
      </>
    );
  };
  return (
    <>
      <Block title="Summary">
        <p className="max-w-prose wrap-anywhere">{report.summary}</p>
        <p className="mt-2 max-w-prose text-muted-foreground">
          All of this is the employer&rsquo;s own description. Nothing was checked with other sources.
        </p>
      </Block>
      {report.facts.length > 0 && (
        <Block title="What the adverts say">
          <ul className="space-y-4">
            {report.facts.map((fact, index) => (
              <li key={index} className="space-y-2">
                <p className="max-w-prose wrap-anywhere">
                  <span className="font-medium">{TOPICS[fact.topic] ?? fact.topic}: </span>
                  {fact.statement}
                </p>
                <Quote source={source(fact.advert_number)}>{fact.quote}</Quote>
              </li>
            ))}
          </ul>
        </Block>
      )}
      {report.concerns.length > 0 && (
        <Block title="Worth a closer look">
          <ul className="space-y-4">
            {report.concerns.map((item, index) => (
              <li key={index} className="space-y-2">
                <p className="max-w-prose wrap-anywhere">{item.concern}</p>
                <Quote source={source(item.advert_number)}>{item.quote}</Quote>
              </li>
            ))}
          </ul>
        </Block>
      )}
      {report.not_found.length > 0 && (
        <Block title="Not found in the adverts">
          <Bullets items={report.not_found} />
        </Block>
      )}
      {report.questions.length > 0 && (
        <Block title="Questions you could ask">
          <Bullets items={report.questions} />
        </Block>
      )}
    </>
  );
}

export function Block({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div>
      <h3 className="mb-3 font-medium">{title}</h3>
      {children}
    </div>
  );
}

export function Bullets({ items }: { items: string[] }) {
  if (items.length === 0) return null;
  return (
    <ul className="mt-2 max-w-prose list-disc space-y-1 pl-5 wrap-anywhere">
      {items.map((item, index) => (
        <li key={index}>{item}</li>
      ))}
    </ul>
  );
}

export function Quote({ source, children }: { source: ReactNode; children: string }) {
  return (
    <figure className="max-w-prose border-l-2 pl-3 text-muted-foreground">
      <figcaption className="text-xs font-medium [&_a]:underline [&_a]:underline-offset-4">
        {source}
      </figcaption>
      <blockquote className="wrap-anywhere">{children}</blockquote>
    </figure>
  );
}
