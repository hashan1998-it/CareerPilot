import { Trash2 } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import {
  addInterview,
  getJobInterview,
  type InterviewDate,
  type InterviewPrep,
  type InterviewQuestion,
  prepareInterview,
  removeInterview,
} from "../../api";
import { TextField } from "../../components/form";
import { Loaded, Section } from "../../components/page";
import { Badge } from "../../components/ui/badge";
import { Button } from "../../components/ui/button";
import { useLoad } from "../../useLoad";
import { useApplication } from "../applications/useApplication";
import { dateTime, KINDS } from "../interviews/format";
import { MockInterviews } from "../interviews/MockInterviews";
import { answersSaved } from "../interviews/useAnswers";
import { Block, Bullets, Quote, ReportBody } from "./Reports";

export function InterviewTab({
  jobId,
  applicationId,
  onDateAdded,
}: {
  jobId: number;
  /** The dates belong to it. They are gone when it is. */
  applicationId: number | null;
  onDateAdded: () => void;
}) {
  const load = useCallback(
    async (signal: AbortSignal) => {
      await answersSaved();
      return getJobInterview(jobId, signal);
    },
    [jobId],
  );
  const [state, reload] = useLoad(load);
  const known = useRef(applicationId);
  useEffect(() => {
    if (known.current !== applicationId) reload();
    known.current = applicationId;
  }, [applicationId, reload]);

  return (
    <Loaded state={state} retry={reload}>
      {(data) => (
        <div className="space-y-6">
          <Section title="Interview dates">
            <Dates jobId={jobId} dates={data.interviews} reload={reload} onAdded={onDateAdded} />
          </Section>
          <Section title="Preparation">
            <ReportBody
              title="Preparation"
              about="Likely questions for this job, and what in your profile you could build on. Sends the advert and your profile to Codex, without your name, contact details, address and links."
              report={data.prep}
              enabled={data.enabled}
              reload={reload}
              ask={(fresh) => prepareInterview(jobId, fresh)}
              actions={["Prepare questions", "Prepare again"]}
              changed="The advert, your profile or your preferences have changed since this was written."
            >
              {(prep) => <Preparation prep={prep} />}
            </ReportBody>
            {!data.prep.result && (
              <div className="mt-6 border-t pt-6 text-sm">
                <Block title="Questions that are often asked">
                  <Questions items={data.basic} />
                </Block>
              </div>
            )}
          </Section>
          <Section title="Mock interview">
            <MockInterviews jobId={jobId} data={data} reload={reload} />
          </Section>
        </div>
      )}
    </Loaded>
  );
}

function Dates({
  jobId,
  dates,
  reload,
  onAdded,
}: {
  jobId: number;
  dates: InterviewDate[];
  reload: () => void;
  onAdded: () => void;
}) {
  const change = useApplication(reload);
  const [when, setWhen] = useState("");
  const [notes, setNotes] = useState("");
  return (
    <div className="space-y-4 text-sm">
      {dates.length > 0 && (
        <ul className="divide-y divide-border">
          {dates.map((item) => (
            <li key={item.id} className="flex flex-wrap items-center gap-3 py-3 first:pt-0">
              <div className="min-w-0 flex-1 basis-48">
                <p className="flex flex-wrap items-center gap-2 font-medium">
                  {dateTime(item.scheduled_at)}
                  {new Date(item.scheduled_at) < new Date() && <Badge variant="outline">Past</Badge>}
                </p>
                {item.notes && <p className="wrap-anywhere">{item.notes}</p>}
              </div>
              <Button
                variant="ghost"
                size="icon"
                aria-busy={change.busy}
                aria-label={`Delete: ${dateTime(item.scheduled_at)}`}
                onClick={() =>
                  void change.run(() => removeInterview(item.id), "Interview date deleted.")
                }
              >
                <Trash2 aria-hidden />
              </Button>
            </li>
          ))}
        </ul>
      )}
      <form
        className="grid items-end gap-4 sm:grid-cols-[14rem_1fr_auto]"
        onSubmit={async (event) => {
          event.preventDefault();
          if (!when) return;
          const add = () => addInterview(jobId, new Date(when).toISOString(), notes);
          if (!(await change.run(add, "Interview date added."))) return;
          setWhen("");
          setNotes("");
          onAdded();
        }}
      >
        <TextField
          label="Date and time"
          type="datetime-local"
          required
          value={when}
          onChange={setWhen}
        />
        <TextField label="Place, link or people" value={notes} onChange={setNotes} />
        <Button type="submit" variant="outline" aria-busy={change.busy}>
          Add date
        </Button>
      </form>
      <p className="text-muted-foreground">Times are in this PC&rsquo;s time zone.</p>
    </div>
  );
}

type PreparedQuestion = InterviewQuestion & Partial<InterviewPrep["questions"][number]>;

function Questions({ items }: { items: PreparedQuestion[] }) {
  return (
    <ol className="divide-y divide-border">
      {items.map((item, index) => (
        <li key={index} className="space-y-2 py-4 first:pt-0 last:pb-0">
          <p className="flex flex-wrap items-center gap-2">
            <Badge variant="outline">{KINDS[item.kind]}</Badge>
            <span className="min-w-0 font-medium wrap-anywhere">{item.question}</span>
          </p>
          {item.why && <p className="max-w-prose wrap-anywhere">{item.why}</p>}
          {item.advert_quote && <Quote source="Advert">{item.advert_quote}</Quote>}
          {item.profile_quote && <Quote source="Your profile">{item.profile_quote}</Quote>}
          <p className="max-w-prose wrap-anywhere">
            <span className="font-medium">Tip: </span>
            {item.tip}
          </p>
        </li>
      ))}
    </ol>
  );
}

const PARTS = [
  ["situation", "Situation"],
  ["task", "Task"],
  ["action", "Action"],
  ["result", "Result"],
] as const;

function Preparation({ prep }: { prep: InterviewPrep }) {
  return (
    <>
      <Block title="Likely questions">
        <Questions items={prep.questions} />
      </Block>
      {prep.stories.length > 0 && (
        <Block title="Stories to have ready">
          <p className="mb-4 max-w-prose text-muted-foreground">
            Answer these questions for yourself. Only you know what really happened.
          </p>
          <ul className="space-y-6">
            {prep.stories.map((story, index) => (
              <li key={index} className="space-y-2">
                <p className="font-medium wrap-anywhere">{story.theme}</p>
                <Quote source="Your profile">{story.profile_quote}</Quote>
                <dl className="grid max-w-prose gap-x-4 gap-y-1 sm:grid-cols-[6rem_1fr]">
                  {PARTS.map(([key, label]) => (
                    <div key={key} className="contents">
                      <dt className="font-medium">{label}</dt>
                      <dd className="wrap-anywhere">{story[key]}</dd>
                    </div>
                  ))}
                </dl>
              </li>
            ))}
          </ul>
        </Block>
      )}
      {prep.review.length > 0 && (
        <Block title="Read up on">
          <Bullets items={prep.review} />
        </Block>
      )}
      {prep.to_ask.length > 0 && (
        <Block title="Questions you could ask">
          <Bullets items={prep.to_ask} />
        </Block>
      )}
    </>
  );
}
