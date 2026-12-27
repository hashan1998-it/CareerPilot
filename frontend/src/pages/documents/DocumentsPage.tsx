import { Link } from "react-router";
import { getDocuments } from "../../api";
import { EmptyState, Loaded, PageHeader } from "../../components/page";
import { useLoad } from "../../useLoad";
import { describe, KINDS } from "./format";

export function DocumentsPage() {
  const [state, retry] = useLoad(getDocuments);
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
                <li key={document.id} className="space-y-1 p-4 text-sm">
                  <Link
                    to={`/documents/${document.id}`}
                    className="font-medium wrap-anywhere underline-offset-4 hover:underline"
                  >
                    {KINDS[document.kind]} for {document.job_title}
                  </Link>
                  <p className="wrap-anywhere">{document.company ?? "Company not stated"}</p>
                  <p className="text-muted-foreground">{describe(document)}</p>
                </li>
              ))}
            </ul>
          )
        }
      </Loaded>
    </>
  );
}
