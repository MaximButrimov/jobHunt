# Contributing

Thank you for helping build Job Search Assistant. Read [`README.md`](README.md), [`ARCHITECTURE.md`](ARCHITECTURE.md), and the [ADRs](docs/adr/) before proposing changes. If you use Claude Code, it follows [`CLAUDE.md`](CLAUDE.md).

## Ground rules

- **Synthetic data only.** Never commit a real CV, contact details, application records, credentials, cookies, browser profiles, or database dumps, including in tests, fixtures, screenshots, and issues.
- **No live third parties in tests or CI.** Tests must not contact job portals, send applications, or call LLM providers. Use fakes and recorded synthetic fixtures.
- **Respect source terms.** Never bypass CAPTCHA, authentication, rate limits, or other access controls.
- **Keep changes incremental.** One feature or fix per pull request, with tests for behaviour changes.
- **Preserve boundaries.** Follow the module layout and ports/adapters rules in `ARCHITECTURE.md`. Propose architectural changes in an issue or ADR before implementing them.

## Prerequisites

- [uv](https://docs.astral.sh/uv/) (installs the pinned Python 3.14 automatically)
- Node.js 24 or later (see `frontend/.nvmrc`) and npm
- Docker, for the local PostgreSQL 18 database

## Local setup

```sh
cp .env.example .env          # then replace the placeholder credentials
docker compose up -d db       # PostgreSQL bound to 127.0.0.1 only

cd backend
uv sync
uv run alembic upgrade head
uv run python -m app          # API on http://127.0.0.1:8000 (docs at /api/v1/docs)
                              # Needs the migrated database; creates the local workspace.

cd ../frontend
npm ci
npm run dev                   # UI on http://127.0.0.1:5173, proxies /api to the backend
```

## Checks

Run these before opening a pull request. CI runs the same commands.

| Area     | Command                                                         |
| -------- | --------------------------------------------------------------- |
| Backend  | `uv run ruff format --check .` and `uv run ruff check .`        |
| Backend  | `uv run mypy`                                                   |
| Backend  | `uv run pytest`                                                 |
| Frontend | `npm run format:check`, `npm run lint`, `npm run typecheck`     |
| Frontend | `npm test` and `npm run build`                                  |

Migration tests need a **disposable** PostgreSQL database: they reset its schema. Set `JSA_TEST_DATABASE_URL` (an async `postgresql+asyncpg://` URL) in your shell to run them; without it they are skipped. CI always runs them.

### Browser tests

`e2e/playwright/` holds a few Playwright tests of critical flows against the real backend and frontend. They need a **disposable** PostgreSQL database, because the run resets its schema first; it refuses to run against the database in `JSA_DATABASE_URL` or `.env`. Stop any dev servers on ports 8000 and 5173 first: the run starts its own and never reuses existing ones.

```sh
cd frontend && npm ci            # the run starts the frontend dev server
cd ../e2e/playwright
npm ci
npx playwright install chromium
JSA_E2E_DATABASE_URL=postgresql+asyncpg://user:pass@127.0.0.1:5432/disposable_db npm test
```

If the backend cannot run natively, set `JSA_E2E_BACKEND_COMMAND` to a command that resets the same database's schema and serves the API on `127.0.0.1:8000`, for example in a container. CI runs these tests in the `e2e` job.

## Database changes

All schema changes go through Alembic migrations (`uv run alembic revision --autogenerate -m "..."`), reviewed like code. Register each module's persistence mappings in `backend/migrations/env.py` so that autogenerate and the drift test can see them. Never rely on automatic schema creation. Each migration must upgrade and downgrade cleanly.

## Branches and pull requests

- Branch from `main` using a descriptive name such as `feat/search-profile-model` or `fix/source-deduplication`.
- Describe what changed, why, how it was tested, and any security or privacy impact.
- Update `ARCHITECTURE.md`, the relevant ADR, and user documentation when a lasting decision or user-visible behaviour changes.

## Reporting security issues

Do not open public issues for vulnerabilities. See [`SECURITY.md`](SECURITY.md).

## Licence

By contributing, you agree that your contributions are licensed under the [Apache License 2.0](LICENSE).
