import { useCallback, useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import { ApiError, cancelTask, getTask, type Task } from "../api";
import { Badge } from "./ui/badge";
import { Button } from "./ui/button";

const POLL_MS = 1000;
const LABELS: Record<Task["status"], [string, "secondary" | "outline" | "destructive"]> = {
  queued: ["Waiting", "secondary"],
  running: ["Running", "secondary"],
  completed: ["Completed", "secondary"],
  cancelled: ["Cancelled", "outline"],
  failed: ["Failed", "destructive"],
};

export const isActive = (task: Task) => task.status === "queued" || task.status === "running";

/** Follows a task until it ends. Returns the newest known state of it. */
export function useTask(initial: Task | null, onEnded?: (task: Task) => void) {
  const [task, setTask] = useState(initial);
  const ended = useRef(onEnded);
  ended.current = onEnded;
  const id = task && isActive(task) ? task.id : null;

  useEffect(() => {
    if (id === null) return;
    const controller = new AbortController();
    let timer: number | undefined;
    async function look() {
      try {
        const next = await getTask(id!, controller.signal);
        if (controller.signal.aborted) return;
        setTask(next);
        if (!isActive(next)) {
          ended.current?.(next);
          return;
        }
      } catch {
        if (controller.signal.aborted) return; // Otherwise keep trying: the task may go on.
      }
      timer = window.setTimeout(look, POLL_MS);
    }
    timer = window.setTimeout(look, POLL_MS / 4); // Many tasks end quickly.
    return () => {
      controller.abort();
      window.clearTimeout(timer);
    };
  }, [id]);

  return [task, setTask] as const;
}

/** The state of a task in words, with a way to stop it. */
export function TaskStatus({ task }: { task: Task }) {
  const [stopping, setStopping] = useState(false);
  const [label, variant] = LABELS[task.status];
  const time = task.ended_at ?? task.started_at ?? task.created_at;

  const stop = useCallback(async () => {
    setStopping(true);
    try {
      await cancelTask(task.id);
    } catch (error) {
      setStopping(false);
      toast(error instanceof ApiError ? error.message : "Something went wrong.");
    }
  }, [task.id]);

  return (
    <div className="space-y-2 text-sm">
      <div role="status" className="flex flex-wrap items-center gap-3">
        <Badge variant={variant}>{stopping && isActive(task) ? "Stopping" : label}</Badge>
        <span className="text-muted-foreground">{new Date(time).toLocaleString()}</span>
        {task.error && <p className="w-full">{task.error}</p>}
      </div>
      {isActive(task) && (
        <Button variant="outline" size="sm" disabled={stopping} onClick={() => void stop()}>
          Cancel
        </Button>
      )}
    </div>
  );
}
