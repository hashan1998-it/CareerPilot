import { useState } from "react";
import { toast } from "sonner";
import {
  ApiError,
  type ApplicationStatus,
  editApplication,
  removeApplication,
  startApplication,
} from "../../api";
import { STATUSES } from "./format";

/** Changes that are saved at once. Problems are shown as a message. */
export function useApplication(reload: () => void) {
  const [busy, setBusy] = useState(false);

  /** Says whether it worked. */
  async function run(action: () => Promise<unknown>, done?: string) {
    if (busy) return false;
    setBusy(true);
    try {
      await action();
      if (done) toast(done);
      return true;
    } catch (error) {
      toast(error instanceof ApiError ? error.message : "Something went wrong.");
      return false;
    } finally {
      reload(); // Also after a problem: the page may be out of date.
      setBusy(false);
    }
  }

  return {
    busy,
    run,
    start: (jobId: number, status: ApplicationStatus) =>
      run(() => startApplication(jobId, status), `Status: ${STATUSES[status]}.`),
    setStatus: (id: number, status: ApplicationStatus) =>
      run(
        () => editApplication(id, { status }),
        `Status: ${STATUSES[status]}.`,
      ),
    remove: (id: number) => run(() => removeApplication(id), "No longer tracked."),
  };
}
export type ApplicationChange = ReturnType<typeof useApplication>;
