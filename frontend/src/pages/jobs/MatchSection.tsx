import type { ReactNode } from "react";
import { Link } from "react-router";
import type { Eligibility, JobDetail, Match, MatchPart, MatchSummary } from "../../api";
import { Section } from "../../components/page";
import { Badge } from "../../components/ui/badge";
import { matchLabel, STRONG_SCORE } from "./format";

const PARTS: Record<MatchPart, string> = {
  skills: "Skills",
  experience: "Experience",
  preferences: "Your preferences",
  education: "Education",
  direction: "Similarity to your past jobs",
  industry: "Industry",
};
const CHECKS: Record<Eligibility, string> = {
  pass: "Fine",
  fail: "Problem",
  unknown: "Check",
};

export function MatchBadges({ match }: { match: MatchSummary }) {
  return (
    <>
      <Badge variant={match.score >= STRONG_SCORE ? "default" : "secondary"}>
        {match.score} · {matchLabel(match.score)}
      </Badge>
      {match.eligibility === "fail" && <Badge variant="destructive">Not eligible</Badge>}
      {match.eligibility === "unknown" && <Badge variant="outline">Check eligibility</Badge>}
    </>
  );
}

export function MatchSection({ job }: { job: JobDetail }) {
  return (
    <Section title="Your match">
      {job.match ? (
        <Explained match={job.match} />
      ) : job.scoring ? (
        <p role="status" className="text-sm">
          Working out the score…
        </p>
      ) : job.state === "active" ? (
        <p className="text-sm">
          <Link to="/profile" className="font-medium text-primary underline underline-offset-4">
            Save your profile
          </Link>{" "}
          to see how well this job fits you.
        </p>
      ) : (
        <p className="text-sm">Closed jobs are not scored.</p>
      )}
    </Section>
  );
}

function Explained({ match }: { match: Match }) {
  const known = match.parts.reduce((sum, part) => sum + (part.known ? part.weight : 0), 0);
  return (
    <div className="space-y-6 text-sm">
      <div>
        <p className="flex flex-wrap items-center gap-x-3 gap-y-2">
          <span className="text-3xl font-semibold">{match.score}</span>
          <span className="text-muted-foreground">out of 100</span>
          <Badge variant={match.score >= STRONG_SCORE ? "default" : "secondary"}>
            {matchLabel(match.score)}
          </Badge>
        </p>
        <p className="mt-2 max-w-prose text-muted-foreground">
          A rough guide from fixed rules that compare the advert with your saved profile and
          preferences. Read the advert before you decide.
          {known < 50 && " This advert says little that can be compared, so the score is uncertain."}
        </p>
      </div>

      <Block title="Can you apply?">
        <ul className="space-y-3">
          {match.checks.map((check, index) => (
            <li key={index} className="flex items-start gap-3">
              <Badge
                className="w-16"
                variant={
                  check.status === "fail"
                    ? "destructive"
                    : check.status === "pass"
                      ? "secondary"
                      : "outline"
                }
              >
                {CHECKS[check.status]}
              </Badge>
              <div className="min-w-0">
                <p>{check.reason}</p>
                {check.quote && (
                  <blockquote className="mt-1 border-l-2 pl-3 wrap-anywhere text-muted-foreground">
                    {check.quote}
                  </blockquote>
                )}
              </div>
            </li>
          ))}
        </ul>
      </Block>

      <Block title="How the score is made up">
        <ul className="space-y-4">
          {match.parts.map((part) => (
            <li key={part.key}>
              <p className="flex flex-wrap justify-between gap-x-4">
                <span className="font-medium">{PARTS[part.key]}</span>
                <span>
                  {part.points} of {part.weight} points
                </span>
              </p>
              <div aria-hidden className="my-1.5 h-1.5 overflow-hidden rounded-full bg-muted">
                <div
                  className={`h-full rounded-full ${part.known ? "bg-primary" : "bg-input"}`}
                  style={{ width: `${(100 * part.points) / part.weight}%` }}
                />
              </div>
              <p className="max-w-prose wrap-anywhere text-muted-foreground">
                {part.reasons.join(" ")}
                {!part.known && " Unknown, so it counts as half."}
              </p>
            </li>
          ))}
        </ul>
      </Block>

      {match.matched_skills.length > 0 && (
        <Block title="Skills you have">
          <Skills
            items={match.matched_skills.map(({ name, via }) => (via ? `${name} (from ${via})` : name))}
          />
        </Block>
      )}
      {match.missing_skills.length > 0 && (
        <Block title="Skills not in your profile">
          <Skills
            items={match.missing_skills.map(({ name, optional }) =>
              optional ? `${name} (optional)` : name,
            )}
          />
          <p className="mt-2 text-muted-foreground">
            If you have one of these, add it to{" "}
            <Link to="/profile" className="text-primary underline underline-offset-4">
              your profile
            </Link>
            .
          </p>
        </Block>
      )}
    </div>
  );
}

function Block({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div>
      <h3 className="mb-3 font-medium">{title}</h3>
      {children}
    </div>
  );
}

function Skills({ items }: { items: string[] }) {
  return (
    <ul className="flex flex-wrap gap-2">
      {items.map((item) => (
        <li key={item} className="max-w-full">
          <Badge variant="outline" className="h-auto max-w-full whitespace-normal">
            {item}
          </Badge>
        </li>
      ))}
    </ul>
  );
}
