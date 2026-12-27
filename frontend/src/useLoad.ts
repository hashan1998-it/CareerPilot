import { useCallback, useEffect, useRef, useState } from "react";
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
  const shown = useRef<unknown>(null); // The `load` whose data is on the screen.

  useEffect(() => {
    const controller = new AbortController();
    let timer: number | undefined;
    // Loading the same thing again keeps the old data until the new arrives.
    if (shown.current !== load) setState({ status: "loading" });
    const run = () =>
      load(controller.signal).then(
        (data) => {
          if (controller.signal.aborted) return;
          shown.current = load;
          setState({ status: "ready", data });
          if (unfinished?.(data)) timer = window.setTimeout(run, REFRESH_MS);
        },
        (error: unknown) => {
          if (controller.signal.aborted) return;
          shown.current = null;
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
