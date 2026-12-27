import { useEffect, useId, useRef, useState } from "react";
import { toast } from "sonner";
import {
  ApiError,
  askFeedback,
  type JobInterview,
  type MockInterview,
  removeMock,
  startMock,
  type Task,
} from "../../api";
import { Confirm, type Question, UnsavedGuard } from "../../components/form";
import { isActive, TaskStatus, useTask } from "../../components/TaskStatus";
import { Alert, AlertDescription } from "../../components/ui/alert";
import { Badge } from "../../components/ui/badge";
import { Button } from "../../components/ui/button";
import { Label } from "../../components/ui/label";
import { Textarea } from "../../components/ui/textarea";
import { useApplication } from "../applications/useApplication";
import { cannotAsk, Quote } from "../jobs/Reports";
import { Feedback } from "./Feedback";
import { KINDS } from "./format";
import { answersSaved, useAnswers } from "./useAnswers";

export function MockInterviews({
  jobId,
  data,
  reload,
}: {
  jobId: number;
  data: JobInterview;
  reload: () => void;
}) {
  const change = useApplication(reload);
  const [question, setQuestion] = useState<Question | null>(null);
  const [newest, ...earlier] = data.mocks;
  // A request that belongs to an earlier mock interview says nothing about this one.
  const asked = data.feedback_task;
  const task =
    newest && asked && new Date(asked.created_at) >= new Date(newest.created_at) ? asked : null;
  const waiting = !!asked && isActive(asked);

  const remove = (mock: MockInterview) =>
    setQuestion({
      title: "Delete this mock interview?",
      text: "Your answers and the feedback on them will be deleted.",
      confirm: "Delete",
      cancel: "Keep it",
      onConfirm: () => void change.run(() => removeMock(mock.id), "Mock interview deleted."),
    });

  return (
    <div className="space-y-6 text-sm">
      <p className="max-w-prose text-muted-foreground">
        Five questions, answered in writing. Your answers stay on this PC until you ask for
        feedback.
      </p>
      {newest && (
        <Practice key={newest.id} mock={newest} data={data} initial={task} reload={reload} />
      )}
      <div className="flex flex-wrap gap-3">
        <Button
          variant={newest ? "outline" : "default"}
          aria-busy={change.busy}
          onClick={() => void change.run(async () => {
              await answersSaved(); // Only the newest mock interview can be saved.
              await startMock(jobId);
            })}
        >
          {newest ? "Start another one" : "Start a mock interview"}
        </Button>
        {newest && !waiting && (
          <Button variant="ghost" className="text-destructive" onClick={() => remove(newest)}>
            Delete this one
          </Button>
        )}
      </div>
      {earlier.length > 0 && (
        <div className="space-y-2 border-t pt-6">
          <h3 className="font-medium">Earlier mock interviews</h3>
          {earlier.map((mock) => (
            <details key={mock.id} className="rounded-lg border p-3">
              <summary className="cursor-pointer">
                {new Date(mock.created_at).toLocaleString()}, {count(mock)}
              </summary>
              <div className="mt-4 space-y-4">
                {mock.feedback ? (
                  <Feedback feedback={mock.feedback} at={mock.feedback_at} />
                ) : (
                  mock.items.map((item) => (
                    <div key={item.question} className="space-y-2">
                      <p className="font-medium wrap-anywhere">{item.question}</p>
                      <Quote source="Your answer">{item.answer || "Not answered"}</Quote>
                    </div>
                  ))
                )}
                <Button variant="ghost" className="text-destructive" onClick={() => remove(mock)}>
                  Delete
                </Button>
              </div>
            </details>
          ))}
        </div>
      )}
      <Confirm question={question} close={() => setQuestion(null)} />
    </div>
  );
}

const count = (mock: MockInterview) =>
  `${mock.items.filter((item) => item.answer.trim()).length} of ${mock.items.length} answered`;

function Practice({
  mock,
  data,
  initial,
  reload,
}: {
  mock: MockInterview;
  data: JobInterview;
  initial: Task | null;
  reload: () => void;
}) {
  const { answers, change, save, state, problem } = useAnswers(mock);
  const [at, setAt] = useState(() =>
    Math.max(
      mock.items.findIndex((item) => !item.answer.trim()),
      0,
    ),
  );
  const [task, setTask] = useTask(initial, (ended) => {
    toast(ended.status === "completed" ? "Your feedback is ready." : "There is no feedback.");
    reload();
  });
  const [asking, setAsking] = useState(false);
  const busy = asking || (!!task && isActive(task));
  const id = useId();
  const field = useRef<HTMLTextAreaElement>(null);
  const moved = useRef(false);
  useEffect(() => {
    if (moved.current) field.current?.focus(); // Also reads the new question aloud.
    moved.current = false;
  }, [at]);

  const item = mock.items[at]!;
  const answered = answers.filter((answer) => answer.trim()).length;
  const go = (next: number) => {
    moved.current = true;
    setAt(next);
    void save();
  };

  async function ask() {
    setAsking(true);
    try {
      if (!(await save())) return; // The problem is on the page.
      const next = await askFeedback(mock.id);
      if (!isActive(next)) {
        toast("Nothing has changed since the last feedback.");
        reload();
      }
      setTask(next);
    } catch (error) {
      toast(error instanceof ApiError ? error.message : "Something went wrong.");
    } finally {
      setAsking(false);
    }
  }

  return (
    <>
      <div className="space-y-4 rounded-lg border p-4">
        <p className="flex flex-wrap items-center gap-2 text-muted-foreground">
          Question {at + 1} of {mock.items.length}
          <Badge variant="outline">{KINDS[item.kind]}</Badge>
        </p>
        <div>
          <Label htmlFor={id} className="text-base wrap-anywhere">
            {item.question}
          </Label>
          <p id={`${id}-tip`} className="mt-1 max-w-prose text-muted-foreground wrap-anywhere">
            {item.tip}
          </p>
          <Textarea
            id={id}
            ref={field}
            className="mt-3 min-h-40"
            aria-describedby={`${id}-tip`}
            readOnly={busy}
            value={answers[at]}
            onChange={(event) => change(at, event.target.value)}
            onBlur={() => void save()}
          />
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <Button variant="outline" disabled={at === 0} onClick={() => go(at - 1)}>
            Previous
          </Button>
          <Button
            variant="outline"
            disabled={at === mock.items.length - 1}
            onClick={() => go(at + 1)}
          >
            Next
          </Button>
          <p className="text-muted-foreground">
            {answered} of {mock.items.length} answered.{" "}
            {state === "saved" ? answered > 0 && "Saved." : state === "changed" && "Saving…"}
          </p>
        </div>
        {state === "failed" && (
          <Alert variant="destructive">
            <AlertDescription>
              {problem}
              <Button variant="outline" size="sm" className="mt-2" onClick={() => void save()}>
                Try again
              </Button>
            </AlertDescription>
          </Alert>
        )}
      </div>

      <div className="space-y-3">
        {cannotAsk(data.prep.unavailable, data.enabled) ?? (
          <>
            <p className="max-w-prose text-muted-foreground">
              Feedback sends your answers, the advert and your profile to Codex, without your name,
              contact details, address and links. All answers together are one request.
            </p>
            <Button
              aria-busy={busy}
              disabled={answered === 0}
              onClick={() => !busy && void ask()}
            >
              {busy ? "Working…" : mock.feedback ? "Get new feedback" : "Get feedback"}
            </Button>
          </>
        )}
        {task && task.status !== "completed" && <TaskStatus task={task} />}
      </div>
      {mock.feedback && (
        <div className="border-t pt-6">
          <Feedback feedback={mock.feedback} at={mock.feedback_at} />
        </div>
      )}
      <UnsavedGuard dirty={state === "failed"} closing={state !== "saved"} />
    </>
  );
}
