# Threat Model

Living document. Update it whenever a new integration, data flow, or trust boundary is added. Review against [OWASP ASVS](https://asvs.owasp.org/).

## Scope and assumptions

- Single user, local machine. The API (FastAPI) and the database (PostgreSQL) run on loopback addresses. The UI is served by Vite on loopback in development.
- There is no authentication. Any process running as a local user that can reach the loopback ports is trusted, as is anyone holding the database credentials from `.env`. **Hosted or multi-user operation is out of scope** and requires a separate security design.
- The local operating-system account and disk are assumed to be uncompromised.

## Assets

- Candidate data: CV, contact details, work history, verified facts
- Application records and generated drafts
- Secrets: database credentials, and LLM provider API keys in the future
- Integrity of submitted applications: nothing should be sent without the user's confirmation

## Trust boundaries

1. Browser ⇄ local API (loopback HTTP)
2. API ⇄ PostgreSQL (loopback)
3. API ⇄ external job sources (HTTPS, untrusted content). *Not yet implemented.*
4. API ⇄ optional LLM provider (HTTPS, untrusted output). *Not yet implemented.*
5. User-supplied files ⇄ parsers. *Not yet implemented.*

## Threats and mitigations

| Threat | Mitigation | Status |
| --- | --- | --- |
| Service exposed to the network | Settings reject non-loopback bind addresses. Compose publishes PostgreSQL on `127.0.0.1` only. | Implemented |
| DNS rebinding: a malicious web page reaches the local API through a hostname it controls | `TrustedHostMiddleware` allows only `127.0.0.1` and `localhost` by default. Wildcards are rejected. | Implemented |
| Cross-origin reads by other websites | CORS restricted to configured frontend origins, without credentials. Wildcards are rejected. | Implemented |
| Clickjacking or MIME sniffing of API responses | `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, `Cache-Control: no-store` | Implemented |
| Personal data leaked through errors or logs | Stable error shape. Validation errors omit submitted values. Unhandled errors return a generic message. Logs record event metadata, not bodies. | Implemented (shell); enforce per feature |
| Secrets committed to the repository | `.gitignore` covers `.env` and data directories. `.env.example` has placeholders only. CI secret scan (gitleaks). | Implemented |
| Fabricated or default credentials | `JSA_DATABASE_URL` is required with no default. Compose refuses to start without credentials. | Implemented |
| Vulnerable or malicious dependencies | Lockfiles (`uv.lock`, `package-lock.json`), CI dependency audits, Dependabot, and actions pinned to commit SHAs | Implemented |
| SQL injection | SQLAlchemy parameterised queries only | Applies to all future persistence |
| SSRF through job-source fetching | HTTPS only. Allow-list of configured source hosts. Validate DNS, IP addresses and redirects. Block loopback, private, link-local and metadata ranges. | Planned (sources module) |
| Prompt injection from job descriptions, documents, or LLM output | Treat all such content as data. Schema-validated LLM output. Every claim must link to verified facts. User review and diff before use. | Planned (tailoring module) |
| Malicious uploads | Check content type and size. Generated storage names. Storage outside the web root. Parser time and memory limits. Never execute uploaded content. | Planned (documents module) |
| Unintended application submission | No automatic submission. Explicit final confirmation required. A submission is recorded only after the user confirms success. | Policy; planned (applications module) |
| Candidate data sent to an LLM without consent | Provider disabled by default. Consent required for each data transfer. Data minimised. | Planned (tailoring module) |
| Abuse of job sources (ToS breach, rate limits) | Adapters per source, documented terms, per-source rate limits, no CAPTCHA or anti-bot evasion | Planned (sources module) |

## Residual risks

- Other local processes running as the same user can call the unauthenticated API or read `.env`.
- Data in the PostgreSQL volume is not encrypted by the application. Rely on OS disk encryption.
