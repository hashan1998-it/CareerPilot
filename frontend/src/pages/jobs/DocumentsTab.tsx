import { useCallback, useState } from "react";
import { Link, useNavigate } from "react-router";
import { toast } from "sonner";
import {
  ApiError,
  type DocumentKind,
  draftDocument,
  getJobDocuments,
  type JobDocuments,
  startDocument,
} from "../../api";
import { Loaded, Section } from "../../components/page";
import { isActive, TaskStatus, useTask } from "../../components/TaskStatus";
import { Button } from "../../components/ui/button";
import { useLoad } from "../../useLoad";
import { describe, KINDS } from "../documents/format";

const LINK = "font-medium text-primary underline underline-offset-4";
const ABOUT: Record<DocumentKind, string> = {
  cv: "Codex finds what matters most in this advert, writes your headline and summary for it, turns your job and project lines into achievements, puts the strongest proof first and leaves out what does not help. You see what was left out. It adds no facts: it asks you for missing results. Job titles, employers, dates and education are copied from your profile.",
  cover_letter:
    "Codex writes the paragraphs from your profile and the advert. You add why you want the job.",
};

export function DocumentsTab({ jobId }: { jobId: number }) {
  const load = useCallback((signal: AbortSignal) => getJobDocuments(jobId, signal), [jobId]);
  const [state, reload] = useLoad(load);
  return (
    <Loaded state={state} retry={reload}>
      {(data) => (
        <div className="space-y-6">
          {(["cv", "cover_letter"] as const).map((kind) => (
            <Section key={kind} title={KINDS[kind]}>
              <Body jobId={jobId} kind={kind} data={data} reload={reload} />
            </Section>
          ))}
        </div>
      )}
    </Loaded>
  );
}

function Body({
  jobId,
  kind,
  data,
  reload,
}: {
  jobId: number;
  kind: DocumentKind;
  data: JobDocuments;
  reload: () => void;
}) {
  const { latest } = data[kind];
  const navigate = useNavigate();
  const [task, setTask] = useTask(data[kind].task, (ended) => {
    toast(
      ended.status === "completed"
        ? `The ${KINDS[kind]} draft is ready.`
        : `The ${KINDS[kind]} draft was not made.`,
    );
    reload();
  });
  const [asking, setAsking] = useState(false);
  const busy = asking || (!!task && isActive(task));

  async function run(action: () => Promise<void>) {
    if (busy) return;
    setAsking(true);
    try {
      await action();
    } catch (error) {
      toast(error instanceof ApiError ? error.message : "Something went wrong.");
    } finally {
      setAsking(false);
    }
  }

  const start = () =>
    run(async () => {
      const document = await startDocument(jobId, kind);
      await navigate(`/documents/${document.id}`);
    });
  const draft = () => run(async () => setTask(await draftDocument(jobId, kind)));

  if (data.unavailable && !latest) {
    return (
      <p className="text-sm">
        {data.unavailable}{" "}
        <Link to="/profile" className={LINK}>
          Go to your profile
        </Link>
      </p>
    );
  }
  return (
    <div className="space-y-4 text-sm">
      {latest && (
        <p>
          <Link to={`/documents/${latest.id}`} className={LINK}>
            Open the {kind === "cv" ? "CV" : "cover letter"}
          </Link>
          <span className="mt-1 block text-muted-foreground">{describe(latest)}</span>
        </p>
      )}
      <p className="max-w-prose text-muted-foreground">
        {ABOUT[kind]} Your profile and the advert are sent to Codex without your name, contact
        details, address and links.
        {latest && " Starting again adds a new version and keeps the others."}
      </p>
      {kind === "cv" && !!data.prompts?.length && (
        <div className="rounded-lg border p-4">
          <p className="font-medium">Before you draft</p>
          <ul className="my-2 list-disc space-y-1 pl-5">
            {data.prompts.map((prompt, index) => <li key={index}>{prompt}</li>)}
          </ul>
          <Link className={LINK} to="/profile">Add verified details to your profile</Link>
        </div>
      )}
      {data.draft_unavailable ? (
        <p>{data.draft_unavailable}</p>
      ) : (
        !data.enabled && (
          <p>
            Codex is off.{" "}
            <Link to="/settings" className={LINK}>
              Turn it on in Settings
            </Link>{" "}
            to get a draft.
          </p>
        )
      )}
      <div className="flex flex-wrap gap-3">
        {data.enabled && !data.draft_unavailable && (
          <Button
            variant={latest ? "outline" : "default"}
            aria-busy={busy}
            onClick={() => void draft()}
          >
            {busy ? "Working…" : latest ? "New draft with Codex" : "Draft with Codex"}
          </Button>
        )}
        {!data.unavailable && (
          <Button variant="outline" aria-busy={busy} onClick={() => void start()}>
            {latest ? "New copy of my profile" : "Start without Codex"}
          </Button>
        )}
      </div>
      {task && task.status !== "completed" && <TaskStatus task={task} />}
    </div>
  );
}
