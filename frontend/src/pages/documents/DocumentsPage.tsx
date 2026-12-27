import { Trash2 } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router";
import { getDocuments, removeDocument } from "../../api";
import { Confirm, type Question } from "../../components/form";
import { EmptyState, Loaded, PageHeader } from "../../components/page";
import { Button } from "../../components/ui/button";
import { useLoad } from "../../useLoad";
import { useApplication } from "../applications/useApplication";
import { askToDelete, describe, KINDS } from "./format";

export function DocumentsPage() {
  const [state, retry] = useLoad(getDocuments);
  const change = useApplication(retry);
  const [question, setQuestion] = useState<Question | null>(null);
  return (
    <>
      <PageHeader title="Documents" description="Your CVs and cover letters, one set for each job." />
      <Loaded state={state} retry={retry}>
        {(documents) =>
          documents.length === 0 ? (
            <EmptyState title="No documents yet">
              Open a <Link to="/jobs">job</Link> and choose its Documents tab to start one.
            </EmptyState>
          ) : (
            <ul className="divide-y divide-border rounded-xl border bg-card">
              {documents.map((document) => (
                <li key={document.id} className="flex items-center gap-3 p-4 text-sm">
                  <div className="min-w-0 flex-1 space-y-1">
                  <Link
                    to={`/documents/${document.id}`}
                    className="font-medium wrap-anywhere underline-offset-4 hover:underline"
                  >
                    {KINDS[document.kind]} for {document.job_title}
                  </Link>
                  <p className="wrap-anywhere">{document.company ?? "Company not stated"}</p>
                  <p className="text-muted-foreground">{describe(document)}</p>
                  </div>
                  <Button
                    variant="ghost"
                    size="icon"
                    aria-busy={change.busy}
                    aria-label={`Delete: ${KINDS[document.kind]} for ${document.job_title}`}
                    onClick={() =>
                      setQuestion({
                        ...askToDelete(document),
                        onConfirm: () =>
                          void change.run(
                            () => removeDocument(document.id, true),
                            `${KINDS[document.kind]} deleted.`,
                          ),
                      })
                    }
                  >
                    <Trash2 aria-hidden />
                  </Button>
                </li>
              ))}
            </ul>
          )
        }
      </Loaded>
      <Confirm question={question} close={() => setQuestion(null)} />
    </>
  );
}
