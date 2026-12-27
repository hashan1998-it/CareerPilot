import { useCallback, useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import { ApiError, type MockInterview, saveAnswers } from "../../api";

const PAUSE_MS = 800;
export const MAX_ANSWER = 3000; // As in careerpilot/ai/interviews.py.

// One after the other, so that an older text never replaces a newer one.
let queue: Promise<unknown> = Promise.resolve();
/** Wait for this before reading, or the page could show answers from before the last change. */
export const answersSaved = () => queue;

/** Saves the answers a moment after typing stops, and when the page is left. */
export function useAnswers(mock: MockInterview) {
  const [answers, setAnswers] = useState(() => mock.items.map((item) => item.answer));
  const [state, setState] = useState<"saved" | "changed" | "failed">("saved");
  const [problem, setProblem] = useState("");
  const latest = useRef(answers);
  const stored = useRef(answers);
  const timer = useRef<number | undefined>(undefined);
  const gone = useRef(false);
  const { id } = mock;

  /** Says whether everything is saved now. */
  const save = useCallback(() => {
    window.clearTimeout(timer.current);
    const result = queue.then(async () => {
      const sending = latest.current;
      if (sending === stored.current) return true;
      try {
        const long = sending.findIndex((answer) => answer.length > MAX_ANSWER);
        if (long >= 0) {
          throw new ApiError(`Answer ${long + 1} is longer than ${MAX_ANSWER} characters.`);
        }
        await saveAnswers(id, sending);
        stored.current = sending;
        if (latest.current === sending) setState("saved");
        return true;
      } catch (error) {
        const text = `Not saved. ${error instanceof ApiError ? error.message : "Something went wrong."}`;
        setState("failed");
        setProblem(text);
        if (gone.current) toast(`Your last answer: ${text}`);
        return false;
      }
    });
    queue = result;
    return result;
  }, [id]);

  useEffect(() => {
    gone.current = false;
    return () => {
      gone.current = true;
      void save();
    };
  }, [save]);

  function change(index: number, text: string) {
    latest.current = latest.current.map((answer, at) => (at === index ? text : answer));
    setAnswers(latest.current);
    setState((now) => (now === "failed" ? now : "changed")); // The problem stays until it is solved.
    window.clearTimeout(timer.current);
    timer.current = window.setTimeout(() => void save(), PAUSE_MS);
  }

  return { answers, change, save, state, problem };
}
