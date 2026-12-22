import { useState } from "react";

import { updateCandidateProfile, type CandidateProfile } from "../../lib/api/candidateProfile";
import { Field } from "./Field";
import { hasErrors, NO_ERRORS, toFormErrors, type FormErrors } from "./formErrors";

const DISPLAY_NAME_MAX_LENGTH = 100;
const HEADLINE_MAX_LENGTH = 200;

type ProfileField = "displayName" | "headline";

function profileFieldForLocation(location: readonly (string | number)[]): ProfileField | null {
  const field = location[1];
  if (field === "display_name") return "displayName";
  if (field === "headline") return "headline";
  return null;
}

interface ProfileEditorProps {
  profile: CandidateProfile;
  onSaved: (profile: CandidateProfile) => void;
}

/** Shows the display name and headline, and edits them in place. */
export function ProfileEditor({ profile, onSaved }: ProfileEditorProps) {
  const [editing, setEditing] = useState(false);
  const [displayName, setDisplayName] = useState(profile.display_name);
  const [headline, setHeadline] = useState(profile.headline ?? "");
  const [errors, setErrors] = useState<FormErrors<ProfileField>>(NO_ERRORS);
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState(false);

  function startEditing() {
    setDisplayName(profile.display_name);
    setHeadline(profile.headline ?? "");
    setErrors(NO_ERRORS);
    setSaved(false);
    setEditing(true);
  }

  async function save() {
    if (displayName.trim() === "") {
      setErrors({ fields: { displayName: "Display name is required." }, general: null });
      return;
    }
    setSaving(true);
    setErrors(NO_ERRORS);
    try {
      const updated = await updateCandidateProfile({
        display_name: displayName.trim(),
        // An empty headline clears it.
        headline: headline.trim() === "" ? null : headline.trim(),
      });
      onSaved(updated);
      setEditing(false);
      setSaved(true);
    } catch (error) {
      setErrors(toFormErrors(error, profileFieldForLocation));
    } finally {
      setSaving(false);
    }
  }

  if (!editing) {
    return (
      <section aria-labelledby="profile-heading" className="panel">
        <h2 id="profile-heading">{profile.display_name}</h2>
        {profile.headline === null ? (
          <p className="muted">No headline yet.</p>
        ) : (
          <p>{profile.headline}</p>
        )}
        <button type="button" onClick={startEditing}>
          Edit profile
        </button>
        {saved && <p role="status">Profile saved.</p>}
      </section>
    );
  }

  return (
    <section aria-labelledby="profile-edit-heading" className="panel">
      <h2 id="profile-edit-heading">Edit profile</h2>
      <form
        noValidate
        onSubmit={(event) => {
          event.preventDefault();
          void save();
        }}
      >
        <Field id="profile-display-name" label="Display name" error={errors.fields.displayName}>
          {(control) => (
            <input
              {...control}
              autoFocus
              required
              maxLength={DISPLAY_NAME_MAX_LENGTH}
              value={displayName}
              onChange={(event) => {
                setDisplayName(event.target.value);
              }}
            />
          )}
        </Field>
        <Field
          id="profile-headline"
          label="Headline"
          hint="Optional. Leave empty to remove it."
          error={errors.fields.headline}
        >
          {(control) => (
            <input
              {...control}
              maxLength={HEADLINE_MAX_LENGTH}
              value={headline}
              onChange={(event) => {
                setHeadline(event.target.value);
              }}
            />
          )}
        </Field>
        {hasErrors(errors) && (
          <p role="alert" className="form__error">
            {errors.general ?? "Fix the highlighted fields."}
          </p>
        )}
        <div className="actions">
          <button type="submit" disabled={saving}>
            {saving ? "Saving…" : "Save profile"}
          </button>
          <button
            type="button"
            disabled={saving}
            onClick={() => {
              setEditing(false);
            }}
          >
            Cancel
          </button>
        </div>
      </form>
    </section>
  );
}
