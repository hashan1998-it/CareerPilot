import { useCallback, useEffect, useState } from "react";
import { ApiError } from "./api";

export type Load<T> =
  | { status: "loading" }
  | { status: "error"; message: string }
  | { status: "ready"; data: T };

const REFRESH_MS = 2000;

/**
 * Loads data when a component appears. While `unfinished` says so, the data is loaded again every
 * two seconds without showing the loading state. Both must be stable functions.
 */
export function useLoad<T>(
  load: (signal: AbortSignal) => Promise<T>,
  unfinished?: (data: T) => boolean,
) {
  const [state, setState] = useState<Load<T>>({ status: "loading" });
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    let timer: number | undefined;
    setState({ status: "loading" });
    const run = () =>
      load(controller.signal).then(
        (data) => {
          if (controller.signal.aborted) return;
          setState({ status: "ready", data });
          if (unfinished?.(data)) timer = window.setTimeout(run, REFRESH_MS);
        },
        (error: unknown) => {
          if (controller.signal.aborted) return;
          const message = error instanceof ApiError ? error.message : "Something went wrong.";
          setState({ status: "error", message });
        },
      );
    void run();
    return () => {
      controller.abort();
      window.clearTimeout(timer);
    };
  }, [load, unfinished, attempt]);

  const retry = useCallback(() => setAttempt((n) => n + 1), []);
  return [state, retry] as const;
}
