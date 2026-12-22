import { useState } from "react";

import { verifyCandidateFact, type CandidateFact } from "../../lib/api/candidateProfile";
import { ApiError } from "../../lib/api/client";
import { describeFact, describeSource, FACT_KIND_LABELS } from "./factPresentation";

interface FactListProps {
  facts: readonly CandidateFact[];
  onVerified: (fact: CandidateFact) => void;
}

/** The profile's facts, oldest first, with verification state and a verify action. */
export function FactList({ facts, onVerified }: FactListProps) {
  const [verifyingId, setVerifyingId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [verifiedId, setVerifiedId] = useState<string | null>(null);

  async function verify(fact: CandidateFact) {
    setVerifyingId(fact.id);
    setError(null);
    setVerifiedId(null);
    try {
      onVerified(await verifyCandidateFact(fact.id));
      setVerifiedId(fact.id);
    } catch (cause) {
      setError(
        cause instanceof ApiError
          ? `Could not verify the fact: ${cause.message}`
          : "Could not verify the fact. Please try again.",
      );
    } finally {
      setVerifyingId(null);
    }
  }

  return (
    <section aria-labelledby="facts-heading" className="panel">
      <h2 id="facts-heading">Facts</h2>
      {facts.length === 0 ? (
        <p>No facts yet. Add your skills, experience, education, languages, and links below.</p>
      ) : (
        <ul className="facts">
          {facts.map((fact) => {
            const description = describeFact(fact.details);
            const verified = fact.verification_status === "verified";
            return (
              <li key={fact.id} className="fact">
                <span className="fact__kind">{FACT_KIND_LABELS[fact.details.kind]}</span>
                <span className="fact__description">{description}</span>
                <span className="fact__meta">
                  <span className={verified ? "badge badge--verified" : "badge"}>
                    {verified ? "Verified" : "Not verified"}
                  </span>{" "}
                  {describeSource(fact)}
                </span>
                {!verified && (
                  <button
                    type="button"
                    aria-label={`Verify ${description}`}
                    disabled={verifyingId !== null}
                    onClick={() => void verify(fact)}
                  >
                    {verifyingId === fact.id ? "Verifying…" : "Verify"}
                  </button>
                )}
              </li>
            );
          })}
        </ul>
      )}
      {verifiedId !== null && <p role="status">Fact verified.</p>}
      {error !== null && (
        <p role="alert" className="form__error">
          {error}
        </p>
      )}
    </section>
  );
}
