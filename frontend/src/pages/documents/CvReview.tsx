import { useCallback, useState } from "react";
import { getDocument, type CareerDocument, type Profile, type Term } from "../../api";
import { Loaded, Section } from "../../components/page";
import { useLoad } from "../../useLoad";

type Cv = Extract<CareerDocument, { kind: "cv" }>;
const clean = (text: string) => text.toLowerCase().replaceAll("**", "").replace(/\s+/g, " ").trim();

function evidence(cv: Profile, item: Term) {
  const hidden = cv.hidden_sections ?? [];
  const phrases = [item.term, item.proof ?? ""].map(clean).filter(Boolean);
  const matches = (text: string) => phrases.some(phrase => {
    const escaped = phrase.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
    return new RegExp(`(?:^|[^a-z0-9])${escaped}(?:$|[^a-z0-9])`).test(clean(text));
  });
  if (!hidden.includes("experience") && cv.experience.some(job => matches(job.description)))
    return { label: "Work example", credit: 1 };
  if (!hidden.includes("projects") && cv.projects.some(project => matches(project.description)))
    return { label: "Project example", credit: 0.85 };
  if ((!hidden.includes("education") && cv.education.some(study => matches(study.qualification))) ||
      (!hidden.includes("certifications") && cv.certifications.some(matches)))
    return { label: "Credential", credit: 1 };
  if (/\bai\b/i.test(item.term) && !hidden.includes("skills") &&
      cv.skills.some(skill => /codex|claude|copilot|chatgpt/i.test(skill)))
    return { label: "AI tools listed · describe a task and how you checked the result", credit: 0.25 };
  if (item.in_cv || item.proof) return { label: "Mention only", credit: 0.35 };
  return { label: "No evidence found", credit: 0 };
}

function advice(cv: Profile) {
  const tips: string[] = [];
  const visible = (key: NonNullable<Profile["hidden_sections"]>[number]) => !cv.hidden_sections?.includes(key);
  if (!cv.headline || cv.headline.length > 75) tips.push("Headline — use your title and two relevant strengths.");
  if (visible("summary") && cv.summary) {
    if (cv.summary.split(/\s+/).length > 65) tips.push("Summary — shorten the opening to the strongest evidence.");
    const summary = clean(cv.summary);
    if ([...cv.experience, ...cv.projects].some(entry => entry.description.split("\n").some(line => {
      const phrase = clean(line).replace(/^•\s*/, "").replace(/\.$/, "");
      return phrase.length > 35 && summary.includes(phrase);
    }))) tips.push("Summary — a bullet is repeated. Summarize the outcome in the opening.");
  }
  if (visible("experience")) for (const job of cv.experience) {
    if (!/\d/.test(job.description)) tips.push(`${job.company || job.title} — can you verify scale, frequency or a result?`);
  }
  if (visible("projects")) for (const project of cv.projects) {
    if (project.description.trim().split("\n").length < 2)
      tips.push(`${project.name} — explain who uses it and separate your contribution from its purpose.`);
  }
  if (visible("skills") && cv.skills.length > 24) tips.push("Skills — check whether every listed tool helps this application.");
  if (visible("achievements") && visible("education") && cv.education.length && cv.achievements.length === 1 && !cv.academic_awards)
    tips.push("Education — if your achievement is academic, group it with the degree in section settings.");
  return tips;
}

function sections(cv: Profile): Record<string, string> {
  return {
    Headline: cv.headline,
    Summary: cv.summary,
    Experience: cv.experience.map(job => [job.title, job.company, job.start, job.current ? "Present" : job.end, job.description].join(" ")).join("\n"),
    Projects: cv.projects.map(project => [project.name, project.technologies, project.description].join(" ")).join("\n"),
    Skills: cv.skills.join(", "),
    Education: cv.education.map(study => [study.qualification, study.institution, study.grade, study.score, study.details].join(" ")).join("\n"),
    Languages: cv.languages.join(", "),
    Certifications: cv.certifications.join(", "),
    Achievements: cv.achievements.map(item => item.text).join("\n"),
    Layout: [cv.cv_theme, cv.section_order?.join(" → ") || cv.first_section, cv.hidden_sections?.length ? "Hidden " + cv.hidden_sections.join(", ") : "", cv.academic_awards ? "Academic awards" : "", cv.show_photo ? "Photo enabled" : ""].filter(Boolean).join(" · "),
  };
}

function Comparison({ id, current }: { id: string; current: Profile }) {
  const load = useCallback((signal: AbortSignal) => getDocument(id, signal), [id]);
  const [state, retry] = useLoad(load);
  return <Loaded state={state} retry={retry}>{older => {
    if (older.kind !== "cv") return null;
    const previous = sections(older.content);
    const changes = Object.entries(sections(current)).filter(([key, value]) => previous[key] !== value);
    return changes.length ? changes.map(([key, value]) => (
      <div key={key} className="mt-3 whitespace-pre-wrap break-words border-t pt-2">
        <strong>{key}</strong>
        <p className="text-muted-foreground">Compared version · {previous[key] || "Empty"}</p>
        <p>Current version · {value || "Empty"}</p>
      </div>
    )) : <p>No differences in the compared sections.</p>;
  }}</Loaded>;
}

export function CvReview({ document }: { document: Cv }) {
  const [compare, setCompare] = useState("");
  const tips = advice(document.content);
  const terms = (document.changes?.terms ?? []).map(item => ({
    ...item, ...evidence(document.content, item),
    weight: item.priority === "required" ? 3 : item.priority === "preferred" ? 1 : 2,
  }));
  const total = terms.reduce((sum, term) => sum + term.weight, 0);
  const earned = terms.reduce((sum, term) => sum + term.weight * term.credit, 0);
  return <Section title="CV review">
    <div className="space-y-3 text-sm">
      {total > 0 && <details>
        <summary className="cursor-pointer font-medium">Evidence estimate · {Math.round(100 * earned / total)}%</summary>
        <p className="my-2 text-muted-foreground">Required terms count three times, core and unclassified twice, preferred once. Work and credentials earn full credit, projects 85%, mentions 35%, related AI tools 25%. This local estimate checks wording and can miss context.</p>
        {terms.map(item => <div className="flex flex-wrap justify-between gap-2 border-t py-2" key={item.term}>
          <span>{item.term} · {item.priority ?? "unclassified"}</span>
          <span className="text-muted-foreground">{item.label}</span>
        </div>)}
      </details>}
      {tips.length > 0 && <ul className="list-disc space-y-1 pl-5">{tips.map((tip, index) => <li key={index}>{tip}</li>)}</ul>}
      {!tips.length && !total && <p>Check dates, qualifications and the wording of each claim before sending.</p>}
      {document.versions.length > 1 && <label className="block">Compare saved sections
        <select className="ml-2 rounded-md border bg-background p-2" value={compare} onChange={event => setCompare(event.target.value)}>
          <option value="">Choose version</option>
          {document.versions.filter(version => version.id !== document.id).map(version =>
            <option key={version.id} value={version.id}>Version {version.version}</option>)}
        </select>
      </label>}
      {compare && <Comparison key={compare} id={compare} current={document.content} />}
    </div>
  </Section>;
}
