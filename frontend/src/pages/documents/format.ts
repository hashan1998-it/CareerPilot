import type { DocumentKind, DocumentRow, Version } from "../../api";

export const KINDS: Record<DocumentKind, string> = { cv: "CV", cover_letter: "Cover letter" };

const ORIGINS: Record<Version["origin"], string> = {
  profile: "from your profile",
  codex: "drafted by Codex",
  edited: "edited by you",
};

export const describe = (version: Version) =>
  `Version ${version.version}, ${ORIGINS[version.origin]}, ${new Date(version.created_at).toLocaleString()}`;

export const askToDelete = (document: DocumentRow) => ({
  title: `Delete the ${document.kind === "cv" ? "CV" : "cover letter"} for ${document.job_title}?`,
  text: "All its versions will be deleted and cannot be brought back. Your profile and the job stay.",
  confirm: "Delete",
  cancel: "Keep it",
});
