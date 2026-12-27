import { useState } from "react";
import { toast } from "sonner";
import {
  ApiError,
  type Backup,
  type Backups,
  cancelRestore,
  createBackup,
  getBackups,
  removeBackup,
  restoreBackup,
} from "../api";
import { Confirm, type Question } from "../components/form";
import { Loaded, Section } from "../components/page";
import { Alert, AlertDescription } from "../components/ui/alert";
import { Button } from "../components/ui/button";
import { useLoad } from "../useLoad";

const REASONS: Record<Backup["reason"], string> = {
  manual: "Made by you",
  update: "Made before an update",
  restore: "Made before a restore",
  damaged: "Copy of a damaged database",
  other: "Added to the folder",
};
const size = (bytes: number) => `${(bytes / 1_000_000).toFixed(1)} MB`;

export function BackupSettings() {
  const [state, retry] = useLoad(getBackups);
  return (
    <Section title="Backups">
      <Loaded state={state} retry={retry}>
        {(data) => <Content initial={data} />}
      </Loaded>
    </Section>
  );
}

function Content({ initial }: { initial: Backups }) {
  const [data, setData] = useState(initial);
  const [busy, setBusy] = useState(false);
  const [question, setQuestion] = useState<Question | null>(null);

  async function run(action: () => Promise<Backups>, done: string) {
    if (busy) return;
    setBusy(true);
    try {
      setData(await action());
      toast(done);
    } catch (error) {
      toast(error instanceof ApiError ? error.message : "Something went wrong.");
    } finally {
      setBusy(false);
    }
  }

  const askRestore = (backup: Backup) =>
    setQuestion({
      title: "Go back to this backup?",
      text: `Everything you saved after ${new Date(backup.created_at).toLocaleString()} will be replaced, including your profile, documents and settings. It happens when you next start CareerPilot, and your present data is backed up first.`,
      confirm: "Restore at next start",
      cancel: "Keep my present data",
      onConfirm: () => void run(() => restoreBackup(backup.name), "Ready to restore."),
    });
  const askRemove = (backup: Backup) =>
    setQuestion({
      title: "Delete this backup?",
      text: "It cannot be brought back. Your present data stays as it is.",
      confirm: "Delete",
      cancel: "Keep it",
      onConfirm: () => void run(() => removeBackup(backup.name), "Backup deleted."),
    });

  return (
    <div className="space-y-4 text-sm">
      {data.restore_pending && (
        <Alert role="note">
          <AlertDescription>
            <p>
              A restore is waiting. Close the CareerPilot window and start CareerPilot again.
              Changes you make before that will not be in your restored data.
            </p>
            <Button
              variant="outline"
              className="mt-2"
              aria-busy={busy}
              onClick={() => void run(cancelRestore, "Restore cancelled.")}
            >
              Cancel the restore
            </Button>
          </AlertDescription>
        </Alert>
      )}
      <p className="max-w-prose text-muted-foreground">
        A backup holds everything in CareerPilot, including your CV and notes. It is not encrypted.
        To be safe if this PC breaks, copy the newest file from this folder to another place you
        trust:
      </p>
      <p className="font-mono text-xs wrap-anywhere">{data.folder}</p>
      <Button aria-busy={busy} onClick={() => void run(createBackup, "Backup made.")}>
        Back up now
      </Button>
      {data.backups.length === 0 ? (
        <p className="text-muted-foreground">There are no backups yet.</p>
      ) : (
        <ul className="divide-y divide-border">
          {data.backups.map((backup) => {
            const when = new Date(backup.created_at).toLocaleString();
            return (
              <li key={backup.name} className="flex flex-wrap items-center gap-3 py-3">
                <div className="min-w-0 flex-1 basis-48">
                  <p className="font-medium">{when}</p>
                  <p className="text-muted-foreground wrap-anywhere">
                    {REASONS[backup.reason]}
                    {backup.reason === "other" && `: ${backup.name}`}, {size(backup.size)}
                  </p>
                </div>
                {backup.reason !== "damaged" && (
                  <Button
                    variant="outline"
                    aria-label={`Restore the backup of ${when}`}
                    aria-busy={busy}
                    onClick={() => askRestore(backup)}
                  >
                    Restore
                  </Button>
                )}
                <Button
                  variant="ghost"
                  className="text-destructive"
                  aria-label={`Delete the backup of ${when}`}
                  aria-busy={busy}
                  onClick={() => askRemove(backup)}
                >
                  Delete
                </Button>
              </li>
            );
          })}
        </ul>
      )}
      <Confirm question={question} close={() => setQuestion(null)} />
    </div>
  );
}
