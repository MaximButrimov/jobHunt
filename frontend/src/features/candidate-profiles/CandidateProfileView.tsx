import { useEffect, useState } from "react";

import {
  createCandidateProfile,
  getCandidateProfile,
  listCandidateFacts,
  type CandidateFact,
  type CandidateProfile,
} from "../../lib/api/candidateProfile";
import { ApiError } from "../../lib/api/client";
import { AddFactForm } from "./AddFactForm";
import { FactList } from "./FactList";
import { ProfileEditor } from "./ProfileEditor";

type ViewState =
  | { kind: "loading" }
  | { kind: "missing"; creating: boolean; error: string | null }
  | { kind: "error"; message: string }
  | { kind: "ready"; profile: CandidateProfile; facts: CandidateFact[] };

function errorMessage(error: unknown): string {
  return error instanceof ApiError ? error.message : "Unexpected error.";
}

function isNotFound(error: unknown): boolean {
  return error instanceof ApiError && error.status === 404;
}

/**
 * The local user's candidate profile and facts. Data is fetched from the
 * local API on each visit and kept only in memory.
 */
export function CandidateProfileView() {
  const [state, setState] = useState<ViewState>({ kind: "loading" });

  useEffect(() => {
    const controller = new AbortController();
    Promise.all([
      getCandidateProfile(controller.signal),
      listCandidateFacts(controller.signal),
    ]).then(
      ([profile, facts]) => {
        setState({ kind: "ready", profile, facts });
      },
      (error: unknown) => {
        if (controller.signal.aborted) return;
        setState(
          isNotFound(error)
            ? { kind: "missing", creating: false, error: null }
            : { kind: "error", message: errorMessage(error) },
        );
      },
    );
    return () => {
      controller.abort();
    };
  }, []);

  async function createProfile() {
    setState({ kind: "missing", creating: true, error: null });
    try {
      const profile = await createCandidateProfile();
      setState({ kind: "ready", profile, facts: [] });
    } catch (error) {
      setState({ kind: "missing", creating: false, error: errorMessage(error) });
    }
  }

  function updateReady(change: (ready: Extract<ViewState, { kind: "ready" }>) => ViewState) {
    setState((current) => (current.kind === "ready" ? change(current) : current));
  }

  switch (state.kind) {
    case "loading":
      return <p role="status">Loading your profile…</p>;
    case "error":
      return <p role="alert">Could not load your profile: {state.message}</p>;
    case "missing":
      return (
        <section aria-labelledby="no-profile-heading" className="panel">
          <h2 id="no-profile-heading">Candidate profile</h2>
          <p>You have no candidate profile yet. It stays on this computer.</p>
          <button type="button" disabled={state.creating} onClick={() => void createProfile()}>
            {state.creating ? "Creating…" : "Create profile"}
          </button>
          {state.error !== null && (
            <p role="alert" className="form__error">
              Could not create your profile: {state.error}
            </p>
          )}
        </section>
      );
    case "ready":
      return (
        <>
          <ProfileEditor
            profile={state.profile}
            onSaved={(profile) => {
              updateReady((ready) => ({ ...ready, profile }));
            }}
          />
          <FactList
            facts={state.facts}
            onVerified={(verified) => {
              updateReady((ready) => ({
                ...ready,
                facts: ready.facts.map((fact) => (fact.id === verified.id ? verified : fact)),
              }));
            }}
          />
          <AddFactForm
            onAdded={(fact) => {
              updateReady((ready) => ({ ...ready, facts: [...ready.facts, fact] }));
            }}
          />
        </>
      );
  }
}
