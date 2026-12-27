import { useCallback, useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import { ApiError, checkSources, getSources, type JobSource } from "./api";
import type { Load } from "./useLoad";

const POLL_MS = 2000;

/** The job sources, refreshed while any of them is being checked. */
export function useSources(onFinished?: () => void) {
  const [state, setState] = useState<Load<JobSource[]>>({ status: "loading" });
  const [refresh, setRefresh] = useState(0);
  const wasBusy = useRef(false);
  const finished = useRef(onFinished);
  finished.current = onFinished;

  const busy =
    state.status === "ready" && state.data.some((source) => source.activity !== "idle");

  useEffect(() => {
    const controller = new AbortController();
    let timer: number | undefined;
    async function load() {
      try {
        const data = await getSources(controller.signal);
        if (controller.signal.aborted) return;
        setState({ status: "ready", data });
        const active = data.some((source) => source.activity !== "idle");
        if (wasBusy.current && !active) finished.current?.();
        wasBusy.current = active;
        if (active) timer = window.setTimeout(load, POLL_MS);
      } catch (error) {
        if (controller.signal.aborted) return;
        const message = error instanceof ApiError ? error.message : "Something went wrong.";
        setState({ status: "error", message });
      }
    }
    void load();
    return () => {
      controller.abort();
      window.clearTimeout(timer);
    };
  }, [refresh]);

  const reload = useCallback(() => setRefresh((n) => n + 1), []);

  const check = useCallback(async () => {
    try {
      const { started, recent } = await checkSources();
      if (started.length > 0) {
        wasBusy.current = true; // Even a check that ends before the next look counts.
        toast("Checking for new jobs.");
        reload();
      } else {
        toast(
          recent.length > 0
            ? "Your sources were checked a few minutes ago. Try again soon."
            : "All job sources are turned off.",
        );
      }
    } catch (error) {
      toast(error instanceof ApiError ? error.message : "Something went wrong.");
    }
  }, [reload]);

  return { state, busy, reload, check };
}
