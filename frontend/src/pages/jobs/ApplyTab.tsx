import { ExternalLink, TriangleAlert } from "lucide-react";
import { useId } from "react";
import {
  type ApplicationStatus,
  type ApplyStep,
  editApplication,
  type JobApplication,
  startApplication,
} from "../../api";
import { Button } from "../../components/ui/button";
import { Checkbox } from "../../components/ui/checkbox";
import { Label } from "../../components/ui/label";
import type { ApplicationChange } from "../applications/useApplication";

const BEFORE: (ApplicationStatus | undefined)[] = [undefined, "saved", "preparing"];

/** The way to apply for this job, step by step. */
export function ApplyTab({
  jobId,
  data: { application, steps },
  change,
}: {
  jobId: number;
  data: JobApplication;
  change: ApplicationChange;
}) {
  const applied = !BEFORE.includes(application?.status);
  const done = new Set(application?.done_steps);
  if (applied) done.add("record");

  /** Ticking the first step means that the user has started. */
  const tick = (step: string, on: boolean) =>
    change.run(async () => {
      const { id, status, done_steps } =
        application ?? (await startApplication(jobId, "preparing"));
      await editApplication(id, {
        done_steps: on ? [...done_steps, step] : done_steps.filter((name) => name !== step),
        ...(status === "saved" && on && { status: "preparing" }),
      });
    });
  const apply = () =>
    application
      ? change.setStatus(application.id, "applied")
      : change.start(jobId, "applied");

  return (
    <div className="space-y-4">
      <p className="max-w-prose text-sm text-muted-foreground">
        You send the application yourself. Tick each step as you finish it.{" "}
        <span role="status">
          {done.size} of {steps.length} done.
        </span>
      </p>
      <ol className="space-y-3">
        {steps.map((step, index) => (
          <StepCard
            key={step.id}
            step={step}
            number={index + 1}
            done={done.has(step.id)}
            onTick={step.id === "record" ? undefined : (on) => void tick(step.id, on)}
          >
            {step.id === "record" &&
              (applied ? (
                <p>Recorded. Notes and reminders are in the Tracking tab.</p>
              ) : (
                <Button aria-busy={change.busy} onClick={() => void apply()}>
                  I have applied
                </Button>
              ))}
          </StepCard>
        ))}
      </ol>
    </div>
  );
}

function StepCard({
  step,
  number,
  done,
  onTick,
  children,
}: {
  step: ApplyStep;
  number: number;
  done: boolean;
  onTick?: (on: boolean) => void;
  children: React.ReactNode;
}) {
  const id = useId();
  const title = `${number}. ${step.title}`;
  return (
    <li className="space-y-3 rounded-xl border bg-card p-4 text-sm">
      <div className="flex items-center gap-3">
        {onTick ? (
          <>
            <Checkbox id={id} checked={done} onCheckedChange={(on) => onTick(on === true)} />
            <Label htmlFor={id} className="text-base">
              {title}
            </Label>
          </>
        ) : (
          <p className="text-base font-medium">{title}</p>
        )}
      </div>
      {step.warnings.map((text) => (
        <p key={text} className="flex max-w-prose gap-2 wrap-anywhere text-destructive">
          <TriangleAlert aria-hidden size={18} className="mt-0.5 shrink-0" />
          <span className="min-w-0">{text}</span>
        </p>
      ))}
      {step.points.map((text) => (
        <p key={text} className="max-w-prose wrap-anywhere">
          {text}
        </p>
      ))}
      {step.quotes.length > 0 && (
        <div className="max-w-prose">
          <p className="text-muted-foreground">The advert says:</p>
          {step.quotes.map((text) => (
            <blockquote key={text} className="mt-2 border-l-2 pl-3 wrap-anywhere">
              {text}
            </blockquote>
          ))}
        </div>
      )}
      {step.links.length > 0 && (
        <div className="flex flex-wrap gap-3">
          {step.links.map((link) => (
            <Button key={link.url} asChild variant="outline">
              <a href={link.url} target="_blank" rel="noopener">
                <ExternalLink aria-hidden />
                {link.label}
                <span className="sr-only">(opens in a new tab)</span>
              </a>
            </Button>
          ))}
        </div>
      )}
      {children}
    </li>
  );
}
