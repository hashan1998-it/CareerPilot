import { type ReactNode, useEffect, useId } from "react";
import type { Load } from "../useLoad";
import { Alert, AlertDescription } from "./ui/alert";
import { Button } from "./ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "./ui/card";
import { Empty, EmptyDescription, EmptyHeader, EmptyTitle } from "./ui/empty";

/** Page-level pieces built from the shadcn components in ./ui. */

export function PageHeader({ title, description }: { title: string; description?: string }) {
  useEffect(() => {
    document.title = `${title} | CareerPilot AI`;
  }, [title]);
  return (
    <header className="mb-6">
      <h1 id="page-title" tabIndex={-1} className="text-2xl font-semibold">
        {title}
      </h1>
      {description && <p className="mt-1 text-muted-foreground">{description}</p>}
    </header>
  );
}

export function Section({ title, children }: { title: string; children: ReactNode }) {
  const id = useId();
  return (
    <Card role="region" aria-labelledby={id}>
      <CardHeader>
        <CardTitle>
          <h2 id={id}>{title}</h2>
        </CardTitle>
      </CardHeader>
      <CardContent>{children}</CardContent>
    </Card>
  );
}

export function EmptyState({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <Empty className="border border-input">
      <EmptyHeader>
        <EmptyTitle>{title}</EmptyTitle>
        {children && <EmptyDescription>{children}</EmptyDescription>}
      </EmptyHeader>
    </Empty>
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
      <p role="status" className="text-muted-foreground">
        Loading…
      </p>
    );
  }
  if (state.status === "error") {
    return (
      <>
        <Alert variant="destructive">
          <AlertDescription>{state.message}</AlertDescription>
        </Alert>
        <Button variant="outline" className="mt-3" onClick={retry}>
          Try again
        </Button>
      </>
    );
  }
  return children(state.data);
}
