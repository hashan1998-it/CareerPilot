import { ArrowLeft, Download } from "lucide-react";
import { useCallback, useState } from "react";
import { Link, useNavigate, useParams } from "react-router";
import { toast } from "sonner";
import {
  ApiError,
  type CareerDocument,
  downloadAddress,
  type FieldErrors,
  getDocument,
  getPreview,
  type LeftOut as LeftOutItem,
  type Letter,
  removeDocument,
  saveDocument,
  type Term,
} from "../../api";
import { addBack, CvFields, type Form, fromForm, toForm } from "../../components/CvFields";
import {
  Choice,
  Confirm,
  type Question,
  SaveBar,
  SAVED,
  TextField,
  UnsavedGuard,
  useSave,
} from "../../components/form";
import { Loaded, PageHeader, Section } from "../../components/page";
import { Alert, AlertDescription, AlertTitle } from "../../components/ui/alert";
import { Badge } from "../../components/ui/badge";
import { Button } from "../../components/ui/button";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "../../components/ui/tabs";
import { useLoad } from "../../useLoad";
import { CvReview } from "./CvReview";
import { askToDelete, describe, KINDS } from "./format";

export function DocumentPage() {
  const { id = "" } = useParams();
  const load = useCallback((signal: AbortSignal) => getDocument(id, signal), [id]);
  const [state, retry] = useLoad(load);
  const document = state.status === "ready" ? state.data : null;
  return (
    <>
      <Button variant="ghost" className="mb-3 -ml-2.5" asChild>
        <Link to={document ? `/jobs/${document.job_id}?tab=documents` : "/documents"}>
          <ArrowLeft aria-hidden />
          {document ? "Back to the job" : "Back to documents"}
        </Link>
      </Button>
      <PageHeader
        title={document ? `${KINDS[document.kind]} for ${document.job_title}` : "Document"}
        description={document ? (document.company ?? "Company not stated") : undefined}
      />
      <Loaded state={state} retry={retry}>
        {(data) => <Editor key={data.id} document={data} />}
      </Loaded>
    </>
  );
}

/** The content as it is being edited. */
type Draft = { kind: "cv"; form: Form } | { kind: "cover_letter"; form: Letter };
const toDraft = (document: CareerDocument): Draft =>
  document.kind === "cv"
    ? { kind: "cv", form: toForm(document.content) }
    : { kind: "cover_letter", form: document.content };
const toContent = (draft: Draft) => (draft.kind === "cv" ? fromForm(draft.form) : draft.form);

function Editor({ document }: { document: CareerDocument }) {
  const [draft, setDraft] = useState(() => toDraft(document));
  const [question, setQuestion] = useState<Question | null>(null);
  const { form: formRef, saving, message, errors, save, clear } = useSave();
  const navigate = useNavigate();
  const newest = document.versions[0]!;
  const isOld = newest.id !== document.id;
  const dirty = JSON.stringify(toContent(draft)) !== JSON.stringify(toContent(toDraft(document)));

  const store = () =>
    save(async () => {
      const saved = await saveDocument(document.id, toContent(draft));
      toast(`Saved as version ${saved.version}.`);
      await navigate(`/documents/${saved.id}`, { replace: true, state: SAVED });
    });

  async function remove(all: boolean) {
    try {
      await removeDocument(document.id, all);
    } catch (error) {
      toast(error instanceof ApiError ? error.message : "Something went wrong.");
      return;
    }
    const next = all ? undefined : document.versions.find((version) => version.id !== document.id);
    toast(next ? `Version ${document.version} deleted.` : `${KINDS[document.kind]} deleted.`);
    await navigate(next ? `/documents/${next.id}` : `/jobs/${document.job_id}?tab=documents`, {
      replace: true,
      state: SAVED,
    });
  }

  return (
    <div className="space-y-6">
      <div className="grid grid-cols-1 items-end gap-4 sm:grid-cols-[minmax(0,1fr)_auto]">
        <Choice
          label="Version"
          options={Object.fromEntries(
            // The leading space keeps the order: number-like keys would be sorted.
            document.versions.map((version) => [` ${version.id}`, describe(version)]),
          )}
          value={` ${document.id}`}
          onChange={(id) => void navigate(`/documents/${id.trim()}`, { replace: true })}
        />
        <div className="flex flex-wrap gap-3">
          {(["pdf", "docx"] as const).map((format) => (
            <Button key={format} variant="outline" asChild>
              <a href={downloadAddress(document.id, format)} download>
                <Download aria-hidden />
                {format === "pdf" ? "Download PDF" : "Download Word"}
              </a>
            </Button>
          ))}
        </div>
      </div>
      {dirty && (
        <p className="text-sm text-muted-foreground">
          Downloads and the preview do not contain your unsaved changes.
        </p>
      )}
      {isOld && (
        <Alert role="note">
          <AlertDescription>
            <p>This is an older version. The newest is version {newest.version}.</p>
            {!dirty && (
              <Button
                variant="outline"
                size="sm"
                className="mt-2"
                aria-busy={saving}
                onClick={() => void store()}
              >
                Use this version again
              </Button>
            )}
          </AlertDescription>
        </Alert>
      )}
      <Notes notes={document.notes} />
      {document.kind === "cv" && <CvReview document={document} />}
      {document.changes && (
        <>
          <Terms terms={document.changes.terms ?? []} />
          <Questions questions={document.changes.questions ?? []} />
          {document.origin === "codex" && <Changes changes={document.changes} />}
          {draft.kind === "cv" && (
            <LeftOut
              items={document.changes.left_out ?? []}
              form={draft.form}
              onAdd={(form) => setDraft({ kind: "cv", form })}
            />
          )}
        </>
      )}

      <Tabs defaultValue="edit">
        <TabsList>
          <TabsTrigger value="edit">Edit</TabsTrigger>
          <TabsTrigger value="preview">Preview</TabsTrigger>
        </TabsList>
        {/* It stays on the page so that looking at the preview does not lose changes. */}
        <TabsContent value="edit" forceMount className="mt-4 data-[state=inactive]:hidden">
          <form
            ref={formRef}
            aria-label={KINDS[document.kind]}
            noValidate
            className="space-y-6"
            onSubmit={(event) => {
              event.preventDefault();
              void store();
            }}
          >
            {draft.kind === "cv" ? (
              <CvFields
                form={draft.form}
                set={(key, value) =>
                  setDraft((now) =>
                    now.kind === "cv" ? { ...now, form: { ...now.form, [key]: value } } : now,
                  )
                }
                errors={errors}
                prefix="content"
                onRemove={clear}
              />
            ) : (
              <LetterFields
                form={draft.form}
                errors={errors}
                onChange={(form) => setDraft({ kind: "cover_letter", form })}
              />
            )}
            <SaveBar
              label={`Save as version ${newest.version + 1}`}
              saving={saving}
              dirty={dirty}
              message={message}
              onDiscard={() =>
                setQuestion({
                  title: "Discard your changes?",
                  text: "The form will go back to the saved version.",
                  confirm: "Discard",
                  cancel: "Keep editing",
                  onConfirm: () => {
                    setDraft(toDraft(document));
                    clear();
                  },
                })
              }
            >
              Changes here do not change your profile.
            </SaveBar>
          </form>
        </TabsContent>
        <TabsContent value="preview" className="mt-4">
          <Preview id={document.id} isCv={document.kind === "cv"} />
        </TabsContent>
      </Tabs>
      <div className="flex flex-wrap gap-3">
        {document.versions.length > 1 && (
          <Button
            variant="ghost"
            className="text-destructive"
            onClick={() =>
              setQuestion({
                title: `Delete version ${document.version}?`,
                text: "It cannot be brought back. The other versions stay.",
                confirm: "Delete",
                cancel: "Keep it",
                onConfirm: () => void remove(false),
              })
            }
          >
            Delete this version
          </Button>
        )}
        <Button
          variant="ghost"
          className="text-destructive"
          onClick={() => setQuestion({ ...askToDelete(document), onConfirm: () => void remove(true) })}
        >
          Delete the whole {document.kind === "cv" ? "CV" : "cover letter"}
        </Button>
      </div>
      <Confirm question={question} close={() => setQuestion(null)} />
      <UnsavedGuard dirty={dirty} />
    </div>
  );
}

function Notes({ notes }: { notes: string[] }) {
  if (notes.length === 0) {
    return (
      <p className="text-sm text-muted-foreground">
        The fact check found nothing that differs from your profile. It compares numbers, skills,
        titles and dates, not the meaning of each sentence, so read it before you send it.
      </p>
    );
  }
  return (
    <Alert role="note">
      <AlertTitle>Check before you send it</AlertTitle>
      <AlertDescription>
        <ul className="list-disc space-y-1 pl-5 wrap-anywhere">
          {notes.map((note) => (
            <li key={note}>{note}</li>
          ))}
        </ul>
        <p className="mt-2">
          Remove what is not true. If something is true, add it to{" "}
          <Link to="/profile">your profile</Link>.
        </p>
      </AlertDescription>
    </Alert>
  );
}

function Terms({ terms }: { terms: Term[] }) {
  if (terms.length === 0) return null;
  const shown = terms.filter((item) => item.in_cv);
  const reworded = terms.filter((item) => !item.in_cv && item.proof);
  const missing = terms.filter((item) => !item.in_cv && !item.proof);
  return (
    <Section title="Match with the advert">
      <div className="space-y-4 text-sm">
        <p>
          Keyword check covers {shown.length + reworded.length} of the {terms.length} things that matter
          most in the advert. This counts mentions and matching phrases.
        </p>
        {shown.length > 0 && (
          <div>
            <p className="mb-2 font-medium">In the CV</p>
            <TermList terms={shown} />
          </div>
        )}
        {reworded.length > 0 && (
          <div>
            <p className="font-medium">In the CV in other words</p>
            <p className="max-w-prose text-muted-foreground">
              Use the advert&rsquo;s words too, if they are just as true.
            </p>
            <ul className="mt-2 max-w-prose list-disc space-y-1 pl-5 wrap-anywhere">
              {reworded.map(({ term, proof }) => (
                <li key={term}>
                  {term}: <span className="text-muted-foreground">{proof}</span>
                </li>
              ))}
            </ul>
          </div>
        )}
        {missing.length > 0 && (
          <div>
            <p className="font-medium">Not found</p>
            <p className="mb-2 max-w-prose text-muted-foreground">
              If one is true for you, add it to your profile and make a new draft. Leave out what is
              not.
            </p>
            <TermList terms={missing} outline />
          </div>
        )}
      </div>
    </Section>
  );
}

function TermList({ terms, outline = false }: { terms: Term[]; outline?: boolean }) {
  return (
    <ul className="flex flex-wrap gap-2">
      {terms.map(({ term }) => (
        <li key={term} className="max-w-full">
          <Badge
            variant={outline ? "outline" : "secondary"}
            className="h-auto max-w-full whitespace-normal"
          >
            {term}
          </Badge>
        </li>
      ))}
    </ul>
  );
}

function Questions({
  questions,
}: {
  questions: { place: string; line: string; question: string }[];
}) {
  if (questions.length === 0) return null;
  return (
    <Section title="Make it stronger">
      <div className="space-y-4 text-sm">
        <p className="max-w-prose text-muted-foreground">
          Real results convince more than duties. Only you know the answers. Add them to{" "}
          <Link to="/profile" className="text-primary underline underline-offset-4">
            your profile
          </Link>{" "}
          and make a new draft, or change the lines here.
        </p>
        <ul className="space-y-4">
          {questions.map((item) => (
            <li key={item.line} className="max-w-prose space-y-1 wrap-anywhere">
              <p className="font-medium">{item.question}</p>
              <p className="text-muted-foreground">
                {item.place}: {item.line}
              </p>
            </li>
          ))}
        </ul>
      </div>
    </Section>
  );
}

function LeftOut({
  items,
  form,
  onAdd,
}: {
  items: LeftOutItem[];
  form: Form;
  onAdd: (form: Form) => void;
}) {
  if (items.length === 0) return null;
  return (
    <Section title="Left out for this job">
      <div className="space-y-3 text-sm">
        <p className="max-w-prose text-muted-foreground">
          Codex found these less useful for this advert. Your profile still has them. If the page
          has room, add the best ones back, then save. The preview says how much fits.
        </p>
        <ul className="space-y-2">
          {items.map((item, index) => {
            const next = addBack(form, item);
            const added = next === "added";
            return (
              <li key={index} className="flex max-w-prose items-start justify-between gap-3">
                <span className="min-w-0 wrap-anywhere">
                  <span className="font-medium">{item.place}: </span>
                  {item.text}
                </span>
                {next && (
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    aria-label={`${added ? "Added" : "Add back"}: ${item.text}`}
                    aria-disabled={added} // Not disabled, which would lose the focus.
                    className="aria-disabled:opacity-70"
                    onClick={() => next !== "added" && onAdd(next)}
                  >
                    {added ? "Added" : "Add back"}
                  </Button>
                )}
              </li>
            );
          })}
        </ul>
      </div>
    </Section>
  );
}

function Changes({ changes }: { changes: NonNullable<CareerDocument["changes"]> }) {
  const { reworded, refused } = changes;
  return (
    <Section title="What Codex reworded">
      <div className="space-y-4 text-sm">
        <p className="max-w-prose text-muted-foreground">
          {reworded.length === 0
            ? "It only changed the order."
            : "Check that each new text still says what you did."}
          {refused > 0 &&
            ` Your own words were kept in ${refused} ${refused === 1 ? "place" : "places"}, because the new text added or left out a fact.`}
        </p>
        {reworded.length > 0 && (
          <ul className="space-y-4">
            {reworded.map((change, index) => (
              <li key={index} className="space-y-1 wrap-anywhere">
                <p className="font-medium">{change.place}</p>
                <p className="max-w-prose text-muted-foreground">
                  <span className="font-medium">Before: </span>
                  {change.before || "(empty)"}
                </p>
                <p className="max-w-prose whitespace-pre-line">
                  <span className="font-medium">Now: </span>
                  {change.after}
                </p>
              </li>
            ))}
          </ul>
        )}
      </div>
    </Section>
  );
}

function LetterFields({
  form,
  errors,
  onChange,
}: {
  form: Letter;
  errors: FieldErrors;
  onChange: (form: Letter) => void;
}) {
  const field = (key: Exclude<keyof Letter, "email">, label: string) => (
    <TextField
      label={label}
      required={key === "full_name"}
      value={form[key]}
      error={errors[`content.${key}`]}
      onChange={(value) => onChange({ ...form, [key]: value })}
    />
  );
  return (
    <>
      <Section title="Letter">
        <div className="space-y-4">
          <div className="grid gap-4 sm:grid-cols-2">
            {field("recipient", "To")}
            {field("date", "Date")}
          </div>
          {field("subject", "Subject")}
          {field("greeting", "Greeting")}
          <TextField
            label="Text"
            hint="Leave an empty line between paragraphs."
            multiline
            value={form.body}
            error={errors["content.body"]}
            onChange={(body) => onChange({ ...form, body })}
          />
          {field("closing", "Closing")}
        </div>
      </Section>
      <Section title="Your contact details">
        <div className="grid gap-4 sm:grid-cols-2">
          {field("full_name", "Full name")}
          <TextField
            label="Email"
            type="email"
            value={form.email ?? ""}
            error={errors["content.email"]}
            onChange={(value) => onChange({ ...form, email: value || null })}
          />
          {field("phone", "Phone")}
          {field("location", "Location")}
        </div>
      </Section>
    </>
  );
}

function Preview({ id, isCv }: { id: number; isCv: boolean }) {
  const load = useCallback((signal: AbortSignal) => getPreview(id, signal), [id]);
  const [state, retry] = useLoad(load);
  return (
    <Loaded state={state} retry={retry}>
      {({ total, pages, room, extracted }) => (
        <div className="space-y-4">
          <p className="text-sm text-muted-foreground">
            {total === 1 ? "1 page" : `${total} pages`}, as in the PDF. The Word file has the same
            text and may break pages elsewhere.
            {pages.length < total && ` Only the first ${pages.length} are shown.`}
          </p>
          {isCv && total > 1 && (
            <p className="text-sm">
              To fit your CV on one page, shorten the summary first, then remove the least relevant
              lines.
            </p>
          )}
          {isCv && total === 1 && room > 0 && (
            <p className="text-sm">
              There is room for about {room} more {room === 1 ? "line" : "lines"} on this page. Fill
              it only with something that helps for this job.
            </p>
          )}
          {isCv && extracted && <details className="rounded-md border p-3 text-sm">
            <summary className="cursor-pointer font-medium">Check PDF text and reading order</summary>
            <p className="my-2 text-muted-foreground">Extracted from the preview pages. Check headings, dates and special characters before applying.</p>
            <pre className="whitespace-pre-wrap break-words">{extracted}</pre>
          </details>}
          {pages.map((page, index) => (
            <img
              key={index}
              src={page}
              alt={`Page ${index + 1} of ${total}. Its text is in the Edit tab.`}
              className="w-full max-w-3xl rounded-lg border bg-white"
            />
          ))}
        </div>
      )}
    </Loaded>
  );
}
