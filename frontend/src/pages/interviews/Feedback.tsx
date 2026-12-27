import type { InterviewFeedback } from "../../api";
import { Badge } from "../../components/ui/badge";
import { Block, Bullets, Quote } from "../jobs/Reports";
import { RATINGS } from "./format";

export function Feedback({ feedback, at }: { feedback: InterviewFeedback; at: string | null }) {
  return (
    <div className="space-y-6">
      <p className="max-w-prose text-muted-foreground">
        Written by Codex{at && ` on ${new Date(at).toLocaleString()}`}. It is one opinion, not how a
        real interviewer will decide.
      </p>
      <Block title="Overall">
        <p className="max-w-prose wrap-anywhere">{feedback.summary}</p>
      </Block>
      {feedback.priorities.length > 0 && (
        <Block title="Practise this first">
          <Bullets items={feedback.priorities} />
        </Block>
      )}
      <Block title="Your answers">
        <ol className="divide-y divide-border">
          {feedback.answers.map((item) => {
            const [label, variant] = RATINGS[item.rating];
            return (
              <li key={item.number} className="space-y-3 py-5 first:pt-0 last:pb-0">
                <p className="flex flex-wrap items-center gap-2">
                  <Badge variant={variant}>{label}</Badge>
                  <span className="min-w-0 font-medium wrap-anywhere">{item.question}</span>
                </p>
                <Quote source="Your answer">{item.answer}</Quote>
                {item.good.length > 0 && (
                  <div>
                    <p className="font-medium">What works</p>
                    <Bullets items={item.good} />
                  </div>
                )}
                {item.improve.length > 0 && (
                  <div>
                    <p className="font-medium">What to improve</p>
                    <Bullets items={item.improve} />
                  </div>
                )}
                {item.quote && <Quote source="About this part">{item.quote}</Quote>}
                {item.missing.length > 0 && (
                  <p>Missing from the story: {item.missing.join(", ")}.</p>
                )}
                {item.not_in_profile.length > 0 && (
                  <p className="max-w-prose wrap-anywhere">
                    Not in your profile: {item.not_in_profile.join(", ")}. Only say it if it is
                    true.
                  </p>
                )}
                <p className="max-w-prose wrap-anywhere">
                  <span className="font-medium">They may ask next: </span>
                  {item.follow_up}
                </p>
              </li>
            );
          })}
        </ol>
      </Block>
    </div>
  );
}
