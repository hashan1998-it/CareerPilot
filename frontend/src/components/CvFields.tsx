import { Plus, Trash2 } from "lucide-react";
import { type ReactNode, useEffect, useId, useRef, useState } from "react";
import type {
  Achievement,
  CvSection,
  Education,
  Experience,
  FieldErrors,
  FirstSection,
  LeftOut,
  Profile,
  Project,
  Reference,
} from "../api";
import { Choice, fromLines, listError, TextField, toLines } from "./form";
import { Section } from "./page";
import { Button } from "./ui/button";
import { Checkbox } from "./ui/checkbox";
import { Label } from "./ui/label";

/** The fields of a CV. The profile and the CVs made from it share them. */

const FIRST_SECTIONS: Record<FirstSection, string> = {
  auto: "Automatic",
  skills: "Skills",
  experience: "Work experience",
  projects: "Projects",
  education: "Education and certifications",
};

const CV_THEMES = {
  classic: "Classic monochrome",
  navy: "Navy accent",
  minimal: "Minimal teal · left aligned",
};

const SECTIONS: CvSection[] = ["summary", "experience", "projects", "skills", "education", "certifications", "languages", "achievements"];

const LISTS = ["links", "skills", "certifications", "languages"] as const;
type ListKey = (typeof LISTS)[number];
/** The profile as it is being edited: each list is text with one item per line. */
export type Form = Omit<Profile, ListKey> & Record<ListKey, string>;

export const EMPTY: Profile = {
  full_name: "",
  headline: "",
  show_photo: true,
  first_section: "auto",
  cv_theme: "classic",
  email: null,
  phone: "",
  location: "",
  links: [],
  summary: "",
  skills: [],
  skill_groups: [],
  experience: [],
  education: [],
  projects: [],
  certifications: [],
  languages: [],
  achievements: [],
  references: [],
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
  grade: "",
  score: "",
  start: null,
  end: null,
  details: "",
};
const NEW_PROJECT: Project = { name: "", technologies: "", links: [], description: "" };
const NEW_ACHIEVEMENT: Achievement = { text: "", date: null };
const NEW_REFERENCE: Reference = { name: "", role: "", organisation: "", email: null, phone: "" };

/** A group is one line, such as "Testing: Vitest, Playwright". Other lines are single skills. */
function skillsToText({ skills, skill_groups }: Pick<Profile, "skills" | "skill_groups">) {
  const grouped = new Set(skill_groups.flatMap((group) => group.skills));
  return toLines([
    ...skill_groups.map((group) => `${group.name}: ${group.skills.join(", ")}`),
    ...skills.filter((skill) => !grouped.has(skill)),
  ]);
}
function skillsFromText(text: string) {
  const skill_groups: Profile["skill_groups"] = [];
  const single: string[] = [];
  for (const line of fromLines(text)) {
    const group = /^([^:,]+):\s*(.*)$/.exec(line);
    if (!group) {
      single.push(line);
      continue;
    }
    // Commas in brackets belong to the skill: "AWS (EC2, S3)".
    const skills = group[2]!.split(/,\s*(?![^()]*\))/).map((skill) => skill.trim());
    skill_groups.push({ name: group[1]!.trim(), skills: skills.filter(Boolean) });
  }
  const all = [...skill_groups.flatMap((group) => group.skills), ...single];
  return { skills: [...new Set(all)], skill_groups };
}

export const toForm = (profile: Profile): Form => ({
  ...profile,
  links: toLines(profile.links),
  skills: skillsToText(profile),
  certifications: toLines(profile.certifications),
  languages: toLines(profile.languages),
});
export const fromForm = (form: Form): Profile => ({
  ...form,
  links: fromLines(form.links),
  ...skillsFromText(form.skills),
  certifications: fromLines(form.certifications),
  languages: fromLines(form.languages),
});

const unmarked = (text: string) => text.replace(/\*\*(\S(?:[^*\n]*\S)?)\*\*/g, "$1");
const hasLine = (description: string, text: string) =>
  description
    .split("\n")
    .some((line) => unmarked(line.replace(/^\s*[•●▪◦‣·*–—-]\s+/, "").trim()) === text);

/** Adds back what a draft left out. `added` if it is there, null if there is no place for it. */
export function addBack(form: Form, item: LeftOut): Form | "added" | null {
  if (item.place === "Summary") {
    return form.summary.trim() ? "added" : { ...form, summary: item.marked ?? item.text };
  }
  if (item.place === "Projects") {
    if (form.projects.some((project) => project.name === item.text)) return "added";
    return item.project ? { ...form, projects: [...form.projects, item.project] } : null;
  }
  if (item.place === "Skills") {
    if (!item.skills) return null;
    const now = skillsFromText(form.skills);
    if (item.skills.every((skill) => now.skills.includes(skill))) return "added";
    const groups = now.skill_groups.map((group) => ({ ...group, skills: [...group.skills] }));
    for (const { name, skills } of item.skill_groups ?? []) {
      const missing = skills.filter((skill) => !now.skills.includes(skill));
      const group = groups.find((known) => known.name === name);
      if (group) group.skills.push(...missing);
      else if (missing.length > 0) groups.push({ name, skills: missing });
    }
    const skills = [...new Set([...now.skills, ...item.skills])];
    return { ...form, skills: skillsToText({ skills, skill_groups: groups }) };
  }
  const extend = (description: string) =>
    [description.trimEnd(), item.marked ?? item.text].filter(Boolean).join("\n");
  const jobs = form.experience.filter(
    (job) => [job.title, job.company].filter(Boolean).join(", ") === item.place,
  );
  const projects = form.projects.filter((project) => project.name === item.place);
  const [entry, other] = [...jobs, ...projects];
  if (!entry || other) return null; // It must be clear where it belongs.
  if (hasLine(entry.description, item.text)) return "added";
  const description = extend(entry.description);
  return {
    ...form,
    experience: form.experience.map((job) => (job === entry ? { ...job, description } : job)),
    projects: form.projects.map((one) => (one === entry ? { ...one, description } : one)),
  };
}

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
  const photoId = useId();
  const [dragged, setDragged] = useState<CvSection | null>(null);
  const hidden = form.hidden_sections ?? [];
  const preferred = form.first_section === "auto" ? "experience" : form.first_section;
  const initial: CvSection[] = ["summary", preferred];
  if (preferred === "education") initial.push("certifications");
  const order = [...new Set([...(form.section_order?.length ? form.section_order : initial), ...SECTIONS])];
  function move(index: number, offset: number) {
    const next = [...order];
    next.splice(index + offset, 0, ...next.splice(index, 1));
    set("section_order", next);
  }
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
            label="Headline"
            hint="The line below your name, such as Backend Engineer (Python, SQL)."
            value={form.headline}
            error={errors[`${prefix}.headline`]}
            onChange={(value) => set("headline", value)}
          />
          <div className="flex items-center gap-2">
            <Checkbox
              id={photoId}
              checked={form.show_photo}
              onCheckedChange={(checked) => set("show_photo", checked === true)}
            />
            <Label htmlFor={photoId}>Show my photo on the CV, if I have added one</Label>
          </div>
          {!form.section_order?.length && <div className="space-y-1">
            <Choice
              label="First section on the CV"
              value={form.first_section}
              options={FIRST_SECTIONS}
              onChange={(value) => set("first_section", value)}
            />
            <p className="max-w-prose text-sm text-muted-foreground">
              It comes after the summary, and empty sections are left out. Automatic starts with
              work experience, or with what Codex finds strongest for the job.
            </p>
          </div>}
          <details className="rounded-lg border p-3 text-sm">
            <summary className="cursor-pointer font-medium">Section order and visibility</summary>
            <p className="my-2 text-muted-foreground">Unchecked sections stay in the editor. Moving a section sets a custom order.</p>
            {order.map((key, index) => (
              <div key={key} className="flex items-center gap-2 border-b py-1"
                draggable
                onDragStart={() => setDragged(key)}
                onDragEnd={() => setDragged(null)}
                onDragOver={event => event.preventDefault()}
                onDrop={event => {
                  event.preventDefault();
                  if (dragged) move(order.indexOf(dragged), index - order.indexOf(dragged));
                  setDragged(null);
                }}>
                <label className="flex flex-1 items-center gap-2 capitalize">
                  <input type="checkbox" checked={!hidden.includes(key)}
                    onChange={() => set("hidden_sections", hidden.includes(key) ? hidden.filter(item => item !== key) : [...hidden, key])} />
                  {key}
                </label>
                {[-1, 1].map(step => (
                  <Button key={step} type="button" variant="ghost" size="sm"
                    aria-label={`Move ${key} ${step < 0 ? "up" : "down"}`}
                    disabled={index + step < 0 || index + step >= order.length}
                    onClick={() => move(index, step)}>{step < 0 ? "↑" : "↓"}</Button>
                ))}
              </div>
            ))}
            <label className="my-3 flex items-center gap-2">
              <input type="checkbox" checked={!!form.academic_awards}
                onChange={event => set("academic_awards", event.target.checked)} />
              Place all achievements under education when they are academic
            </label>
            {!!form.section_order?.length && <Button type="button" variant="outline" size="sm"
              onClick={() => set("section_order", [])}>Reset section order</Button>}
          </details>
          <Choice
            label="CV theme"
            value={form.cv_theme ?? "classic"}
            options={CV_THEMES}
            onChange={(value) => set("cv_theme", value)}
          />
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
            hint={BOLD_HINT}
            multiline
            value={form.summary}
            error={errors[`${prefix}.summary`]}
            onChange={(value) => set("summary", value)}
          />
        </div>
      </Section>

      <Entries
        title="Experience"
        name="a job"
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
        name="a qualification"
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

      <Entries
        title="Projects"
        name="a project"
        entries={form.projects}
        blank={NEW_PROJECT}
        onChange={(entries) => set("projects", entries)}
        onRemove={onRemove}
        error={errors[`${prefix}.projects`]}
      >
        {(project, change, index) => (
          <ProjectFields
            project={project}
            change={change}
            errors={errors}
            prefix={`${prefix}.projects.${index}`}
          />
        )}
      </Entries>

      <Section title="Skills and more">
        <div className="space-y-4">
          <TextField
            label="Skills"
            hint="One per line. For a group, write a line such as Testing: Vitest, Playwright. The group Soft skills gets its own heading."
            multiline
            value={form.skills}
            error={skillError(errors, prefix)}
            onChange={(value) => set("skills", value)}
          />
          {(
            [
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

      <Entries
        title="Achievements"
        name="an achievement"
        entries={form.achievements}
        blank={NEW_ACHIEVEMENT}
        onChange={(entries) => set("achievements", entries)}
        onRemove={onRemove}
        error={errors[`${prefix}.achievements`]}
      >
        {(item, change, index) => (
          <div className="grid gap-4 sm:grid-cols-[2fr_1fr]">
            <TextField
              label="Achievement"
              required
              value={item.text}
              error={errors[`${prefix}.achievements.${index}.text`]}
              onChange={(text) => change({ text })}
            />
            <TextField
              label="Date"
              value={item.date ?? ""}
              error={errors[`${prefix}.achievements.${index}.date`]}
              onChange={(value) => change({ date: value.trim() || null })}
            />
          </div>
        )}
      </Entries>

      {prefix === "profile" && (
        <Entries
          title="References"
          name="a reference"
          entries={form.references}
          blank={NEW_REFERENCE}
          onChange={(entries) => set("references", entries)}
          onRemove={onRemove}
          error={errors[`${prefix}.references`]}
          before={
            <p className="mb-4 max-w-prose text-sm text-muted-foreground">
              Kept here for when an employer asks. They are never on a CV and never sent to Codex.
            </p>
          }
        >
          {(person, change, index) => (
            <div className="grid gap-4 sm:grid-cols-2">
              {(
                [
                  ["name", "Name"],
                  ["role", "Role"],
                  ["organisation", "Organisation"],
                  ["phone", "Reference phone"],
                ] as const
              ).map(([key, label]) => (
                <TextField
                  key={key}
                  label={label}
                  required={key === "name"}
                  value={person[key]}
                  error={errors[`${prefix}.references.${index}.${key}`]}
                  onChange={(value) => change({ [key]: value })}
                />
              ))}
              <TextField
                label="Reference email"
                type="email"
                value={person.email ?? ""}
                error={errors[`${prefix}.references.${index}.email`]}
                onChange={(value) => change({ email: value || null })}
              />
            </div>
          )}
        </Entries>
      )}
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
  before,
  children,
}: {
  title: string;
  name: string;
  entries: T[];
  blank: T;
  onChange: (entries: T[]) => void;
  onRemove: () => void;
  error?: string;
  before?: ReactNode;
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
      {before}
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
        Add {name}
      </Button>
    </Section>
  );
}

const BOLD_HINT = "Write **two stars** around words to print them in bold.";
const DATE_HINT = "Such as 2024 or 2024-06.";

function skillError(errors: FieldErrors, prefix: string) {
  const key = Object.keys(errors).find((name) => name.startsWith(`${prefix}.skill`));
  return key && errors[key];
}

/** A list edited as lines. It keeps what is typed, such as an empty last line. */
function LinesField({
  value,
  onChange,
  ...field
}: {
  label: string;
  hint: string;
  error?: string;
  value: string[];
  onChange: (value: string[]) => void;
}) {
  const [typed, setTyped] = useState(() => toLines(value));
  const text = toLines(fromLines(typed)) === toLines(value) ? typed : toLines(value);
  return (
    <TextField
      {...field}
      multiline
      value={text}
      onChange={(next) => {
        setTyped(next);
        onChange(fromLines(next));
      }}
    />
  );
}

function ProjectFields({
  project,
  change,
  errors,
  prefix,
}: {
  project: Project;
  change: (part: Partial<Project>) => void;
  errors: FieldErrors;
  prefix: string;
}) {
  return (
    <div className="space-y-4">
      <div className="grid gap-4 sm:grid-cols-2">
        <TextField
          label="Project name"
          required
          value={project.name}
          error={errors[`${prefix}.name`]}
          onChange={(name) => change({ name })}
        />
        <TextField
          label="Technologies"
          value={project.technologies}
          error={errors[`${prefix}.technologies`]}
          onChange={(technologies) => change({ technologies })}
        />
      </div>
      <LinesField
        label="Project links"
        hint="One web address per line, such as the live site and the GitHub page."
        value={project.links}
        error={listError(errors, `${prefix}.links`, toLines(project.links))}
        onChange={(links) => change({ links })}
      />
      <TextField
        label="Project description"
        hint={BOLD_HINT}
        multiline
        value={project.description}
        error={errors[`${prefix}.description`]}
        onChange={(description) => change({ description })}
      />
    </div>
  );
}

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
        hint={BOLD_HINT}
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
          label="Class or grade"
          value={study.grade}
          error={error("grade")}
          onChange={(grade) => change({ grade })}
        />
        <TextField
          label="Score"
          hint="Such as GPA: 3.5/4.0."
          value={study.score}
          error={error("score")}
          onChange={(score) => change({ score })}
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
