# ADR 0001: Modular monolith

- **Status:** Accepted
- **Date:** 2026-12-14

## Context

The product starts as a local, single-user application. It needs clear internal boundaries (profiles, sources, jobs, matching, tailoring, applications, documents) and replaceable integrations, but it has no requirement for independent deployment or scaling.

## Decision

Build one deployable backend organised as feature-oriented modules under `backend/app/modules/`. Each module separates domain, application, infrastructure, and API concerns when it has enough behaviour to justify them. External integrations (job sources, LLM providers, file storage) sit behind small, explicit ports with adapters. Modules interact through deliberate application interfaces, never through each other's tables or repositories.

Do not add Redis, a message broker, Kubernetes, vector databases, or microservices until a measured need exists. Introduce a durable queue only when a real long-running or retryable workload requires it.

## Consequences

- Simple local development and operation: one API process plus PostgreSQL.
- Boundaries must be kept by discipline and review rather than by process isolation.
- A module, such as source ingestion or document processing, can be extracted later if load or deployment needs justify it.
