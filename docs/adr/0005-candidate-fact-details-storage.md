# ADR 0005: Type-tagged JSONB for candidate-fact details

- **Status:** Accepted
- **Date:** 2026-12-22

## Context

A candidate profile records several kinds of facts: skills, work experience, education, languages, and links. Each kind has different fields. Every fact, whatever its kind, needs the same surrounding data: its provenance (entered by the user or imported from a document), whether the user has verified it, and timestamps. Later features such as tailoring and matching must be able to cite any fact by one identifier and filter by verification status, without knowing every kind in advance.

## Decision

- All facts live in one `candidate_facts` table. Shared columns hold the profile, `kind`, provenance, verification status, `verified_at`, and timestamps.
- Kind-specific fields are stored as a JSON object in a `details` JSONB column, tagged by `kind`.
- The database enforces what is shared: known `kind`, `source` and verification values, `details` being an object, provenance and verification consistency, and timestamp order. It does not validate fields inside `details`.
- The domain model owns the shape of each kind. Typed details classes validate their fields, and the persistence mapping converts between them and JSON. Every row loaded from the database is validated by the domain again, so a malformed row fails loudly instead of reaching later features.

## Alternatives considered

- **A table per fact kind:** gives database-level typing of each field, but duplicates the provenance and verification columns and rules five times, and makes "any verified fact" queries and citations span several tables.
- **One wide table with nullable columns for every kind:** keeps a single identifier but needs many conditional constraints, and grows with every new kind.

## Consequences

- Provenance and verification are defined and enforced once for every kind, and any fact can be cited by a single id.
- Adding a fact kind means a new details class, its JSON mapping, and a migration that extends the `kind` check. Existing tables need no new columns.
- The database cannot catch a malformed `details` object written outside the application. Domain validation on load is the safeguard.
- **Changing an existing details shape needs a data migration.** Renaming, removing, or retyping a field, or making it required, means an Alembic migration that rewrites the stored JSON for that `kind`, plus a matching change to the mapping. Stored details carry no schema version, so all rows of a kind must have the current shape after each migration.
