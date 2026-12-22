import { ApiError } from "../../lib/api/client";

export type FieldErrors<F extends string> = Partial<Record<F, string>>;

export interface FormErrors<F extends string> {
  fields: FieldErrors<F>;
  /** A problem not tied to one field, such as a network failure. */
  general: string | null;
}

export const NO_ERRORS: FormErrors<never> = { fields: {}, general: null };

/**
 * The backend reports domain rule violations as "Value error, <rule>". Show
 * only the rule, starting with a capital letter. Messages never contain the
 * submitted values.
 */
export function readableMessage(message: string): string {
  const rule = message.replace(/^Value error, /, "");
  return rule.charAt(0).toUpperCase() + rule.slice(1);
}

/**
 * Turn a failed request into form errors. Backend validation errors are
 * attached to the form field their location maps to; anything else becomes a
 * general error.
 */
export function toFormErrors<F extends string>(
  error: unknown,
  fieldForLocation: (location: readonly (string | number)[]) => F | null,
): FormErrors<F> {
  if (!(error instanceof ApiError)) {
    return { fields: {}, general: "Unexpected error. Please try again." };
  }
  if (error.code !== "validation_error" || error.fields.length === 0) {
    return { fields: {}, general: error.message };
  }
  const fields: FieldErrors<F> = {};
  const general: string[] = [];
  for (const fieldError of error.fields) {
    const field = fieldForLocation(fieldError.location);
    const message = readableMessage(fieldError.message);
    if (field === null) {
      general.push(message);
    } else {
      fields[field] ??= message;
    }
  }
  return { fields, general: general.length > 0 ? general.join(" ") : null };
}

export function hasErrors<F extends string>(errors: FormErrors<F>): boolean {
  return errors.general !== null || Object.keys(errors.fields).length > 0;
}
