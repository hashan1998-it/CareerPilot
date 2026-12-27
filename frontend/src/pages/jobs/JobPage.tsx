import { ArrowLeft, ExternalLink } from "lucide-react";
import { type ReactNode, useCallback } from "react";
import { useNavigate, useLocation, useParams, useSearchParams } from "react-router";
import { getJob, type JobDetail } from "../../api";
import { Loaded, PageHeader, Section } from "../../components/page";
import { Alert, AlertDescription } from "../../components/ui/alert";
import { Button } from "../../components/ui/button";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "../../components/ui/tabs";
import { useLoad } from "../../useLoad";
import { DocumentsTab } from "./DocumentsTab";
import { MatchSection } from "./MatchSection";
import { CompanyReportTab, JobReportTab } from "./Reports";
import { date, isOld, MODES, place, salary } from "./format";

const isScoring = (job: JobDetail) => job.scoring;

export function JobPage() {
  const { id = "" } = useParams();
  const load = useCallback((signal: AbortSignal) => getJob(id, signal), [id]);
  const [state, retry] = useLoad(load, isScoring);
  const navigate = useNavigate();
  const [params, setParams] = useSearchParams();
  const wanted = params.get("tab") ?? "";
  const tab = ["report", "company", "documents"].includes(wanted) ? wanted : "overview";
  const { key } = useLocation();
  const job = state.status === "ready" ? state.data : null;
  return (
    <>
      <Button
        variant="ghost"
        className="mb-3 -ml-2.5"
        // Back keeps the list's filters. Opened directly, there is nothing to go back to.
        onClick={() => void (key === "default" ? navigate("/jobs") : navigate(-1))}
      >
        <ArrowLeft aria-hidden />
        Back to jobs
      </Button>
      <PageHeader
        title={job?.title ?? "Job"}
        description={job ? (job.company ?? "Company not stated") : undefined}
      />
      <Loaded state={state} retry={retry}>
        {(data) => (
          <Tabs
            value={tab}
            // Replacing the address keeps "Back to jobs" one step away.
            onValueChange={(next) =>
              setParams(next === "overview" ? {} : { tab: next }, { replace: true })
            }
          >
            {/* Four names do not fit beside each other on a small phone. */}
            <TabsList className="h-auto! max-w-full flex-wrap">
              <TabsTrigger value="overview">Overview</TabsTrigger>
              <TabsTrigger value="report">Job report</TabsTrigger>
              <TabsTrigger value="company">Company</TabsTrigger>
              <TabsTrigger value="documents">Documents</TabsTrigger>
            </TabsList>
            <TabsContent value="overview" className="mt-4">
              <Details job={data} />
            </TabsContent>
            <TabsContent value="report" className="mt-4">
              <JobReportTab jobId={data.id} />
            </TabsContent>
            <TabsContent value="company" className="mt-4">
              <CompanyReportTab jobId={data.id} />
            </TabsContent>
            <TabsContent value="documents" className="mt-4">
              <DocumentsTab jobId={data.id} />
            </TabsContent>
          </Tabs>
        )}
      </Loaded>
    </>
  );
}

function Details({ job }: { job: JobDetail }) {
  const links = job.listings.filter((listing) => listing.url);
  const ended = job.state !== "active" || (job.expires_at && new Date(job.expires_at) < new Date());
  return (
    <div className="space-y-6">
      {ended ? (
        <Notice>This vacancy has closed or is no longer listed by its source.</Notice>
      ) : (
        isOld(job) && (
          <Notice>This was posted long ago and may be closed. Check the original listing.</Notice>
        )
      )}
      {job.country !== "Sri Lanka" && (
        <Notice>
          This job is not stated to be in Sri Lanka. Check whether the employer accepts applicants
          from your country.
        </Notice>
      )}
      <Section title="Overview">
        <dl className="grid gap-x-6 gap-y-3 text-sm sm:grid-cols-2">
          <Fact label="Location">{place(job)}</Fact>
          <Fact label="Way of working">{MODES[job.work_mode]}</Fact>
          <Fact label="Employment type">{job.employment_type}</Fact>
          <Fact label="Salary">{salary(job)}</Fact>
          <Fact label="Posted">{job.published_at && date(job.published_at)}</Fact>
          <Fact label="Closing date">{job.expires_at && date(job.expires_at)}</Fact>
          <Fact label="First found">{date(job.first_seen)}</Fact>
          <Fact label="Found on">{job.listings.map((listing) => listing.name).join(", ")}</Fact>
        </dl>
        {links.length > 0 && (
          <div className="mt-5 flex flex-wrap gap-3">
            {links.map((listing, index) => (
              <Button key={listing.source + index} asChild variant={index ? "outline" : "default"}>
                <a href={listing.url!} target="_blank" rel="noopener">
                  <ExternalLink aria-hidden />
                  {listing.source === "manual"
                    ? "Open original listing"
                    : `Open on ${listing.name}`}
                  <span className="sr-only">(opens in a new tab)</span>
                </a>
              </Button>
            ))}
          </div>
        )}
      </Section>
      <MatchSection job={job} />
      <Section title="Description">
        <p className="max-w-prose text-sm leading-relaxed wrap-anywhere whitespace-pre-line">
          {job.description ?? "The source gave no description. Open the original listing instead."}
        </p>
      </Section>
    </div>
  );
}

function Fact({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div>
      <dt className="text-muted-foreground">{label}</dt>
      <dd>{children || "Not stated"}</dd>
    </div>
  );
}

function Notice({ children }: { children: ReactNode }) {
  return (
    <Alert role="note">
      <AlertDescription>{children}</AlertDescription>
    </Alert>
  );
}
