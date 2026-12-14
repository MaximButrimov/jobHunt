# ADR 0003: LLM provider boundary

- **Status:** Accepted (not yet implemented)
- **Date:** 2026-12-14

## Context

An LLM can help propose a CV tailored to an opportunity, but it can also invent facts, follow instructions embedded in job descriptions, and send personal data to a third party. Search, matching, and tracking must work without one.

## Decision

- The tailoring module defines an application-owned port (`ResumeTailoringPort` or equivalent) with structured input and output types. Provider adapters implement it under `tailoring/providers/`. Domain and use-case code never imports a provider SDK.
- LLM use is optional, disabled by default, and explicitly configured. A local or self-hosted provider can implement the same port.
- Before candidate data is sent to a remote provider, the user sees what will be sent and gives affirmative consent. Inputs are minimised to verified facts and the job description.
- Job descriptions and documents are passed as untrusted reference data, never as instructions.
- Output is schema-constrained and validated with Pydantic. Every proposed sentence links to one or more verified facts. Unsupported claims are rejected, not accepted silently.
- Original text, proposed text, evidence, and the user's decision are stored so the user can review a diff and undo it.
- Provider, model, and version metadata are recorded. Prompts and CV contents are never logged.
- Calls use timeouts, bounded retries, and rate limits, and never block the event loop.

## Consequences

- LLM output stays separate from deterministic matching results.
- Adding a provider means adding an adapter, not changing use cases.
- Consent and evidence-linking add UI and storage work, but they are required for truthful, user-controlled output.
