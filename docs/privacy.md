# Privacy

Job Search Assistant handles sensitive personal data: CVs, contact details, work history, and job applications. This document describes how the application treats that data. It is updated whenever data handling changes.

## Current state (foundation)

The local web UI and API can store a candidate profile and facts that the user enters, in the local PostgreSQL database only. Nothing is sent anywhere else, and the browser keeps this data only in memory while the page is open, never in browser storage. There is no CV upload or import yet. The candidate-profile schema holds a display name, an optional headline, and structured facts (skills, experience, education, languages, links), each with its source and whether the user has verified it. It has no fields for contact details, date of birth, nationality, photos, or other sensitive personal data. The commitments below apply to every feature added from here on.

## Principles

1. **Local by default.** Data is stored on the user's own machine: PostgreSQL for records and private local storage for files. Services bind to loopback addresses only.
2. **Nothing leaves the machine without consent.** No telemetry or analytics. Remote LLM use is optional and off by default. Before any candidate data is sent to a provider, the user is shown what will be sent and must explicitly consent. A no-LLM workflow always remains available.
3. **Data minimisation.** Only the data needed for a specific task is sent to an external service, such as an enabled LLM provider.
4. **User control.** Generated material is a proposal. The user reviews, edits, or rejects it, and nothing is submitted to an employer without explicit confirmation.
5. **Export and deletion.** Users will be able to export and delete their data from the application as the product matures. Until then, `docker compose down -v` deletes the local database volume, and with it all stored data.

## Data categories (planned)

| Category                                   | Stored where             | Leaves the machine?                           |
| ------------------------------------------ | ------------------------ | --------------------------------------------- |
| Candidate profile and verified facts       | Local PostgreSQL         | Only to an LLM provider the user enabled, with consent |
| Uploaded documents (CVs)                   | Private local file store | No (extracted facts as above)                 |
| Search profiles                            | Local PostgreSQL         | Search terms only, to the job sources queried |
| Job postings and source metadata           | Local PostgreSQL         | No                                            |
| Applications and history                   | Local PostgreSQL         | Only when the user submits an application     |

## Logging

Logs are structured JSON written to the local console. They must never contain CV contents, contact details, secrets, tokens, full prompts, or application form bodies. API validation errors never echo submitted values.

## Retention

Cached job listings will be flagged or expired when stale. Retention for generated drafts and listing caches will be documented when those features are added.

## Repository hygiene

Real personal data, credentials, cookies, browser profiles, and database dumps must never be committed. Tests and examples use synthetic data only. CI scans for committed secrets.
