import type {
  CandidateFact,
  FactDetails,
  FactKind,
  LanguageProficiency,
  SkillProficiency,
} from "../../lib/api/candidateProfile";

export const FACT_KIND_LABELS: Record<FactKind, string> = {
  skill: "Skill",
  work_experience: "Work experience",
  education: "Education",
  language: "Language",
  link: "Link",
};

export const SKILL_PROFICIENCY_LABELS: Record<SkillProficiency, string> = {
  beginner: "Beginner",
  intermediate: "Intermediate",
  advanced: "Advanced",
  expert: "Expert",
};

export const LANGUAGE_PROFICIENCY_LABELS: Record<LanguageProficiency, string> = {
  A1: "A1",
  A2: "A2",
  B1: "B1",
  B2: "B2",
  C1: "C1",
  C2: "C2",
  native: "Native or bilingual",
};

function period(start: string | null, end: string | null, openEnded: string): string | null {
  if (start === null && end === null) return null;
  return `${start ?? "?"} – ${end ?? openEnded}`;
}

function joined(...parts: (string | null)[]): string {
  return parts.filter((part) => part !== null && part !== "").join(", ");
}

/** A one-line, human-readable description of a fact's details. */
export function describeFact(details: FactDetails): string {
  switch (details.kind) {
    case "skill":
      return details.proficiency === null
        ? details.name
        : `${details.name} (${SKILL_PROFICIENCY_LABELS[details.proficiency]})`;
    case "work_experience":
      return joined(
        `${details.title} at ${details.organization}`,
        period(details.start, details.end, "present"),
      );
    case "education":
      return joined(
        `${details.qualification}, ${details.institution}`,
        details.field_of_study,
        period(details.start, details.end, "?"),
      );
    case "language":
      return `${details.code} (${LANGUAGE_PROFICIENCY_LABELS[details.proficiency]})`;
    case "link":
      return `${details.label}: ${details.url}`;
  }
}

export function describeSource(fact: CandidateFact): string {
  return fact.provenance.source === "document_import"
    ? `Imported from ${fact.provenance.reference}`
    : "Entered by you";
}
