import { FileUp } from "lucide-react";
import { useEffect, useId, useRef, useState } from "react";
import { toast } from "sonner";
import {
  ApiError,
  type CvDraft,
  importCv,
  type Profile,
  type SavedProfile,
  saveProfile,
} from "../../api";
import {
  Confirm,
  type Question,
  SaveBar,
  TextField,
  useSave,
} from "../../components/form";
import { CvFields, EMPTY, type Form, fromForm, toForm } from "../../components/CvFields";
import { Section } from "../../components/page";
import { Alert, AlertDescription, AlertTitle } from "../../components/ui/alert";
import { Button } from "../../components/ui/button";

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
        <CvFields form={form} set={set} errors={errors} prefix="profile" onRemove={clear} />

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
