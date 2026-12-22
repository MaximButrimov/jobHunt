import { useState, type ReactNode } from "react";

import {
  addCandidateFact,
  LANGUAGE_PROFICIENCIES,
  SKILL_PROFICIENCIES,
  type CandidateFact,
  type FactKind,
  type LanguageProficiency,
  type SkillProficiency,
} from "../../lib/api/candidateProfile";
import {
  EMPTY_FACT_FORM,
  factFieldForLocation,
  MAX_LENGTH,
  toAddFactRequest,
  validateFactForm,
  type FactFormField,
  type FactFormState,
} from "./factForm";
import {
  FACT_KIND_LABELS,
  LANGUAGE_PROFICIENCY_LABELS,
  SKILL_PROFICIENCY_LABELS,
} from "./factPresentation";
import { Field } from "./Field";
import { hasErrors, NO_ERRORS, toFormErrors, type FormErrors } from "./formErrors";

const FACT_KINDS = Object.keys(FACT_KIND_LABELS) as FactKind[];

interface TextFieldOptions {
  label: string;
  hint?: string;
  type?: "text" | "month" | "url";
  maxLength?: number;
  multiline?: boolean;
}

interface AddFactFormProps {
  onAdded: (fact: CandidateFact) => void;
}

/** Adds a fact of any kind. User-entered facts are verified; imported ones are not. */
export function AddFactForm({ onAdded }: AddFactFormProps) {
  const [form, setForm] = useState<FactFormState>(EMPTY_FACT_FORM);
  const [errors, setErrors] = useState<FormErrors<FactFormField>>(NO_ERRORS);
  const [saving, setSaving] = useState(false);
  const [added, setAdded] = useState(false);

  function update(changes: Partial<FactFormState>) {
    setForm((current) => ({ ...current, ...changes }));
    setAdded(false);
  }

  async function submit() {
    const fieldErrors = validateFactForm(form);
    if (Object.keys(fieldErrors).length > 0) {
      setErrors({ fields: fieldErrors, general: null });
      return;
    }
    setSaving(true);
    setErrors(NO_ERRORS);
    try {
      onAdded(await addCandidateFact(toAddFactRequest(form)));
      // Keep the chosen kind and source for entering several similar facts.
      setForm({ ...EMPTY_FACT_FORM, kind: form.kind, source: form.source });
      setAdded(true);
    } catch (error) {
      setErrors(toFormErrors(error, factFieldForLocation));
    } finally {
      setSaving(false);
    }
  }

  function textField(field: FactFormField, options: TextFieldOptions): ReactNode {
    const { label, hint, type = "text", maxLength = MAX_LENGTH.shortText, multiline } = options;
    const value = form[field];
    const onChange = (next: string) => {
      update({ [field]: next });
    };
    return (
      <Field
        id={`fact-${field}`}
        label={label}
        error={errors.fields[field]}
        {...(hint ? { hint } : {})}
      >
        {(control) =>
          multiline ? (
            <textarea
              {...control}
              rows={3}
              maxLength={maxLength}
              value={value}
              onChange={(event) => {
                onChange(event.target.value);
              }}
            />
          ) : (
            <input
              {...control}
              type={type}
              maxLength={maxLength}
              value={value}
              onChange={(event) => {
                onChange(event.target.value);
              }}
            />
          )
        }
      </Field>
    );
  }

  function detailFields(): ReactNode {
    switch (form.kind) {
      case "skill":
        return (
          <>
            {textField("skillName", { label: "Skill" })}
            <Field
              id="fact-skillProficiency"
              label="Proficiency"
              error={errors.fields.skillProficiency}
            >
              {(control) => (
                <select
                  {...control}
                  value={form.skillProficiency}
                  onChange={(event) => {
                    update({ skillProficiency: event.target.value as SkillProficiency | "" });
                  }}
                >
                  <option value="">Not specified</option>
                  {SKILL_PROFICIENCIES.map((level) => (
                    <option key={level} value={level}>
                      {SKILL_PROFICIENCY_LABELS[level]}
                    </option>
                  ))}
                </select>
              )}
            </Field>
          </>
        );
      case "work_experience":
        return (
          <>
            {textField("workTitle", { label: "Job title" })}
            {textField("workOrganization", { label: "Organization" })}
            {textField("workStart", { label: "Start month", type: "month", hint: "YYYY-MM" })}
            {textField("workEnd", {
              label: "End month",
              type: "month",
              hint: "YYYY-MM. Leave empty for a current position.",
            })}
            {textField("workDescription", {
              label: "Description",
              multiline: true,
              maxLength: MAX_LENGTH.description,
              hint: "Optional.",
            })}
          </>
        );
      case "education":
        return (
          <>
            {textField("educationInstitution", { label: "Institution" })}
            {textField("educationQualification", { label: "Qualification" })}
            {textField("educationFieldOfStudy", { label: "Field of study", hint: "Optional." })}
            {textField("educationStart", {
              label: "Start month",
              type: "month",
              hint: "Optional. YYYY-MM",
            })}
            {textField("educationEnd", {
              label: "End month",
              type: "month",
              hint: "Optional. YYYY-MM",
            })}
          </>
        );
      case "language":
        return (
          <>
            {textField("languageCode", {
              label: "Language code",
              maxLength: 3,
              hint: "ISO 639 code, such as es or en.",
            })}
            <Field
              id="fact-languageProficiency"
              label="Proficiency"
              error={errors.fields.languageProficiency}
            >
              {(control) => (
                <select
                  {...control}
                  value={form.languageProficiency}
                  onChange={(event) => {
                    update({ languageProficiency: event.target.value as LanguageProficiency });
                  }}
                >
                  {LANGUAGE_PROFICIENCIES.map((level) => (
                    <option key={level} value={level}>
                      {LANGUAGE_PROFICIENCY_LABELS[level]}
                    </option>
                  ))}
                </select>
              )}
            </Field>
          </>
        );
      case "link":
        return (
          <>
            {textField("linkLabel", { label: "Label" })}
            {textField("linkUrl", {
              label: "Web address",
              type: "url",
              maxLength: MAX_LENGTH.url,
              hint: "Stored only; the app never opens it.",
            })}
          </>
        );
    }
  }

  return (
    <section aria-labelledby="add-fact-heading" className="panel">
      <h2 id="add-fact-heading">Add a fact</h2>
      <form
        noValidate
        onSubmit={(event) => {
          event.preventDefault();
          void submit();
        }}
      >
        <Field id="fact-kind" label="Kind">
          {(control) => (
            <select
              {...control}
              value={form.kind}
              onChange={(event) => {
                update({ kind: event.target.value as FactKind });
                setErrors(NO_ERRORS);
              }}
            >
              {FACT_KINDS.map((kind) => (
                <option key={kind} value={kind}>
                  {FACT_KIND_LABELS[kind]}
                </option>
              ))}
            </select>
          )}
        </Field>
        {detailFields()}
        <fieldset>
          <legend>Source</legend>
          <label>
            <input
              type="radio"
              name="fact-source"
              checked={form.source === "user_entered"}
              onChange={() => {
                update({ source: "user_entered" });
              }}
            />{" "}
            I entered this myself (verified)
          </label>
          <label>
            <input
              type="radio"
              name="fact-source"
              checked={form.source === "document_import"}
              onChange={() => {
                update({ source: "document_import" });
              }}
            />{" "}
            Taken from a document (needs verifying)
          </label>
        </fieldset>
        {form.source === "document_import" &&
          textField("reference", {
            label: "Source document",
            maxLength: MAX_LENGTH.reference,
            hint: "The document's name, such as cv.pdf. Its content is not stored.",
          })}
        {hasErrors(errors) && (
          <p role="alert" className="form__error">
            {errors.general ?? "Fix the highlighted fields."}
          </p>
        )}
        <div className="actions">
          <button type="submit" disabled={saving}>
            {saving ? "Adding…" : "Add fact"}
          </button>
        </div>
        {added && <p role="status">Fact added.</p>}
      </form>
    </section>
  );
}
