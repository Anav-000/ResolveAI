# Known Limitations (Phase 0)

This document accurately reflects the current capabilities and intentional boundaries at the end of **Phase 0**:

1. **Workflow Modules Not Yet Implemented**:
   - Conversational intake, dynamic requirement gathering, LLM provider integration, classification, PRD management, sandbox tools, GitHub PR creation, knowledge base, follow-ups, and evaluations are **not implemented yet** (scheduled for Phases 1–6).
   - The frontend explicitly labels these sections as `Planned (Phase X)` and renders informational placeholders instead of fake data.

2. **Authentication & RBAC Enforcement**:
   - Foundational `roles` and `users` database tables exist in the schema and migration, but login flows, session tokens, and endpoint-level RBAC guards are not yet active (scheduled for Phase 4).

3. **Engineering Sandbox Is Structural Only**:
   - `sandbox/collection_app/`, `sandbox/seed/`, and `sandbox/tests/` contain only structural package placeholders and documentation (`sandbox/README.md`). Target application logic and test cases will be built in Phase 2.

4. **Database & Deployment Scale**:
   - Configured for single-node SQLite (`resolveai.db`) in development. Multi-worker horizontal scaling would require migrating to PostgreSQL in a future production hardening step.

5. **Containerization Pending**:
   - `.dockerignore` is in place, while `Dockerfile` and `docker-compose.yml` are scheduled for Phase 7.
