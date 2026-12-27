import { useState } from "react";
import { useNavigate } from "react-router";
import { toast } from "sonner";
import { addJob, type NewJob } from "../../api";
import { Choice, TextField, useSave } from "../../components/form";
import { PageHeader, Section } from "../../components/page";
import { Alert, AlertDescription } from "../../components/ui/alert";
import { Button } from "../../components/ui/button";
import { MODES } from "./format";

const BLANK: NewJob = {
  title: "",
  company: "",
  url: "",
  country: "Sri Lanka",
  city: "",
  work_mode: "unknown",
  description: "",
};

export function AddJobPage() {
  const [job, setJob] = useState(BLANK);
  const { form, saving, message, errors, save } = useSave();
  const navigate = useNavigate();
  const field = (name: Exclude<keyof NewJob, "work_mode">) => ({
    value: job[name],
    error: errors[name],
    onChange: (value: string) => setJob((current) => ({ ...current, [name]: value })),
  });

  return (
    <>
      <PageHeader
        title="Add a job"
        description="Use this for vacancies on TopJobs, XpressJobs, LinkedIn and other sites that CareerPilot does not read."
      />
      <form
        ref={form}
        aria-label="Add a job"
        noValidate
        onSubmit={(event) => {
          event.preventDefault();
          void save(async () => {
            const { id, created } = await addJob(job);
            toast(created ? "Job added." : "This job was already in your list.");
            void navigate(`/jobs/${id}`, { replace: true });
          });
        }}
      >
        <Section title="Job details">
          <div className="space-y-4">
            <div className="grid gap-4 sm:grid-cols-2">
              <TextField label="Job title" required {...field("title")} />
              <TextField label="Company" {...field("company")} />
              <TextField label="Country" {...field("country")} />
              <TextField label="City" {...field("city")} />
            </div>
            <Choice
              label="Way of working"
              value={job.work_mode}
              options={MODES}
              onChange={(work_mode) => setJob((current) => ({ ...current, work_mode }))}
            />
            <TextField
              label="Web address"
              hint="Kept as a link for you. CareerPilot does not open it."
              {...field("url")}
            />
            <TextField
              label="Description"
              hint="Copy the advert text and paste it here."
              multiline
              {...field("description")}
            />
          </div>
          {message && (
            <Alert variant="destructive" className="mt-4">
              <AlertDescription>{message}</AlertDescription>
            </Alert>
          )}
          <Button type="submit" className="mt-5" aria-busy={saving}>
            {saving ? "Adding…" : "Add job"}
          </Button>
        </Section>
      </form>
    </>
  );
}
