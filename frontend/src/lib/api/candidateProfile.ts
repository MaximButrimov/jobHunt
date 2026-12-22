/**
 * Candidate-profile API. Types mirror the backend OpenAPI schemas
 * (`CandidateProfileResponse`, `CandidateFactResponse`, `AddFactRequest`,
 * `EditProfileRequest`); every response is checked before use.
 */

import { getJson, isRecord, sendJson } from "./client";

const PROFILE_PATH = "/candidate-profile";
const FACTS_PATH = `${PROFILE_PATH}/facts`;

export const SKILL_PROFICIENCIES = ["beginner", "intermediate", "advanced", "expert"] as const;
export const LANGUAGE_PROFICIENCIES = ["A1", "A2", "B1", "B2", "C1", "C2", "native"] as const;

export type SkillProficiency = (typeof SKILL_PROFICIENCIES)[number];
export type LanguageProficiency = (typeof LANGUAGE_PROFICIENCIES)[number];

export interface CandidateProfile {
  id: string;
  display_name: string;
  headline: string | null;
  created_at: string;
  updated_at: string;
}

export interface SkillDetails {
  kind: "skill";
  name: string;
  proficiency: SkillProficiency | null;
}

export interface WorkExperienceDetails {
  kind: "work_experience";
  title: string;
  organization: string;
  /** `YYYY-MM`. */
  start: string;
  /** `YYYY-MM`; `null` for a current position. */
  end: string | null;
  description: string | null;
}

export interface EducationDetails {
  kind: "education";
  institution: string;
  qualification: string;
  field_of_study: string | null;
  start: string | null;
  end: string | null;
}

export interface LanguageDetails {
  kind: "language";
  code: string;
  proficiency: LanguageProficiency;
}

export interface LinkDetails {
  kind: "link";
  label: string;
  url: string;
}

export type FactDetails =
  SkillDetails | WorkExperienceDetails | EducationDetails | LanguageDetails | LinkDetails;
export type FactKind = FactDetails["kind"];

export type FactProvenance =
  { source: "user_entered" } | { source: "document_import"; reference: string };

export interface CandidateFact {
  id: string;
  details: FactDetails;
  provenance: FactProvenance;
  verification_status: "verified" | "unverified";
  verified_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface AddFactRequest {
  details: FactDetails;
  provenance: FactProvenance;
}

/** Omitted fields are kept; `headline: null` clears the headline. */
export interface EditProfileRequest {
  display_name?: string;
  headline?: string | null;
}

// --- Response guards ----------------------------------------------------------------

function isString(value: unknown): value is string {
  return typeof value === "string";
}

function isOptionalString(value: unknown): value is string | null {
  return value === null || isString(value);
}

function isOneOf<T extends string>(values: readonly T[], value: unknown): value is T {
  return values.some((candidate) => candidate === value);
}

function isCandidateProfile(value: unknown): value is CandidateProfile {
  return (
    isRecord(value) &&
    isString(value.id) &&
    isString(value.display_name) &&
    isOptionalString(value.headline) &&
    isString(value.created_at) &&
    isString(value.updated_at)
  );
}

function isFactDetails(value: unknown): value is FactDetails {
  if (!isRecord(value)) return false;
  switch (value.kind) {
    case "skill":
      return (
        isString(value.name) &&
        (value.proficiency === null || isOneOf(SKILL_PROFICIENCIES, value.proficiency))
      );
    case "work_experience":
      return (
        isString(value.title) &&
        isString(value.organization) &&
        isString(value.start) &&
        isOptionalString(value.end) &&
        isOptionalString(value.description)
      );
    case "education":
      return (
        isString(value.institution) &&
        isString(value.qualification) &&
        isOptionalString(value.field_of_study) &&
        isOptionalString(value.start) &&
        isOptionalString(value.end)
      );
    case "language":
      return isString(value.code) && isOneOf(LANGUAGE_PROFICIENCIES, value.proficiency);
    case "link":
      return isString(value.label) && isString(value.url);
    default:
      return false;
  }
}

function isProvenance(value: unknown): value is FactProvenance {
  if (!isRecord(value)) return false;
  return (
    value.source === "user_entered" ||
    (value.source === "document_import" && isString(value.reference))
  );
}

function isCandidateFact(value: unknown): value is CandidateFact {
  return (
    isRecord(value) &&
    isString(value.id) &&
    isFactDetails(value.details) &&
    isProvenance(value.provenance) &&
    (value.verification_status === "verified" || value.verification_status === "unverified") &&
    isOptionalString(value.verified_at) &&
    isString(value.created_at) &&
    isString(value.updated_at)
  );
}

function isFactList(value: unknown): value is { facts: CandidateFact[] } {
  return isRecord(value) && Array.isArray(value.facts) && value.facts.every(isCandidateFact);
}

// --- Calls --------------------------------------------------------------------------

/** Rejects with an `ApiError` of status 404 when no profile exists yet. */
export function getCandidateProfile(signal?: AbortSignal): Promise<CandidateProfile> {
  return getJson(PROFILE_PATH, isCandidateProfile, signal);
}

/** Creates the profile, or returns the existing one. */
export function createCandidateProfile(): Promise<CandidateProfile> {
  return sendJson("POST", PROFILE_PATH, undefined, isCandidateProfile);
}

export function updateCandidateProfile(changes: EditProfileRequest): Promise<CandidateProfile> {
  return sendJson("PATCH", PROFILE_PATH, changes, isCandidateProfile);
}

/** Facts oldest first. */
export async function listCandidateFacts(signal?: AbortSignal): Promise<CandidateFact[]> {
  return (await getJson(FACTS_PATH, isFactList, signal)).facts;
}

export function addCandidateFact(fact: AddFactRequest): Promise<CandidateFact> {
  return sendJson("POST", FACTS_PATH, fact, isCandidateFact);
}

export function verifyCandidateFact(factId: string): Promise<CandidateFact> {
  return sendJson(
    "POST",
    `${FACTS_PATH}/${encodeURIComponent(factId)}/verify`,
    undefined,
    isCandidateFact,
  );
}
