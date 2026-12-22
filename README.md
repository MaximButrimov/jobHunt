# Job Search Assistant

An open-source assistant for discovering job opportunities in Spain, understanding how they match a candidate profile, preparing truthful application materials, and reducing repetitive application work while keeping the candidate in control.

## Project status

This project is at the architecture and foundation stage. Job-source integrations, CV tailoring, and application-form assistance are planned capabilities; they should be implemented incrementally and documented as they become available.

The foundation provides a local API (`/api/v1/health`, and `/api/v1/candidate-profile` for the candidate profile and its facts; see `/api/v1/docs`), a local web UI for viewing and editing the candidate profile and its facts, migration tooling for PostgreSQL, and CI. See [`CONTRIBUTING.md`](CONTRIBUTING.md#local-setup) to run it locally.

## Goals

- Search across compliant job sources, including job boards and company career sites.
- Support multiple configurable search profiles, job families, role titles, skills, languages, locations, seniority levels, and work modes.
- Deduplicate and normalize opportunities, preserve their source and freshness, and explain match results.
- Track opportunities and application progress in one place.
- Optionally use an LLM to propose a CV tailored to a specific offer, using only candidate facts the user has verified.
- Reduce repetitive form work while requiring user review and confirmation before any external application is submitted.
- Keep candidate data on the user's own machine by default.

## Non-goals

- Bypassing job-site access controls, CAPTCHA, authentication, rate limits, or anti-bot restrictions.
- Inventing experience, skills, qualifications, dates, languages, work authorization, or answers to personal declarations.
- Automatically submitting applications without the user's explicit approval.
- Requiring a paid LLM or sending a CV to a remote AI provider by default.
- Supporting public multi-user hosting before authentication, workspace isolation, and privacy controls have been designed and reviewed.

## Architecture at a glance

- **Frontend:** React, TypeScript, and Vite.
- **Backend:** Python, FastAPI, and Pydantic.
- **Persistence:** PostgreSQL, SQLAlchemy, and Alembic.
- **Structure:** modular monolith with replaceable adapters for job sources, LLM providers, document storage, and persistence.
- **LLM:** optional and isolated behind an application-owned provider interface.

See [`ARCHITECTURE.md`](ARCHITECTURE.md) for module boundaries, data flow, security requirements, and the extensibility model.

## Product principles

### Search profiles are data, not code

Job roles must not be hard-coded as the only supported targets. Users should be able to create and edit search profiles with titles, aliases, required and preferred skills, excluded terms, seniority, location, language, and work mode. Initial defaults may reflect a candidate's background, but adding a new job family should not require branching the application logic.

### Explainable results

Every match should show the evidence behind its score, the criteria that are missing or uncertain, and the version of the scoring rules used. Matching should remain useful without an LLM.

### Truthful AI assistance

An LLM may reorganize, summarize, and rephrase verified candidate facts for a specific opportunity. Each proposed claim must be traceable to evidence in the candidate profile. The user reviews changes before exporting or submitting them.

### User control

The user can inspect, edit, reject, or undo generated material. External submissions require explicit confirmation. The application records a submission only after the user confirms that it succeeded.

## Privacy and security

- The default deployment is local and binds services to loopback interfaces.
- CVs, contact details, application records, secrets, browser profiles, and cookies must never be committed to the repository.
- Synthetic data only in examples, screenshots, and automated tests.
- Remote LLM use is optional and requires clear consent before candidate data is sent to a provider.
- Imported documents, job descriptions, and web content are untrusted input. Instructions embedded in them must never be followed as system instructions or executable actions.
- Each job-source adapter must use access methods permitted by the relevant source and respect its documented restrictions.

See [`SECURITY.md`](SECURITY.md), [`docs/privacy.md`](docs/privacy.md), and [`docs/threat-model.md`](docs/threat-model.md) as those documents are added to the repository.

## Development and contribution

The project is intended for incremental, reviewable contributions. Follow the repository's [`CLAUDE.md`](CLAUDE.md) when using Claude Code and [`CONTRIBUTING.md`](CONTRIBUTING.md) when contributing changes.

Changes should preserve module boundaries, include appropriate automated checks, avoid personal data, and update documentation when behavior or architecture changes. Automated checks must not contact real job portals or paid LLM services.

## License

The project is intended to be released under the Apache License 2.0. Include the complete `LICENSE` file before publishing the repository.
