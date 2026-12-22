import { describe, expect, it } from "vitest";

import {
  EMPTY_FACT_FORM,
  factFieldForLocation,
  toAddFactRequest,
  validateFactForm,
} from "./factForm";

describe("validateFactForm", () => {
  it("requires the fields of the selected kind only", () => {
    expect(validateFactForm({ ...EMPTY_FACT_FORM, kind: "education" })).toEqual({
      educationInstitution: "Institution is required.",
      educationQualification: "Qualification is required.",
    });
  });

  it("rejects an end month before the start month", () => {
    const errors = validateFactForm({
      ...EMPTY_FACT_FORM,
      kind: "work_experience",
      workTitle: "Analyst",
      workOrganization: "Example Org",
      workStart: "2024-03",
      workEnd: "2024-02",
    });

    expect(errors).toEqual({ workEnd: "End must not be before start." });
  });

  it.each(["e", "spa1", "es-ES"])("rejects the language code %s", (code) => {
    expect(
      validateFactForm({ ...EMPTY_FACT_FORM, kind: "language", languageCode: code }),
    ).toHaveProperty("languageCode");
  });

  it.each(["ftp://example.org", "example.org", "https://"])("rejects the URL %s", (url) => {
    expect(
      validateFactForm({ ...EMPTY_FACT_FORM, kind: "link", linkLabel: "Site", linkUrl: url }),
    ).toHaveProperty("linkUrl");
  });
});

describe("toAddFactRequest", () => {
  it("trims text and sends blank optional fields as null", () => {
    expect(
      toAddFactRequest({
        ...EMPTY_FACT_FORM,
        kind: "education",
        educationInstitution: " Example University ",
        educationQualification: "BSc",
        educationFieldOfStudy: "  ",
        educationStart: "2015-09",
      }),
    ).toEqual({
      details: {
        kind: "education",
        institution: "Example University",
        qualification: "BSc",
        field_of_study: null,
        start: "2015-09",
        end: null,
      },
      provenance: { source: "user_entered" },
    });
  });
});

describe("factFieldForLocation", () => {
  it.each([
    [["body", "details", "skill", "name"], "skillName"],
    [["body", "details", "work_experience", "start"], "workStart"],
    [["body", "provenance", "document_import", "reference"], "reference"],
    [["body", "details", "work_experience"], null],
    [["body", "details"], null],
  ])("maps %j to %s", (location, field) => {
    expect(factFieldForLocation(location)).toBe(field);
  });
});
