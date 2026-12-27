import { Plus, RefreshCw, Search } from "lucide-react";
import { useCallback, useEffect, useId, useState } from "react";
import { Link, useSearchParams } from "react-router";
import { getJobs, type Job } from "../../api";
import { Choice } from "../../components/form";
import { EmptyState, Loaded, PageHeader } from "../../components/page";
import { Badge } from "../../components/ui/badge";
import { Button } from "../../components/ui/button";
import { Input } from "../../components/ui/input";
import { Label } from "../../components/ui/label";
import { useLoad } from "../../useLoad";
import { useSources } from "../../useSources";
import { date, isOld, MODES, place } from "./format";

const PAGE_SIZE = 25;
const FILTERS = ["search", "source", "work_mode", "sort"];

/** The address holds the filters, so going back from a job returns to the same list. */
export function JobsPage() {
  const [params, setParams] = useSearchParams();
  const country = params.get("country") === "other" ? "other" : "sri_lanka";
  const page = Math.max(1, Number.parseInt(params.get("page") ?? "1", 10) || 1);

  const query = new URLSearchParams({
    country,
    limit: String(PAGE_SIZE),
    offset: String((page - 1) * PAGE_SIZE),
  });
  for (const name of FILTERS) {
    const value = params.get(name);
    if (value) query.set(name, value);
  }
  const key = query.toString();
  const load = useCallback((signal: AbortSignal) => getJobs(new URLSearchParams(key), signal), [key]);
  const [jobs, reloadJobs] = useLoad(load);
  const { state: sources, busy, check } = useSources(reloadJobs);
  const filtered = FILTERS.some((name) => name !== "sort" && params.has(name));

  function change(values: Record<string, string>) {
    const next = new URLSearchParams(params);
    next.delete("page");
    for (const [name, value] of Object.entries(values)) {
      if (value) next.set(name, value);
      else next.delete(name);
    }
    setParams(next);
  }

  return (
    <>
      <PageHeader
        title="Discover Jobs"
        description="Open vacancies from your job sources and those you added."
      />
      <div className="mb-6 flex flex-wrap items-center gap-3">
        <Button aria-busy={busy} onClick={() => !busy && void check()}>
          <RefreshCw aria-hidden className={busy ? "motion-safe:animate-spin" : ""} />
          {busy ? "Checking sources…" : "Check for new jobs"}
        </Button>
        <Button variant="outline" asChild>
          <Link to="/jobs/new">
            <Plus aria-hidden />
            Add a job
          </Link>
        </Button>
      </div>

      <nav aria-label="Job location" className="mb-4 flex gap-1 border-b">
        {(
          [
            ["sri_lanka", "Sri Lanka"],
            ["other", "International"],
          ] as const
        ).map(([value, label]) => (
          <Link
            key={value}
            to={value === "other" ? "/jobs?country=other" : "/jobs"}
            aria-current={country === value ? "true" : undefined}
            className={`-mb-px border-b-2 px-4 py-2 text-sm font-medium ${
              country === value
                ? "border-primary text-primary"
                : "border-transparent text-muted-foreground hover:text-foreground"
            }`}
          >
            {label}
          </Link>
        ))}
      </nav>
      {country === "other" && (
        <p className="mb-4 text-sm text-muted-foreground">
          These jobs are not stated to be in Sri Lanka. Many remote roles accept applicants from
          certain countries only, so check before you apply.
        </p>
      )}

      <div className="mb-6 grid items-end gap-4 sm:grid-cols-2 lg:grid-cols-[2fr_1fr_1fr_1fr]">
        <SearchBox value={params.get("search") ?? ""} onSearch={(search) => change({ search })} />
        <Choice
          label="Source"
          value={params.get("source") ?? "any"}
          options={{
            any: "All sources",
            ...(sources.status === "ready" &&
              Object.fromEntries(sources.data.map((source) => [source.key, source.name]))),
            manual: "Added by you",
          }}
          onChange={(value) => change({ source: value === "any" ? "" : value })}
        />
        <Choice
          label="Way of working"
          value={params.get("work_mode") ?? "any"}
          options={{ any: "Any", ...MODES }}
          onChange={(value) => change({ work_mode: value === "any" ? "" : value })}
        />
        <Choice
          label="Sort by"
          value={params.get("sort") === "found" ? "found" : "posted"}
          options={{ posted: "Newest posted", found: "Newest found" }}
          onChange={(value) => change({ sort: value === "found" ? value : "" })}
        />
      </div>

      <Loaded state={jobs} retry={reloadJobs}>
        {({ total, items }) =>
          total === 0 ? (
            filtered ? (
              <EmptyState title="No jobs match">
                Try fewer words, or{" "}
                <Link to={country === "other" ? "/jobs?country=other" : "/jobs"}>
                  clear the filters
                </Link>
                .
              </EmptyState>
            ) : (
              <EmptyState title={busy ? "Looking for jobs" : "No jobs yet"}>
                {busy
                  ? "The first check can take a few minutes. Jobs appear here when it ends."
                  : "Check for new jobs, or add one you found yourself."}
              </EmptyState>
            )
          ) : (
            <>
              <p role="status" className="mb-3 text-sm text-muted-foreground">
                {total.toLocaleString()} {total === 1 ? "job" : "jobs"}
              </p>
              <ul className="space-y-3">
                {items.map((job) => (
                  <JobCard key={job.id} job={job} />
                ))}
              </ul>
              <Pages
                page={page}
                last={Math.ceil(total / PAGE_SIZE)}
                go={(to) => {
                  const next = new URLSearchParams(params);
                  next.set("page", String(to));
                  setParams(next);
                  window.scrollTo(0, 0);
                  document.getElementById("page-title")?.focus();
                }}
              />
            </>
          )
        }
      </Loaded>
    </>
  );
}

function SearchBox({ value, onSearch }: { value: string; onSearch: (value: string) => void }) {
  const id = useId();
  const [text, setText] = useState(value);
  useEffect(() => setText(value), [value]);
  return (
    <form
      role="search"
      onSubmit={(event) => {
        event.preventDefault();
        onSearch(text.trim());
      }}
    >
      <Label htmlFor={id}>Search</Label>
      <div className="mt-2 flex gap-2">
        <Input
          id={id}
          type="search"
          maxLength={200}
          placeholder="Title, company or skill"
          value={text}
          onChange={(event) => setText(event.target.value)}
        />
        <Button type="submit" variant="outline" size="icon" aria-label="Search">
          <Search aria-hidden />
        </Button>
      </div>
    </form>
  );
}

function JobCard({ job }: { job: Job }) {
  return (
    <li className="relative rounded-xl border bg-card p-4 focus-within:border-input hover:border-input">
      <h2 className="font-medium">
        {/* The whole card can be clicked, but only the title is announced as the link. */}
        <Link to={`/jobs/${job.id}`} className="after:absolute after:inset-0 hover:underline">
          {job.title}
        </Link>
      </h2>
      <p className="mt-1 text-sm">{job.company ?? "Company not stated"}</p>
      <p className="mt-1 text-sm text-muted-foreground">
        {place(job)}
        {" · "}
        {job.published_at ? `Posted ${date(job.published_at)}` : `Found ${date(job.first_seen)}`}
        {" · "}
        {job.listings.map((listing) => listing.name).join(", ")}
      </p>
      <div className="mt-2 flex flex-wrap gap-2">
        {job.work_mode !== "unknown" && <Badge variant="secondary">{MODES[job.work_mode]}</Badge>}
        {job.employment_type && <Badge variant="secondary">{job.employment_type}</Badge>}
        {isOld(job) && <Badge variant="outline">Posted long ago, may be closed</Badge>}
      </div>
    </li>
  );
}

function Pages({ page, last, go }: { page: number; last: number; go: (page: number) => void }) {
  if (last <= 1) return null;
  return (
    <nav aria-label="Pages" className="mt-6 flex items-center justify-center gap-4 text-sm">
      <Button variant="outline" disabled={page <= 1} onClick={() => go(page - 1)}>
        Previous
      </Button>
      Page {page} of {last}
      <Button variant="outline" disabled={page >= last} onClick={() => go(page + 1)}>
        Next
      </Button>
    </nav>
  );
}
