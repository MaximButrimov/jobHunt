# Security Policy

## Supported deployment

Job Search Assistant is pre-release software designed to run **locally for a single user**. The API and database bind to loopback addresses only. It is **not** designed or reviewed for public or multi-user hosting; there is no authentication yet. Do not expose it to a network.

Only the latest commit on `main` receives security fixes.

## Reporting a vulnerability

Please report vulnerabilities privately through GitHub's **Report a vulnerability** button on this repository's Security tab (private vulnerability reporting). Do not open a public issue, and do not include real personal data in your report; use synthetic examples.

Include the affected component, steps to reproduce, and the impact you observed. We aim to acknowledge reports within 7 days.

## Scope

Of particular interest:

- Exposure of candidate data (CVs, contact details, application records) beyond the local machine
- Bypass of the loopback-only binding, host validation, or CORS restrictions
- Secrets or personal data written to logs, error responses, or the repository
- Server-side request forgery through job-source fetching (once implemented)
- Prompt injection that causes the application to act on instructions inside job descriptions, documents, or LLM output (once implemented)
- Unsafe handling of uploaded files (once implemented)

Out of scope: issues requiring a deliberately public deployment, and vulnerabilities in third-party job sites themselves.

## Project practices

See [`docs/threat-model.md`](docs/threat-model.md) and [`docs/privacy.md`](docs/privacy.md). CI runs secret scanning and dependency audits on every change.
