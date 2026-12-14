# ADR 0002: Python, FastAPI, PostgreSQL, React

- **Status:** Accepted
- **Date:** 2026-12-14

## Context

The backend needs strong data validation, a typed API contract for the frontend, mature document-parsing and LLM libraries, and safe schema evolution. The frontend needs a typed, component-based UI.

## Decision

- **Backend:** Python 3.14, FastAPI, Pydantic, managed with `uv` (`uv.lock` committed).
- **Persistence:** PostgreSQL 18 with SQLAlchemy 2.x (async, `asyncpg`) and Alembic migrations. One `AsyncSession` per request or unit of work. No automatic schema creation.
- **Frontend:** React, strict TypeScript, and Vite, managed with npm (`package-lock.json` committed).
- **Quality tools:** Ruff (lint and format), mypy in strict mode (the single type checker), and pytest. ESLint with type-aware rules, Prettier, Vitest with Testing Library, and Playwright for a few critical flows.
- **API:** versioned under `/api/v1`, Pydantic request and response schemas, generated OpenAPI contract, and a stable error shape `{"error": {"code", "message", "fields?"}}`.

## Consequences

- One language per tier, with good library support for parsing and LLM integration.
- Async I/O requires care: blocking work (PDF parsing, model calls) must run behind a thread or worker boundary.
- Versions are pinned in repository files and updated through reviewed dependency changes (Dependabot).
