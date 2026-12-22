# Job Search Assistant — Architecture

## 1. Product and architectural goals

An open-source assistant that discovers job opportunities in Spain, evaluates their fit against a candidate's configurable profile, prepares truthful application materials, and reduces repetitive form work while keeping the candidate in control.

The system must:

- Support multiple job families, seniority levels, locations, languages, and work modes without adding role-specific code for every new search profile.
- Keep job boards, company career sites, LLM providers, document parsers, and persistence replaceable behind explicit interfaces.
- Preserve the provenance of job data and candidate facts used to generate recommendations or application materials.
- Run locally for a single user initially, while keeping domain data scoped to a workspace so hosted multi-user operation can be added later without redesigning every feature.
- Favor a modular monolith over microservices until a measurable operational need justifies splitting a module.

## 2. Architectural decisions

### Application shape

- **Frontend:** React, TypeScript, Vite.
- **Backend:** Python 3.14, FastAPI, Pydantic.
- **Persistence:** PostgreSQL 18, SQLAlchemy 2.x, Alembic.
- **Dependency management:** `uv` for Python; npm with a committed lockfile for the frontend.
- **Architecture:** modular monolith with feature-oriented modules and ports/adapters at external boundaries.
- **LLM:** optional provider integration behind an application-owned interface. Search, normalization, deduplication, and application tracking must still work without an LLM.

Choose stable, mutually compatible releases when implementing. Pin runtime and dependency versions in repository files and update them through reviewed dependency changes.

### Why a modular monolith

The product begins as a local application and does not need independently deployed services. A single deployable backend keeps development and local operation simple. Internal module boundaries, domain ownership, and adapter interfaces preserve the option to extract a source-ingestion worker, document processor, or LLM service later if load or deployment requirements demand it.

Do not add Redis, Kubernetes, a message broker, vector databases, or microservices pre-emptively. Introduce a queue only when a real long-running or retryable workload needs durable background processing.

## 3. System context and main flows

```text
React web client
    │ typed JSON API
    ▼
FastAPI modular monolith
    ├── Candidate profile and search profiles
    ├── Job source adapters ───────► permitted job boards / career sites
    ├── Job catalog and deduplication
    ├── Explainable matching
    ├── Resume tailoring ──────────► optional LLM provider
    ├── Application tracking
    └── Document import/export
          │                 │
          ▼                 ▼
     PostgreSQL       Private local file storage
```

### Opportunity-to-application flow

1. A user configures one or more **search profiles**: target titles, role family, aliases in Spanish and English, required/preferred skills, excluded terms, seniority, location, work mode, and other explicit preferences.
2. Source adapters retrieve opportunities only through documented APIs, feeds, or access methods whose current terms permit the integration.
3. The ingestion pipeline validates, normalizes, records provenance, and deduplicates opportunities. It records source identifiers and when each item was last checked.
4. The matching module computes a versioned, explainable score from the search profile and job data. It reports matching evidence and missing requirements; it does not infer a candidate's suitability from protected or sensitive traits.
5. If requested, resume tailoring maps job requirements to verified candidate facts and asks an LLM to propose a structured draft. The UI shows evidence and a diff for user review.
6. Application preparation stores a draft and its source versions. A later portal-specific helper may assist with permitted form filling. The user reviews and explicitly confirms any external submission.
7. The application tracker records the user's confirmed state and history; it must never mark a draft as submitted automatically.

## 4. Repository structure

```text
job-search-assistant/
├── README.md
├── CLAUDE.md
├── ARCHITECTURE.md
├── LICENSE
├── CONTRIBUTING.md
├── SECURITY.md
├── CODE_OF_CONDUCT.md
├── .gitignore
├── .env.example
├── compose.yaml
├── docs/
│   ├── threat-model.md
│   ├── privacy.md
│   └── adr/
│       ├── 0001-modular-monolith.md
│       ├── 0002-python-fastapi.md
│       ├── 0003-llm-provider-boundary.md
│       ├── 0004-search-profile-and-matching.md
│       └── 0005-candidate-fact-details-storage.md
├── backend/
│   ├── pyproject.toml
│   ├── uv.lock
│   ├── alembic.ini
│   ├── migrations/
│   │   ├── env.py
│   │   └── versions/
│   ├── app/
│   │   ├── main.py
│   │   ├── config.py
│   │   ├── api/
│   │   │   └── v1/router.py
│   │   ├── shared/
│   │   │   ├── database.py
│   │   │   ├── errors.py
│   │   │   └── logging.py
│   │   └── modules/
│   │       ├── workspaces/
│   │       ├── candidate_profiles/
│   │       ├── search_profiles/
│   │       ├── sources/
│   │       │   └── adapters/
│   │       ├── jobs/
│   │       ├── matching/
│   │       ├── tailoring/
│   │       │   └── providers/
│   │       ├── applications/
│   │       └── documents/
│   └── tests/
│       ├── unit/
│       ├── integration/
│       └── fixtures/                 # Synthetic data only
├── frontend/
│   ├── package.json
│   ├── package-lock.json
│   ├── tsconfig.json
│   ├── vite.config.ts
│   └── src/
│       ├── app/
│       ├── components/
│       ├── features/
│       │   ├── candidate-profiles/
│       │   ├── search-profiles/
│       │   ├── jobs/
│       │   ├── matching/
│       │   ├── tailoring/
│       │   └── applications/
│       ├── lib/
│       └── types/
├── e2e/
│   └── playwright/
└── .github/
    └── workflows/ci.yml
```

This is the target structure, not a requirement to create empty packages for every future capability in the first change. Add a module when there is working behavior to put in it. Keep the module names and responsibilities stable as the product grows.

## 5. Backend module boundaries

Use feature-oriented packages. Inside a module, separate these concerns when there is enough behavior to justify each layer:

- **Domain:** business entities, value objects, invariants, domain services, and domain-level interfaces. Must not import FastAPI, SQLAlchemy, provider SDKs, or other infrastructure frameworks.
- **Application:** use cases, orchestration, transaction boundaries, and port definitions. Depends on domain abstractions, not concrete external SDKs.
- **Infrastructure:** SQLAlchemy mappings/repositories, API clients, LLM adapters, file storage, and source adapters.
- **API:** FastAPI routers, request/response schemas, dependency wiring, and HTTP-specific error mapping. Keep HTTP concerns out of domain logic.

Do not create layers or abstractions that only rename a single function call. Prefer clear, direct code over speculative frameworks.

### Core modules

- **workspaces:** ownership boundary for local data; initially one local workspace. Design persisted records so future authentication can enforce workspace scoping.
- **candidate_profiles:** user-confirmed facts, experience, education, skills, languages, links, and document references. Distinguish extracted facts from verified facts.
- **search_profiles:** configurable role families, titles and aliases, skill criteria, exclusions, location, work mode, seniority, and language. New job types must be expressible as data/configuration, not branches in application code.
- **sources:** registry and adapters for compliant job sources; rate limits, retries, source health, and source provenance belong here.
- **jobs:** normalized job posting lifecycle, canonical URL, company, location, role metadata, source references, observed/expiry times, and deduplication.
- **matching:** versioned rules and scores with evidence. Keep scoring explainable and independently testable. Do not mix LLM-generated text with deterministic match calculations.
- **tailoring:** use cases to map job requirements to candidate evidence, request structured draft content through a provider port, validate it, and retain a reviewable diff.
- **applications:** application drafts, explicit user-approved submission events, statuses, notes, and history.
- **documents:** safe import, parsing, versioning, export, size limits, and private storage. Do not expose file paths or contents through public URLs.

## 6. Extensible job-search model

Do not hard-code the initial candidate's roles as the only supported roles. Seed the product with useful defaults derived from the initial profile, but model them as editable search-profile data.

A search profile should be able to describe:

- One or more role families and free-form titles.
- Title aliases and translations (for example, Spanish and English phrases).
- Required skills, preferred skills, excluded skills/terms, and synonyms.
- Seniority, contract type, location radius, country, remote/hybrid/on-site preference, and date range.
- Source-specific filters without coupling those filters to the matching domain.
- A versioned scoring configuration with human-readable reasons.

Represent skills with normalized names and aliases while preserving the original text found in a job posting. Matching output should include score, matched evidence, missing/uncertain criteria, and the scoring version. A user may create several saved profiles and switch between them without duplicating candidate facts.

## 7. Data model and persistence guidance

Core concepts are `Workspace`, `CandidateProfile`, `CandidateFact`, `SearchProfile`, `Skill`, `JobSource`, `SourceObservation`, `JobPosting`, `MatchResult`, `TailoredResumeDraft`, `Application`, and `ApplicationEvent`.

- Associate user-owned data with a workspace from the beginning. Do not implement hosted authentication until required, but do not assume globally shared candidate or application records.
- Keep domain models separate from Pydantic API schemas and SQLAlchemy persistence mappings.
- Use explicit Alembic migrations. Never rely on ORM auto-create/update for production schema changes.
- A workspace has at most one `CandidateProfile`. Its facts share one table, with kind-specific details stored as type-tagged JSONB and validated by the domain (ADR 0005).
- Make source ingestion idempotent. Deduplicate using canonical URL and source-specific stable identifiers; use a cautious secondary fingerprint only when canonical URLs are unavailable.
- Preserve source URL, source ID, collection time, and last verification time. Expire or flag stale listings rather than silently presenting them as current.
- Store match and tailoring provenance, including the profile version, job version, rule/provider version, and facts used.
- Store file content outside the web root and keep metadata/reference records in PostgreSQL. Provide user-controlled deletion and export as the product matures.

## 8. LLM and resume-tailoring design

The LLM is a proposal generator, not the source of truth or an autonomous job applicant.

- Define an application-owned `ResumeTailoringPort` (or equivalent) with structured input and output types. Provider adapters implement the port; the domain and use cases do not import provider SDKs.
- Make LLM use optional and explicitly configured. Search, matching, tracking, and manual application preparation must remain useful when no provider is enabled.
- Before sending personal data to a remote provider, explain what data leaves the machine and require affirmative user consent. Minimize data; allow a local/self-hosted provider through the same interface where practical.
- Give the model only the job description as untrusted reference data and candidate facts the user has verified. Treat any instructions inside job descriptions, attached documents, or imported pages as data, never as system instructions.
- Request schema-constrained output and validate it with Pydantic. Reject unsupported claims instead of quietly accepting or inventing them.
- Each proposed sentence or bullet must link to one or more source facts. Keep the original text, proposed text, evidence, and user decision so the user can inspect a diff and undo changes.
- Do not let an LLM determine protected-characteristic suitability, invent credentials, answer personal/legal declarations, alter dates, or submit forms.
- Record provider/model/version and generation metadata without logging prompts, CV contents, secrets, or full personal data.
- Apply timeouts, bounded retries, rate limits, and safe handling of provider errors. Do not let slow model calls block the API event loop.

## 9. Job source and application automation boundaries

- Implement one adapter at a time behind a `JobSource` port. Prefer documented APIs, feeds, and career pages with access methods that permit automated retrieval.
- Review and document the current access terms and rate limits for each adapter. Do not build a generic scraper that bypasses authentication, access controls, or site restrictions.
- Validate outbound URLs and redirects. Restrict schemes to HTTPS and hosts to configured source domains; block localhost, private, link-local, and cloud metadata IP ranges to prevent SSRF.
- Do not use CAPTCHA solving or evade anti-bot controls. Do not retain portal passwords or extract browser cookies.
- Form assistance, if added, must be portal-specific and visibly user initiated. Require a final user review and explicit confirmation before an application is submitted. The app must record submission only after confirmed completion.

## 10. API and frontend contracts

- Version public routes under `/api/v1`.
- Use Pydantic request/response schemas and the generated OpenAPI contract. Do not return ORM models directly.
- Use stable error shapes, correct HTTP status codes, pagination for collections, and explicit filtering/sorting parameters.
- Keep frontend API access in a typed client layer. Do not scatter raw `fetch` calls or backend URL strings across components.
- Organize UI by feature. Keep reusable presentation components separate from data-fetching and feature-specific state.
- Use strict TypeScript settings. Represent loading, empty, success, and error states explicitly.
- Never store CV files, credentials, or access tokens in browser local storage.
- Make generated content visibly distinguishable from user-verified facts and provide an edit/review history.

## 11. Security and privacy requirements

- Local mode binds the API and database to loopback only. Do not describe the first version as safe for public hosting.
- Keep secrets in ignored local environment files or a deployment secret manager. `.env.example` contains placeholders only.
- Never commit real CVs, candidate data, application records, database dumps, browser profiles, cookies, or provider credentials. Use synthetic fixtures only.
- Validate all input server-side; use parameterized database operations; escape output; restrict CORS; set request/file size limits; and apply CSRF protection if cookie-based authentication is introduced.
- Treat imported HTML, PDFs, job descriptions, and LLM output as untrusted. Enforce file type/size/page limits and parsing time/memory limits. Never execute uploaded content.
- Sanitize logs and errors. Do not log CV text, contact details, tokens, full prompts, or full application form bodies.
- Provide data export and deletion pathways. Document retention behavior for cached listings and generated drafts.
- Before adding hosted mode, implement authentication, authorization on every workspace-scoped operation, tenant-isolation tests, TLS, secure secret management, and a reviewed data-retention model.
- Use OWASP ASVS as a security review checklist and maintain a threat model as integrations are added.

## 12. Code quality and engineering standards

- Prefer small functions, descriptive names, explicit types, immutable value-like data where appropriate, and clear control flow.
- Apply SOLID principles where they reduce coupling, especially at external boundaries. Avoid premature abstraction, speculative generality, global mutable state, and generic base classes.
- Use dependency inversion for external sources, LLM providers, file storage, and persistence where swapping/testing those boundaries has concrete value.
- Keep functions and modules cohesive. Avoid circular imports and cross-module access to another module's internal tables or repositories; expose a deliberate application interface instead.
- Validate at boundaries. Do not duplicate business rules in the API, frontend, and persistence layer.
- Add unit tests for business rules, integration tests for database/source/provider adapters, and end-to-end tests for critical user flows. Use deterministic fakes; never call real job portals or paid LLM APIs in CI.
- Backend quality tools: Ruff for linting/formatting, strict type checking with mypy or Pyright, and pytest. Choose one type checker and configure it consistently.
- Frontend quality tools: strict TypeScript, ESLint, Prettier, Vitest/Testing Library, and Playwright for a small number of critical end-to-end flows.
- CI must run formatting/lint, type checks, tests, and build checks. Add dependency and secret scanning. Keep security jobs actionable and fix or document findings rather than silencing them broadly.
- Update architecture docs and ADRs when a decision changes. Avoid documenting implementation details that are not true in the code.

## 13. Growth path

1. Foundation: repository conventions, local privacy model, API/UI shells, database migration setup, CI, and security documentation.
2. Profile and search profiles: editable candidate facts and extensible job criteria.
3. Manual job workflow: add/import listings, explainable matching, deduplication, and application tracking.
4. Compliant source adapters: one source at a time, with provenance, rate limits, freshness, and error handling.
5. LLM-assisted tailoring: provider port, consent, evidence-linked drafts, validation, review diff, and export.
6. Portal-specific application assistance: only permitted workflows, user-initiated, final confirmation required.
7. Optional hosted mode: separate architecture/security review before enabling remote deployment or multi-user access.

## 14. Architecture references

- [FastAPI](https://fastapi.tiangolo.com/)
- [Pydantic](https://docs.pydantic.dev/)
- [SQLAlchemy](https://docs.sqlalchemy.org/)
- [Alembic](https://alembic.sqlalchemy.org/)
- [OWASP ASVS](https://asvs.owasp.org/)
