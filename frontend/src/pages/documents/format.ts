import type { DocumentKind, Version } from "../../api";

export const KINDS: Record<DocumentKind, string> = { cv: "CV", cover_letter: "Cover letter" };

const ORIGINS: Record<Version["origin"], string> = {
  profile: "from your profile",
  codex: "drafted by Codex",
  edited: "edited by you",
};

export const describe = (version: Version) =>
  `Version ${version.version}, ${ORIGINS[version.origin]}, ${new Date(version.created_at).toLocaleString()}`;
