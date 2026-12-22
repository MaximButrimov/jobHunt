/**
 * Form state for adding a fact, kept separate from the API request shape.
 * Every input is a string while editing; `toAddFactRequest` builds the typed
 * request, trimming text and sending blank optional fields as `null`.
 */

import type {
  AddFactRequest,
  FactDetails,
  FactKind,
  LanguageProficiency,
  SkillProficiency,
} from "../../lib/api/candidateProfile";
import type { FieldErrors } from "./formErrors";

export interface FactFormState {
  kind: FactKind;
  skillName: string;
  skillProficiency: SkillProficiency | "";
  workTitle: string;
  workOrganization: string;
  workStart: string;
  workEnd: string;
  workDescription: string;
  educationInstitution: string;
  educationQualification: string;
  educationFieldOfStudy: string;
  educationStart: string;
  educationEnd: string;
  languageCode: string;
  languageProficiency: LanguageProficiency;
  linkLabel: string;
  linkUrl: string;
  source: "user_entered" | "document_import";
  reference: string;
}

export type FactFormField = Exclude<keyof FactFormState, "kind" | "source">;

export const EMPTY_FACT_FORM: FactFormState = {
  kind: "skill",
  skillName: "",
  skillProficiency: "",
  workTitle: "",
  workOrganization: "",
  workStart: "",
  workEnd: "",
  workDescription: "",
  educationInstitution: "",
  educationQualification: "",
  educationFieldOfStudy: "",
  educationStart: "",
  educationEnd: "",
  languageCode: "",
  languageProficiency: "B2",
  linkLabel: "",
  linkUrl: "",
  source: "user_entered",
  reference: "",
};

/** Limits enforced by the backend domain; mirrored for immediate feedback. */
export const MAX_LENGTH = {
  shortText: 200,
  description: 2000,
  url: 2048,
  reference: 200,
} as const;

/** Form fields per API detail field, by fact kind, for mapping server errors. */
const FORM_FIELDS: Record<FactKind, Record<string, FactFormField>> = {
  skill: { name: "skillName", proficiency: "skillProficiency" },
  work_experience: {
    title: "workTitle",
    organization: "workOrganization",
    start: "workStart",
    end: "workEnd",
    description: "workDescription",
  },
  education: {
    institution: "educationInstitution",
    qualification: "educationQualification",
    field_of_study: "educationFieldOfStudy",
    start: "educationStart",
    end: "educationEnd",
  },
  language: { code: "languageCode", proficiency: "languageProficiency" },
  link: { label: "linkLabel", url: "linkUrl" },
};

function isFactKind(value: string | number | undefined): value is FactKind {
  return typeof value === "string" && value in FORM_FIELDS;
}

/**
 * Map a backend validation location, such as
 * `["body", "details", "work_experience", "start"]`, to a form field.
 * Locations naming no single field, such as a rule spanning start and end,
 * map to `null`.
 */
export function factFieldForLocation(location: readonly (string | number)[]): FactFormField | null {
  const [, section, tag, field] = location;
  if (section === "provenance" && field === "reference") return "reference";
  if (section !== "details" || !isFactKind(tag) || typeof field !== "string") return null;
  return FORM_FIELDS[tag][field] ?? null;
}

const LANGUAGE_CODE = /^[a-z]{2,3}$/;
const WEB_URL = /^https?:\/\/[^\s/?#]+/i;

function required(value: string, label: string): string | null {
  return value.trim() === "" ? `${label} is required.` : null;
}

function periodError(start: string, end: string): string | null {
  // `YYYY-MM` strings compare in calendar order.
  return start !== "" && end !== "" && end < start ? "End must not be before start." : null;
}

/** Check what the browser can check before sending; the backend checks everything. */
export function validateFactForm(state: FactFormState): FieldErrors<FactFormField> {
  const candidates: [FactFormField, string | null][] = [];
  switch (state.kind) {
    case "skill":
      candidates.push(["skillName", required(state.skillName, "Skill")]);
      break;
    case "work_experience":
      candidates.push(
        ["workTitle", required(state.workTitle, "Job title")],
        ["workOrganization", required(state.workOrganization, "Organization")],
        ["workStart", required(state.workStart, "Start month")],
        ["workEnd", periodError(state.workStart, state.workEnd)],
      );
      break;
    case "education":
      candidates.push(
        ["educationInstitution", required(state.educationInstitution, "Institution")],
        ["educationQualification", required(state.educationQualification, "Qualification")],
        ["educationEnd", periodError(state.educationStart, state.educationEnd)],
      );
      break;
    case "language":
      candidates.push([
        "languageCode",
        LANGUAGE_CODE.test(state.languageCode.trim().toLowerCase())
          ? null
          : "Enter a 2- or 3-letter language code, such as es or en.",
      ]);
      break;
    case "link":
      candidates.push(
        ["linkLabel", required(state.linkLabel, "Label")],
        [
          "linkUrl",
          WEB_URL.test(state.linkUrl.trim()) ? null : "Enter a web address starting with https://.",
        ],
      );
      break;
  }
  if (state.source === "document_import") {
    candidates.push(["reference", required(state.reference, "Source document")]);
  }

  const errors: FieldErrors<FactFormField> = {};
  for (const [field, message] of candidates) {
    if (message !== null) errors[field] = message;
  }
  return errors;
}

function optional(value: string): string | null {
  const trimmed = value.trim();
  return trimmed === "" ? null : trimmed;
}

function toDetails(state: FactFormState): FactDetails {
  switch (state.kind) {
    case "skill":
      return {
        kind: "skill",
        name: state.skillName.trim(),
        proficiency: state.skillProficiency === "" ? null : state.skillProficiency,
      };
    case "work_experience":
      return {
        kind: "work_experience",
        title: state.workTitle.trim(),
        organization: state.workOrganization.trim(),
        start: state.workStart,
        end: optional(state.workEnd),
        description: optional(state.workDescription),
      };
    case "education":
      return {
        kind: "education",
        institution: state.educationInstitution.trim(),
        qualification: state.educationQualification.trim(),
        field_of_study: optional(state.educationFieldOfStudy),
        start: optional(state.educationStart),
        end: optional(state.educationEnd),
      };
    case "language":
      return {
        kind: "language",
        code: state.languageCode.trim().toLowerCase(),
        proficiency: state.languageProficiency,
      };
    case "link":
      return { kind: "link", label: state.linkLabel.trim(), url: state.linkUrl.trim() };
  }
}

export function toAddFactRequest(state: FactFormState): AddFactRequest {
  return {
    details: toDetails(state),
    provenance:
      state.source === "document_import"
        ? { source: "document_import", reference: state.reference.trim() }
        : { source: "user_entered" },
  };
}
