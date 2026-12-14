# ADR 0004: Search profiles as data, explainable matching

- **Status:** Accepted (not yet implemented)
- **Date:** 2026-12-14

## Context

Users search for several role families across different seniority levels, locations, languages, and work modes. Hard-coding the initial candidate's occupations would make every new job family a code change. Opaque scores would make results hard to trust.

## Decision

- Search profiles are editable, workspace-scoped data. They contain role families, titles, Spanish and English aliases, required, preferred and excluded skills or terms with synonyms, seniority, contract type, location and radius, work mode, language, date range, and source-specific filters kept separate from the matching domain.
- No role-specific conditionals in application code. Initial defaults are seed data, not logic.
- Skills are stored with normalised names and aliases. The original text from each posting is preserved.
- Matching is deterministic and versioned. Each result records the score, matched evidence, missing or uncertain criteria, the scoring-rules version, and the profile and job versions used.
- Matching never infers suitability from protected or sensitive characteristics, and it does not use LLM output.

## Consequences

- A new job family can be added through configuration.
- Results can be explained and reproduced. Changing the rules produces a new version instead of silently changing scores.
- The matching module is independently unit-testable with synthetic data.
