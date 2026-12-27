import { FileUp, Plus, Trash2 } from "lucide-react";
import { type ReactNode, useEffect, useId, useRef, useState } from "react";
import { toast } from "sonner";
import {
  ApiError,
  type CvDraft,
  type Education,
  type Experience,
  importCv,
  type Profile,
  type SavedProfile,
  saveProfile,
} from "../../api";
import {
  Confirm,
  fromLines,
  listError,
  type Question,
  SaveBar,
  TextField,
  toLines,
  useSave,
} from "../../components/form";
import { Section } from "../../components/page";
import { Alert, AlertDescription, AlertTitle } from "../../components/ui/alert";
import { Button } from "../../components/ui/button";
import { Checkbox } from "../../components/ui/checkbox";
import { Label } from "../../components/ui/label";

const LISTS = ["links", "skills", "certifications", "languages"] as const;
type ListKey = (typeof LISTS)[number];
/** The profile as it is being edited: each list is text with one item per line. */
type Form = Omit<Profile, ListKey> & Record<ListKey, string>;

const EMPTY: Profile = {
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

const toForm = (profile: Profile): Form => ({
  ...profile,
  links: toLines(profile.links),
  skills: toLines(profile.skills),
  certifications: toLines(profile.certifications),
  languages: toLines(profile.languages),
});
const fromForm = (form: Form): Profile => ({
  ...form,
  links: fromLines(form.links),
  skills: fromLines(form.skills),
  certifications: fromLines(form.certifications),
  languages: fromLines(form.languages),
});

/** What the CV did not mention keeps its current value. */
function withDraft(current: Profile, draft: Profile): Profile {
  const found = Object.entries(draft).filter(([, value]) => value !== null && value.length > 0);
  return { ...current, ...Object.fromEntries(found) };
}

export function ProfileForm({
  initial,
  onDirtyChange,
}: {
  initial: SavedProfile;
  onDirtyChange: (dirty: boolean) => void;
}) {
  const [saved, setSaved] = useState(initial);
  const [form, setForm] = useState(() => toForm(initial.profile ?? EMPTY));
  const [draft, setDraft] = useState<CvDraft | null>(null);
  const [question, setQuestion] = useState<Question | null>(null);
  const { form: formRef, saving, message, errors, save, clear } = useSave();

  const dirty = JSON.stringify(fromForm(form)) !== JSON.stringify(saved.profile ?? EMPTY);
  useEffect(() => onDirtyChange(dirty), [dirty, onDirtyChange]);

  const set = <K extends keyof Form>(key: K, value: Form[K]) =>
    setForm((current) => ({ ...current, [key]: value }));

  function reset(to: SavedProfile) {
    setSaved(to);
    setForm(toForm(to.profile ?? EMPTY));
    setDraft(null);
    clear();
  }

  return (
    <>
      <div className="mb-6 space-y-6">
        <ImportCv
          hasProfile={saved.profile !== null}
          confirmReplace={(proceed) =>
            dirty
              ? setQuestion({
                  title: "Replace your unsaved changes?",
                  text: "Details found in the CV will replace what is in the form now.",
                  confirm: "Import and replace",
                  cancel: "Cancel",
                  onConfirm: proceed,
                })
              : proceed()
          }
          onDraft={(result) => {
            clear();
            setDraft(result);
            setForm((current) => toForm(withDraft(fromForm(current), result.profile)));
          }}
        />
        {draft && <DraftNotes draft={draft} />}
      </div>

      <form
        ref={formRef}
        aria-label="Your details"
        noValidate
        className="space-y-6"
        onSubmit={(event) => {
          event.preventDefault();
          void save(async () => {
            reset(await saveProfile(saved.version, fromForm(form)));
            toast("Profile saved.");
          });
        }}
      >
        <Section title="Personal details">
          <div className="grid gap-4 sm:grid-cols-2">
            <TextField
              label="Full name"
              required
              autoComplete="name"
              value={form.full_name}
              error={errors["profile.full_name"]}
              onChange={(value) => set("full_name", value)}
            />
            <TextField
              label="Email"
              type="email"
              autoComplete="email"
              value={form.email ?? ""}
              error={errors["profile.email"]}
              onChange={(value) => set("email", value || null)}
            />
            <TextField
              label="Phone"
              type="tel"
              autoComplete="tel"
              value={form.phone}
              error={errors["profile.phone"]}
              onChange={(value) => set("phone", value)}
            />
            <TextField
              label="Location"
              value={form.location}
              error={errors["profile.location"]}
              onChange={(value) => set("location", value)}
            />
          </div>
          <div className="mt-4 space-y-4">
            <TextField
              label="Links"
              hint="One web address per line, such as your LinkedIn or GitHub page."
              multiline
              value={form.links}
              error={listError(errors, "profile.links", form.links)}
              onChange={(value) => set("links", value)}
            />
            <TextField
              label="Summary"
              multiline
              value={form.summary}
              error={errors["profile.summary"]}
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
          onRemove={clear}
          error={errors["profile.experience"]}
        >
          {(job, change, index) => (
            <JobFields
              job={job}
              change={change}
              error={(key) => errors[`profile.experience.${index}${key && `.${key}`}`]}
            />
          )}
        </Entries>

        <Entries
          title="Education"
          name="qualification"
          entries={form.education}
          blank={NEW_STUDY}
          onChange={(entries) => set("education", entries)}
          onRemove={clear}
          error={errors["profile.education"]}
        >
          {(study, change, index) => (
            <StudyFields
              study={study}
              change={change}
              error={(key) => errors[`profile.education.${index}${key && `.${key}`}`]}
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
                error={listError(errors, `profile.${key}`, form[key])}
                onChange={(value) => set(key, value)}
              />
            ))}
          </div>
        </Section>

        <SaveBar
          label="Confirm and save"
          saving={saving}
          dirty={dirty}
          message={message}
          onDiscard={() =>
            setQuestion({
              title: "Discard your changes?",
              text: saved.profile
                ? "The form will go back to your saved profile."
                : "The form will be emptied.",
              confirm: "Discard",
              cancel: "Keep editing",
              onConfirm: () => reset(saved),
            })
          }
        >
          {saved.updated_at
            ? `Saved ${new Date(saved.updated_at).toLocaleString()}`
            : "Nothing is saved until you confirm."}
        </SaveBar>
      </form>
      <Confirm question={question} close={() => setQuestion(null)} />
    </>
  );
}

function ImportCv({
  hasProfile,
  confirmReplace,
  onDraft,
}: {
  hasProfile: boolean;
  confirmReplace: (proceed: () => void) => void;
  onDraft: (draft: CvDraft) => void;
}) {
  const input = useRef<HTMLInputElement>(null);
  const [reading, setReading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function read(file: File) {
    setReading(true);
    setError(null);
    try {
      onDraft(await importCv(file));
    } catch (reason) {
      setError(reason instanceof ApiError ? reason.message : "Something went wrong.");
    } finally {
      setReading(false);
    }
  }

  return (
    <Section title="Import from a CV">
      <p className="text-sm text-muted-foreground">
        Choose a PDF or Word (.docx) file. CareerPilot reads it on this PC, fills in the form below
        for you to check, and does not keep the file.
        {hasProfile && " Your saved profile stays as it is until you save."}
      </p>
      <input
        ref={input}
        type="file"
        aria-label="CV file"
        accept=".pdf,.docx"
        hidden
        onChange={(event) => {
          const file = event.target.files?.[0];
          event.target.value = ""; // Lets the same file be chosen again.
          if (file) confirmReplace(() => void read(file));
        }}
      />
      <Button
        type="button"
        variant="outline"
        className="mt-3"
        aria-busy={reading}
        onClick={() => {
          if (!reading) input.current?.click();
        }}
      >
        <FileUp aria-hidden />
        {reading ? "Reading your CV…" : "Choose a CV file"}
      </Button>
      {error && (
        <Alert variant="destructive" className="mt-3">
          <AlertDescription>{error}</AlertDescription>
        </Alert>
      )}
    </Section>
  );
}

function DraftNotes({ draft }: { draft: CvDraft }) {
  const title = useRef<HTMLHeadingElement>(null);
  const id = useId();
  useEffect(() => title.current?.focus(), [draft]);
  return (
    <section aria-labelledby={id} className="space-y-3 rounded-xl border border-input bg-card p-4">
      <h2 id={id} ref={title} tabIndex={-1} className="font-medium">
        Check the details from your CV
      </h2>
      <p className="text-sm">
        They were copied automatically and can be wrong. Correct them below, then choose “Confirm
        and save”. Details the CV did not mention were left as they were.
      </p>
      {draft.warnings.length > 0 && (
        <Alert role="note">
          <AlertTitle>Please note</AlertTitle>
          <AlertDescription>
            {draft.warnings.map((warning) => (
              <p key={warning}>{warning}</p>
            ))}
          </AlertDescription>
        </Alert>
      )}
      {draft.unplaced && (
        <TextField
          label="Text without a place in the form"
          hint="Copy anything useful into the form. This box is not saved."
          multiline
          readOnly
          value={draft.unplaced}
        />
      )}
    </section>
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
