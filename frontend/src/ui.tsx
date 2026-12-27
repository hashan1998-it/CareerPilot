import {
  type ButtonHTMLAttributes,
  createContext,
  type ReactNode,
  useCallback,
  useContext,
  useEffect,
  useId,
  useState,
} from "react";
import type { Load } from "./useLoad";

export function Button({
  variant = "primary",
  className = "",
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: "primary" | "secondary" }) {
  const look =
    variant === "primary"
      ? "bg-accent text-on-accent hover:bg-accent-strong"
      : "border border-control text-ink hover:bg-hover";
  return (
    <button
      type="button"
      className={`rounded-lg px-4 py-2 text-sm font-medium disabled:cursor-not-allowed disabled:opacity-60 ${look} ${className}`}
      {...props}
    />
  );
}

export function PageHeader({ title, description }: { title: string; description?: string }) {
  useEffect(() => {
    document.title = `${title} | CareerPilot AI`;
  }, [title]);
  return (
    <header className="mb-6">
      <h1 id="page-title" tabIndex={-1} className="text-2xl font-semibold">
        {title}
      </h1>
      {description && <p className="mt-1 text-muted">{description}</p>}
    </header>
  );
}

export function Card({ title, children }: { title: string; children: ReactNode }) {
  const id = useId();
  return (
    <section aria-labelledby={id} className="rounded-lg border border-line bg-surface p-6">
      <h2 id={id} className="mb-4 font-semibold">
        {title}
      </h2>
      {children}
    </section>
  );
}

export function EmptyState({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="rounded-lg border border-dashed border-control px-6 py-10 text-center">
      <p className="font-medium">{title}</p>
      {children && <div className="mt-1 text-sm text-muted">{children}</div>}
    </div>
  );
}

/** Shows the loading and error states, and the content once it is ready. */
export function Loaded<T>({
  state,
  retry,
  children,
}: {
  state: Load<T>;
  retry: () => void;
  children: (data: T) => ReactNode;
}) {
  if (state.status === "loading") {
    return (
      <p role="status" className="text-muted">
        Loading…
      </p>
    );
  }
  if (state.status === "error") {
    return (
      <div className="rounded-lg border border-bad p-4">
        <p role="alert">{state.message}</p>
        <Button variant="secondary" className="mt-3" onClick={retry}>
          Try again
        </Button>
      </div>
    );
  }
  return children(state.data);
}

const ToastContext = createContext<(message: string) => void>(() => {});
export const useToast = () => useContext(ToastContext);

/** Short confirmations only. Show errors next to the control that caused them. */
export function ToastProvider({ children }: { children: ReactNode }) {
  const [toast, setToast] = useState<{ message: string } | null>(null);
  const show = useCallback((message: string) => setToast({ message }), []);
  useEffect(() => {
    if (!toast) return;
    const timer = setTimeout(() => setToast(null), 5000);
    return () => clearTimeout(timer);
  }, [toast]);
  return (
    <ToastContext value={show}>
      {children}
      <div
        role="status"
        aria-label="Notifications"
        className="pointer-events-none fixed inset-x-4 bottom-4 flex justify-center"
      >
        {toast && (
          <p className="rounded-lg bg-ink px-4 py-2 text-sm text-canvas shadow-lg">
            {toast.message}
          </p>
        )}
      </div>
    </ToastContext>
  );
}
