import { Plus, Trash2 } from "lucide-react";
import { type ReactNode, useEffect, useId, useRef } from "react";
import type { Education, Experience, FieldErrors, Profile } from "../api";
import { fromLines, listError, TextField, toLines } from "./form";
import { Section } from "./page";
import { Button } from "./ui/button";
import { Checkbox } from "./ui/checkbox";
import { Label } from "./ui/label";

/** The fields of a CV. The profile and the CVs made from it share them. */

const LISTS = ["links", "skills", "certifications", "languages"] as const;
type ListKey = (typeof LISTS)[number];
/** The profile as it is being edited: each list is text with one item per line. */
export type Form = Omit<Profile, ListKey> & Record<ListKey, string>;

export const EMPTY: Profile = {
  full_name: "",
  email: null,
  phone: "",
  location: "",
  links: [],
  summary: "",
  skills: [],
  experience: [],
  education: [],
  certifications: [],
  languages: [],
};
const NEW_JOB: Experience = {
  title: "",
  company: "",
  location: "",
  start: null,
  end: null,
  current: false,
  description: "",
};
const NEW_STUDY: Education = {
  qualification: "",
  institution: "",
  start: null,
  end: null,
  details: "",
};

export const toForm = (profile: Profile): Form => ({
  ...profile,
  links: toLines(profile.links),
  skills: toLines(profile.skills),
  certifications: toLines(profile.certifications),
  languages: toLines(profile.languages),
});
export const fromForm = (form: Form): Profile => ({
  ...form,
  links: fromLines(form.links),
  skills: fromLines(form.skills),
  certifications: fromLines(form.certifications),
  languages: fromLines(form.languages),
});

/** `prefix` is what the server puts before the field names in its errors. */
export function CvFields({
  form,
  set,
  errors,
  prefix,
  onRemove,
}: {
  form: Form;
  set: <K extends keyof Form>(key: K, value: Form[K]) => void;
  errors: FieldErrors;
  prefix: string;
  onRemove: () => void;
}) {
  return (
    <>
    <Section title="Personal details">
      <div className="grid gap-4 sm:grid-cols-2">
        <TextField
          label="Full name"
          required
          autoComplete="name"
          value={form.full_name}
          error={errors[`${prefix}.full_name`]}
          onChange={(value) => set("full_name", value)}
        />
        <TextField
          label="Email"
          type="email"
          autoComplete="email"
          value={form.email ?? ""}
          error={errors[`${prefix}.email`]}
          onChange={(value) => set("email", value || null)}
        />
        <TextField
          label="Phone"
          type="tel"
          autoComplete="tel"
          value={form.phone}
          error={errors[`${prefix}.phone`]}
          onChange={(value) => set("phone", value)}
        />
        <TextField
          label="Location"
          value={form.location}
          error={errors[`${prefix}.location`]}
          onChange={(value) => set("location", value)}
        />
      </div>
      <div className="mt-4 space-y-4">
        <TextField
          label="Links"
          hint="One web address per line, such as your LinkedIn or GitHub page."
          multiline
          value={form.links}
          error={listError(errors, `${prefix}.links`, form.links)}
          onChange={(value) => set("links", value)}
        />
        <TextField
          label="Summary"
          multiline
          value={form.summary}
          error={errors[`${prefix}.summary`]}
          onChange={(value) => set("summary", value)}
        />
      </div>
    </Section>

    <Entries
      title="Experience"
      name="job"
      entries={form.experience}
      blank={NEW_JOB}
      onChange={(entries) => set("experience", entries)}
      onRemove={onRemove}
      error={errors[`${prefix}.experience`]}
    >
      {(job, change, index) => (
        <JobFields
          job={job}
          change={change}
          error={(key) => errors[`${prefix}.experience.${index}${key && `.${key}`}`]}
        />
      )}
    </Entries>

    <Entries
      title="Education"
      name="qualification"
      entries={form.education}
      blank={NEW_STUDY}
      onChange={(entries) => set("education", entries)}
      onRemove={onRemove}
      error={errors[`${prefix}.education`]}
    >
      {(study, change, index) => (
        <StudyFields
          study={study}
          change={change}
          error={(key) => errors[`${prefix}.education.${index}${key && `.${key}`}`]}
        />
      )}
    </Entries>

    <Section title="Skills and more">
      <div className="space-y-4">
        {(
          [
            ["skills", "Skills"],
            ["certifications", "Certifications"],
            ["languages", "Spoken languages"],
          ] as const
        ).map(([key, label]) => (
          <TextField
            key={key}
            label={label}
            hint="One per line."
            multiline
            value={form[key]}
            error={listError(errors, `${prefix}.${key}`, form[key])}
            onChange={(value) => set(key, value)}
          />
        ))}
      </div>
    </Section>
    </>
  );
}

function Entries<T>({
  title,
  name,
  entries,
  blank,
  onChange,
  onRemove,
  error,
  children,
}: {
  title: string;
  name: string;
  entries: T[];
  blank: T;
  onChange: (entries: T[]) => void;
  onRemove: () => void;
  error?: string;
  children: (entry: T, change: (part: Partial<T>) => void, index: number) => ReactNode;
}) {
  const add = useRef<HTMLButtonElement>(null);
  const list = useRef<HTMLDivElement>(null);
  const added = useRef(false);

  useEffect(() => {
    if (!added.current) return;
    added.current = false;
    list.current?.querySelector<HTMLElement>("fieldset:last-of-type input")?.focus();
  }, [entries.length]);

  return (
    <Section title={title}>
      <div ref={list} className="space-y-6">
        {entries.map((entry, index) => (
          <fieldset key={index} className="min-w-0 rounded-lg border p-4">
            <legend className="px-1 text-sm font-medium">
              {title} {index + 1}
            </legend>
            {children(
              entry,
              (part) =>
                onChange(entries.map((old, i) => (i === index ? { ...old, ...part } : old))),
              index,
            )}
            <Button
              type="button"
              variant="ghost"
              className="mt-3 text-destructive"
              aria-label={`Remove ${title.toLowerCase()} ${index + 1}`}
              onClick={() => {
                onRemove(); // Errors are tied to positions, which are about to change.
                onChange(entries.filter((_, i) => i !== index));
                add.current?.focus();
              }}
            >
              <Trash2 aria-hidden />
              Remove
            </Button>
          </fieldset>
        ))}
      </div>
      {error && <p className="mt-3 text-sm text-destructive">{error}</p>}
      <Button
        ref={add}
        type="button"
        variant="outline"
        className={entries.length ? "mt-4" : ""}
        onClick={() => {
          added.current = true;
          onChange([...entries, blank]);
        }}
      >
        <Plus aria-hidden />
        Add a {name}
      </Button>
    </Section>
  );
}

const DATE_HINT = "Such as 2024 or 2024-06.";

function JobFields({
  job,
  change,
  error,
}: {
  job: Experience;
  change: (part: Partial<Experience>) => void;
  error: (key: string) => string | undefined;
}) {
  const id = useId();
  return (
    <div className="space-y-4">
      <div className="grid gap-4 sm:grid-cols-2">
        <TextField
          label="Job title"
          required
          value={job.title}
          error={error("title")}
          onChange={(title) => change({ title })}
        />
        <TextField
          label="Company"
          value={job.company}
          error={error("company")}
          onChange={(company) => change({ company })}
        />
        <TextField
          label="Start"
          hint={DATE_HINT}
          value={job.start ?? ""}
          error={error("start")}
          onChange={(value) => change({ start: value.trim() || null })}
        />
        <TextField
          label="End"
          hint={job.current ? "Not needed for a current job." : DATE_HINT}
          disabled={job.current}
          value={job.end ?? ""}
          error={error("end") ?? error("")}
          onChange={(value) => change({ end: value.trim() || null })}
        />
      </div>
      <div className="flex items-center gap-2">
        <Checkbox
          id={id}
          checked={job.current}
          onCheckedChange={(checked) =>
            change(checked === true ? { current: true, end: null } : { current: false })
          }
        />
        <Label htmlFor={id}>I work here now</Label>
      </div>
      <TextField
        label="Job location"
        value={job.location}
        error={error("location")}
        onChange={(location) => change({ location })}
      />
      <TextField
        label="Description"
        multiline
        value={job.description}
        error={error("description")}
        onChange={(description) => change({ description })}
      />
    </div>
  );
}

function StudyFields({
  study,
  change,
  error,
}: {
  study: Education;
  change: (part: Partial<Education>) => void;
  error: (key: string) => string | undefined;
}) {
  return (
    <div className="space-y-4">
      <div className="grid gap-4 sm:grid-cols-2">
        <TextField
          label="Qualification"
          required
          value={study.qualification}
          error={error("qualification")}
          onChange={(qualification) => change({ qualification })}
        />
        <TextField
          label="School or institution"
          value={study.institution}
          error={error("institution")}
          onChange={(institution) => change({ institution })}
        />
        <TextField
          label="Start"
          hint={DATE_HINT}
          value={study.start ?? ""}
          error={error("start")}
          onChange={(value) => change({ start: value.trim() || null })}
        />
        <TextField
          label="End"
          hint={DATE_HINT}
          value={study.end ?? ""}
          error={error("end") ?? error("")}
          onChange={(value) => change({ end: value.trim() || null })}
        />
      </div>
      <TextField
        label="Details"
        multiline
        value={study.details}
        error={error("details")}
        onChange={(details) => change({ details })}
      />
    </div>
  );
}
