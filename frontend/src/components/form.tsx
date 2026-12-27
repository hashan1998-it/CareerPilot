import { type ReactNode, useEffect, useId, useRef, useState } from "react";
import { useBlocker } from "react-router";
import { ApiError, type FieldErrors } from "../api";
import { Alert, AlertDescription } from "./ui/alert";
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "./ui/alert-dialog";
import { Button } from "./ui/button";
import { Input } from "./ui/input";
import { Label } from "./ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "./ui/select";
import { Textarea } from "./ui/textarea";

/** Form pieces shared by the profile and the preferences. */

interface TextFieldProps {
  label: string;
  value: string;
  onChange?: (value: string) => void;
  error?: string;
  hint?: string;
  multiline?: boolean;
  required?: boolean;
  disabled?: boolean;
  readOnly?: boolean;
  type?: "text" | "email" | "tel" | "date" | "datetime-local";
  max?: string;
  inputMode?: "numeric";
  autoComplete?: string;
}

export function TextField({
  label,
  value,
  onChange,
  error,
  hint,
  multiline,
  ...input
}: TextFieldProps) {
  const id = useId();
  const describedBy = [hint && `${id}-hint`, error && `${id}-error`].filter(Boolean).join(" ");
  const shared = {
    id,
    value,
    "aria-invalid": error ? true : undefined,
    "aria-describedby": describedBy || undefined,
  };
  return (
    <div>
      <Label htmlFor={id}>
        {label}
        {input.required && <span className="font-normal text-muted-foreground">(required)</span>}
      </Label>
      {hint && (
        <p id={`${id}-hint`} className="mt-1 text-sm text-muted-foreground">
          {hint}
        </p>
      )}
      {multiline ? (
        <Textarea
          {...shared}
          readOnly={input.readOnly}
          className="mt-2"
          onChange={(event) => onChange?.(event.target.value)}
        />
      ) : (
        <Input
          {...shared}
          {...input}
          className="mt-2"
          onChange={(event) => onChange?.(event.target.value)}
        />
      )}
      <FieldError id={`${id}-error`}>{error}</FieldError>
    </div>
  );
}

export function FieldError({ id, children }: { id: string; children?: string }) {
  if (!children) return null;
  return (
    <p id={id} className="mt-1 text-sm text-destructive">
      {children}
    </p>
  );
}

export function Choice<T extends string>({
  id: givenId,
  label,
  value,
  options,
  onChange,
}: {
  id?: string;
  label: ReactNode;
  value: T;
  options: Record<T, string>;
  onChange: (value: T) => void;
}) {
  const ownId = useId();
  const id = givenId ?? ownId;
  return (
    <div>
      <Label htmlFor={id}>{label}</Label>
      <Select value={value} onValueChange={(next) => onChange(next as T)}>
        <SelectTrigger id={id} className="mt-2 w-full">
          <SelectValue />
        </SelectTrigger>
        <SelectContent position="popper">
          {(Object.entries(options) as [T, string][]).map(([key, text]) => (
            <SelectItem key={key} value={key}>
              {text}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
    </div>
  );
}

/** Lists are edited as text with one item per line. */
export const toLines = (items: string[]) => items.join("\n");
export const fromLines = (text: string) =>
  text
    .split("\n")
    .map((line) => line.trim())
    .filter(Boolean);

/** The first problem in a list, naming the item it belongs to. */
export function listError(errors: FieldErrors, key: string, text: string) {
  if (errors[key]) return errors[key];
  const found = Object.keys(errors).find((name) => name.startsWith(`${key}.`));
  if (!found) return undefined;
  const item = fromLines(text)[Number(found.slice(key.length + 1))] ?? "";
  return `${item.length > 40 ? `${item.slice(0, 40)}…` : item}: ${errors[found]}`;
}

export interface Question {
  title: string;
  text: string;
  confirm: string;
  cancel: string;
  onConfirm: () => void;
  onCancel?: () => void;
}

/** Asks before work is lost. */
export function Confirm({ question, close }: { question: Question | null; close: () => void }) {
  const confirmed = useRef(false);
  return (
    <AlertDialog
      open={question !== null}
      onOpenChange={(open) => {
        if (open) return;
        question?.onCancel?.();
        close();
      }}
    >
      <AlertDialogContent
        onOpenAutoFocus={() => {
          confirmed.current = false;
        }}
        onCloseAutoFocus={(event) => {
          // The control that asked may be gone by now, so continue from the page heading.
          if (!confirmed.current) return;
          event.preventDefault();
          document.getElementById("page-title")?.focus();
        }}
      >
        <AlertDialogHeader>
          <AlertDialogTitle>{question?.title}</AlertDialogTitle>
          <AlertDialogDescription>{question?.text}</AlertDialogDescription>
        </AlertDialogHeader>
        <AlertDialogFooter>
          <AlertDialogCancel>{question?.cancel}</AlertDialogCancel>
          <AlertDialogAction
            onClick={(event) => {
              event.preventDefault(); // Otherwise closing would also count as cancelling.
              confirmed.current = true;
              question?.onConfirm();
              close();
            }}
          >
            {question?.confirm}
          </AlertDialogAction>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  );
}

/** For moving on after saving, when the page still counts as changed. */
export const SAVED = { saved: true };

/**
 * Asks before unsaved changes are lost by leaving the page. `closing` is for closing the browser
 * tab, where nothing can be saved anymore.
 */
export function UnsavedGuard({ dirty, closing = dirty }: { dirty: boolean; closing?: boolean }) {
  const blocker = useBlocker(
    ({ currentLocation, nextLocation }) =>
      dirty &&
      currentLocation.pathname !== nextLocation.pathname &&
      !(nextLocation.state as typeof SAVED | null)?.saved,
  );

  // Closing or reloading the browser tab.
  useEffect(() => {
    if (!closing) return;
    const warn = (event: BeforeUnloadEvent) => event.preventDefault();
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [closing]);

  return (
    <Confirm
      question={
        blocker.state === "blocked"
          ? {
              title: "Leave without saving?",
              text: "Your unsaved changes will be lost.",
              confirm: "Leave",
              cancel: "Stay here",
              onConfirm: () => blocker.proceed(),
              onCancel: () => blocker.reset(),
            }
          : null
      }
      close={() => undefined}
    />
  );
}

/** Saving, its errors, and moving to the first field that needs attention. */
export function useSave() {
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [errors, setErrors] = useState<FieldErrors>({});
  const form = useRef<HTMLFormElement>(null);
  const failed = useRef(false);

  useEffect(() => {
    if (!failed.current) return;
    failed.current = false;
    form.current?.querySelector<HTMLElement>("[aria-invalid=true]")?.focus();
  });

  async function save(send: () => Promise<void>) {
    if (saving) return;
    setSaving(true);
    clear();
    try {
      await send();
    } catch (reason) {
      const known = reason instanceof ApiError;
      const fields = known ? reason.fields : {};
      const hasFields = Object.keys(fields).length > 0;
      failed.current = hasFields;
      setErrors(fields);
      setMessage(
        hasFields
          ? "Not saved. Check the highlighted fields."
          : `Not saved. ${known ? reason.message : "Something went wrong."}`,
      );
    } finally {
      setSaving(false);
    }
  }

  function clear() {
    setMessage(null);
    setErrors({});
  }

  return { form, saving, message, errors, save, clear };
}

/** Stays visible at the bottom of a long form. */
export function SaveBar({
  label,
  saving,
  dirty,
  message,
  onDiscard,
  children,
}: {
  label: string;
  saving: boolean;
  dirty: boolean;
  message: string | null;
  onDiscard: () => void;
  children: ReactNode;
}) {
  return (
    <div className="sticky bottom-0 -mx-1 border-t bg-background px-1 py-3">
      {message && (
        <Alert variant="destructive" className="mb-3">
          <AlertDescription>{message}</AlertDescription>
        </Alert>
      )}
      <div className="flex flex-wrap items-center gap-3">
        <Button type="submit" aria-busy={saving}>
          {saving ? "Saving…" : label}
        </Button>
        {dirty && (
          <Button type="button" variant="outline" onClick={onDiscard}>
            Discard changes
          </Button>
        )}
        <p className="text-sm text-muted-foreground">
          {dirty ? "You have unsaved changes." : children}
        </p>
      </div>
    </div>
  );
}
