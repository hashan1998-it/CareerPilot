import { FileUp } from "lucide-react";
import { useEffect, useId, useRef, useState } from "react";
import { toast } from "sonner";
import {
  ApiError,
  type CvDraft,
  importCv,
  PHOTO_ADDRESS,
  type Profile,
  removePhoto,
  type SavedProfile,
  savePhoto,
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
function withDraft(current: Profile, draft: CvDraft["profile"]): Profile {
  const found = Object.entries(draft).filter(
    ([key, value]) =>
      // New skills also replace the old groups.
      (value !== null && value.length > 0) || (key === "skill_groups" && draft.skills.length > 0),
  );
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
        <PhotoSection initial={initial.has_photo} fromCv={draft?.photo ?? null} />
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

const fromBase64 = (text: string) =>
  new Blob([Uint8Array.from(atob(text), (letter) => letter.charCodeAt(0))], { type: "image/png" });

/** Unlike the form, a photo is saved as soon as it is chosen. */
function PhotoSection({ initial, fromCv }: { initial: boolean; fromCv: string | null }) {
  const input = useRef<HTMLInputElement>(null);
  const [exists, setExists] = useState(initial);
  const [change, setChange] = useState(0); // Makes the browser load the new picture.
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function run(action: () => Promise<SavedProfile>, done: string) {
    if (busy) return;
    setBusy(true);
    setError(null);
    try {
      setExists((await action()).has_photo);
      setChange((count) => count + 1);
      toast(done);
    } catch (reason) {
      setError(reason instanceof ApiError ? reason.message : "Something went wrong.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <Section title="Photo">
      <div className="flex flex-wrap items-center gap-4">
        {exists && (
          <img
            src={`${PHOTO_ADDRESS}?change=${change}`}
            alt="You, as printed on your CV"
            className="size-20 rounded-full border"
          />
        )}
        <div className="min-w-0 flex-1 space-y-3">
          <p className="text-sm text-muted-foreground">
            Optional. It is printed on your CVs, stays on this PC and is never sent to Codex.
          </p>
          <div className="flex flex-wrap gap-3">
            {fromCv && (
              <Button
                type="button"
                aria-busy={busy}
                onClick={() => void run(() => savePhoto(fromBase64(fromCv)), "Photo saved.")}
              >
                Use the photo from this CV
              </Button>
            )}
            <Button
              type="button"
              variant="outline"
              aria-busy={busy}
              onClick={() => input.current?.click()}
            >
              {exists ? "Choose another photo" : "Choose a photo"}
            </Button>
            {exists && (
              <Button
                type="button"
                variant="outline"
                aria-busy={busy}
                onClick={() => void run(removePhoto, "Photo removed.")}
              >
                Remove photo
              </Button>
            )}
          </div>
        </div>
      </div>
      <input
        ref={input}
        type="file"
        aria-label="Photo file"
        accept="image/png,image/jpeg"
        hidden
        onChange={(event) => {
          const file = event.target.files?.[0];
          event.target.value = "";
          if (file) void run(() => savePhoto(file), "Photo saved.");
        }}
      />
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
