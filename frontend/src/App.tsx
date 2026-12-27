import { useCallback, useEffect, useState } from "react";
import { getHealth, type Health } from "./api";

type State = { kind: "loading" } | { kind: "offline" } | { kind: "loaded"; health: Health };

export function App() {
  const [state, setState] = useState<State>({ kind: "loading" });

  const check = useCallback(async (signal?: AbortSignal) => {
    setState({ kind: "loading" });
    try {
      const health = await getHealth(signal);
      if (!signal?.aborted) setState({ kind: "loaded", health });
    } catch {
      if (!signal?.aborted) setState({ kind: "offline" });
    }
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    void check(controller.signal);
    return () => controller.abort();
  }, [check]);

  return (
    <main className="min-h-screen bg-white px-6 py-12 font-sans text-slate-900 dark:bg-slate-950 dark:text-slate-100">
      <div className="mx-auto max-w-xl">
        <h1 className="text-2xl font-semibold">CareerPilot AI</h1>
        <section
          aria-labelledby="status-heading"
          className="mt-6 rounded-lg border border-slate-300 p-6 dark:border-slate-700"
        >
          <h2 id="status-heading" className="font-medium">
            App status
          </h2>
          <p role="status" className="mt-2">
            {describe(state)}
          </p>
          {state.kind === "loaded" && (
            <p className="mt-2 text-sm text-slate-600 dark:text-slate-400">
              Version {state.health.version}
            </p>
          )}
          {needsRetry(state) && (
            <button
              type="button"
              onClick={() => void check()}
              className="mt-4 rounded-lg bg-blue-700 px-4 py-2 text-white hover:bg-blue-800 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-blue-600"
            >
              Check again
            </button>
          )}
        </section>
      </div>
    </main>
  );
}

function needsRetry(state: State): boolean {
  return state.kind === "offline" || (state.kind === "loaded" && state.health.status !== "ok");
}

function describe(state: State): string {
  if (state.kind === "loading") return "Checking…";
  if (state.kind === "offline") return "CareerPilot is not responding. Start it again, then retry.";
  return state.health.status === "ok"
    ? "CareerPilot is running and your local database is ready."
    : "CareerPilot is running, but it cannot read your local database.";
}
