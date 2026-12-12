# ResolveAI Architecture & Data Model

## 1. Architectural Style: Modular Monolith

ResolveAI is structured as a **modular monolith** backed by FastAPI, SQLAlchemy 2.x, SQLite (MVP), and a React/TypeScript SPA. This keeps operational complexity minimal for local reproducibility and Docker deployment while preserving strict internal module boundaries:

```text
+-----------------------------------------------------------------------+
|                       React + TypeScript + Vite UI                    |
|   Overview (Live) | Intake (P1) | Sandbox (P2) | PRDs (P3) | Eval (P6)|
+-----------------------------------+-----------------------------------+
                                    | HTTPS / JSON (CORS-restricted)
                                    v
+-----------------------------------------------------------------------+
|                        FastAPI Control Plane                          |
|  RequestContextMiddleware (X-Request-ID) -> Global Exception Envelope |
|  API Layer (app/api/v1/) -> RBAC & Approval Guards (Phase 4)          |
+-----------------------------------+-----------------------------------+
                                    |
        +---------------------------+---------------------------+
        v                           v                           v
+---------------+         +-------------------+       +-----------------+
| Agent Engine  |         | Domain Services   |       | Repositories    |
| (app/agent/)  |         | (app/services/)   |       | (app/repos/)    |
| Bounded loop  |         | Cases, PRDs,      |       | Typed SQLAlchemy|
| LLM Provider  |         | Follow-ups, KB    |       | 2.x queries     |
+-------+-------+         +---------+---------+       +--------+--------+
        |                           |                          |
        v                           v                          v
+-------------------------------+   +-----------------------------------+
| Typed Tool Registry           |   | SQLite (resolveai.db) via Alembic |
| (app/tools/)                  |   | Persistent workflow & audit state |
| - Read/search sandbox code    |   +-----------------------------------+
| - Query sandbox DB/logs       |
| - Propose & apply sandbox     |   +-----------------------------------+
|   patches (path-confined)     |   | Isolated Engineering Sandbox      |
| - Run sandbox pytest          |-->| (sandbox/collection_app/)         |
| - Create GitHub PR (gated)    |   | Target app, seed data, tests      |
+-------------------------------+   +-----------------------------------+
```

---

## 2. Trust Boundaries & Safety Controls

1. **LLM vs. Deterministic Backend Boundary**
   - The LLM proposes classifications, clarifying questions, hypotheses, patches, and PRDs.
   - Deterministic Python backend code enforces state transitions, schema validation (Pydantic v2), loop iteration caps, token/latency logging, RBAC permissions, and human approval gates.
2. **Control Plane vs. Engineering Sandbox Boundary**
   - Tools operating on code, logs, and tests are strictly confined via canonical path resolution to `sandbox/` (`Path.resolve().is_relative_to(SANDBOX_ROOT)`).
   - No unrestricted shell access (`shell=True` forbidden) and no arbitrary host filesystem access.
   - ResolveAI's own `backend/` and `frontend/` directories are read-protected/write-protected from autonomous patching tools.
3. **Human-in-the-Loop Approval Boundary**
   - Sensitive actions—creating external GitHub Pull Requests, finalizing PRD approvals, overriding compliance/configuration policies, or closing disputed cases—require explicit approval records persisted in the database before execution.
4. **Provider Availability & Integrity Boundary**
   - When the Gemini API is unavailable, rate-limited, or unconfigured, the backend fails safely with structured errors and never fabricates tool results, test output, or PR URLs.
5. **Secrets & Repository Boundary**
   - API keys (`GEMINI_API_KEY`, `GITHUB_TOKEN`) live strictly in untracked `.env` files or environment variables and are never serialized in API responses or structured logs.

---

## 3. Request, Error & Logging Conventions (Implemented in Phase 0)

- **Response Envelope (`ApiResponse[T]`)**:
  ```json
  {
    "status": "success | error",
    "data": { "...": "..." },
    "error": { "code": "...", "message": "...", "details": null },
    "meta": { "request_id": "uuid", "timestamp": "ISO-8601 UTC" }
  }
  ```
- **Request Correlation**: `RequestContextMiddleware` reads or generates `X-Request-ID`, injects it into a `contextvars.ContextVar`, attaches it to every JSON log line, and echoes it in the response header and `meta.request_id`.
- **Health Probes**:
  - `GET /api/v1/health/live`: Process liveness without external I/O.
  - `GET /api/v1/health/ready`: Executes `SELECT 1` against SQLite, measures query latency, and returns `503 Service Unavailable` with `DATABASE_UNAVAILABLE` if unreachable.

---

## 4. Planned Data Model & Ownership Boundaries

**Phase 0 Implementation Scope**: Only `roles`, `users`, and `audit_events` are migrated in Phase 0. The remaining 12 entity groups below are documented here as the target schema for Phases 1–6.

### Entity Overview & Phase Ownership

| Entity / Table(s) | Phase | Owning Module | Purpose |
| :--- | :--- | :--- | :--- |
| `roles`, `users` | Phase 0 | `core` / `auth` | RBAC roles (`admin`, `engineer`, `product_manager`, `stakeholder`, `viewer`) and actor identities. |
| `audit_events` | Phase 0 | `core` / `audit` | Append-only governance & system event trail (`actor_id`, `action`, `entity_type`, `entity_id`, `request_id`). |
| `cases` | Phase 1 | `services/cases` | Top-level work item representing a problem intake, status, severity, owner, and current classification. |
| `conversations`, `messages` | Phase 1 | `services/conversations` | Multi-turn intake/investigation threads linked 1:N to `cases`, preserving prior user answers across sessions. |
| `classification_history` | Phase 1 | `services/classification` | Versioned classification records (`bug`, `new_feature`, `enhancement`, `config_operational`, `duplicate`) with rationale, confidence, and evidence links. |
| `evidence` | Phase 1–2 | `services/evidence` | Structured pointers to logs, DB query snapshots, code snippets, reproduction outputs, and stakeholder statements. |
| `agent_runs` | Phase 1 | `agent/orchestrator` | Bounded execution records per agent turn: model name, prompt version, latency_ms, input/output tokens, stop reason. |
| `tool_execution_records` | Phase 1–2 | `tools/registry` | Audited tool calls (`tool_name`, validated input JSON, output/error JSON, execution duration, `is_mock=False`). |
| `knowledge_records`, `knowledge_versions` | Phase 4 | `services/knowledge` | Business rules, historical bugs, historical PRDs, and conflict/staleness flags with version history. |
| `prds`, `prd_versions` | Phase 3 | `services/prds` | Immutable versioned PRDs (problem statement, users, alternatives, acceptance criteria, metrics, open questions). |
| `requirement_conflicts` | Phase 3 | `services/prds` | Contradictory stakeholder requirements linked to `cases`/`prds`, resolution status, and deciding actor. |
| `approvals` | Phase 3–4 | `services/approvals` | Explicit human approval/rejection decisions gating PRs, PRD sign-off, and policy changes. |
| `engineering_tickets` | Phase 3 | `services/tickets` | Actionable breakdown items linked to `cases` and `prd_versions`, including blockers and dependencies. |
| `follow_ups` | Phase 4 | `services/followups` | Scheduled/pending stakeholder follow-ups, validation checks, and reopening triggers. |
| `evaluation_runs` | Phase 6 | `evaluations` | Automated scenario test runs capturing pass/fail assertions, latency, and behavioural scores. |

### Planned Entity Relationships

- `Role (1) <--- (N) User`: Every user has one primary role (`RESTRICT` on role delete).
- `User (1) <--- (N) AuditEvent`: Optional `actor_id` (`SET NULL`) for system vs. human actions.
- `Case (1) <--- (N) Conversation (1) <--- (N) Message`: Preserves multi-turn context across reloads.
- `Case (1) <--- (N) ClassificationHistory`: Preserves full reclassification history when new evidence invalidates an earlier classification (e.g., Scenario 3).
- `Case (1) <--- (N) Evidence`: Evidence items referenced by `classification_history`, `agent_runs`, and `prds`.
- `Conversation (1) <--- (N) AgentRun (1) <--- (N) ToolExecutionRecord`: Traces every LLM decision and deterministic tool execution.
- `Case (1) <--- (N) PRD (1) <--- (N) PRDVersion`: Tracks draft -> challenged -> stakeholder-approved PRD iterations.
- `PRD (1) <--- (N) RequirementConflict`: Records contradictory stakeholder inputs (Scenario 4) until resolved.
- `Case (1) <--- (N) Approval`: Generic polymorphic or typed foreign-key gate (`target_type`, `target_id`, `approver_id`, `decision`).
- `Case (1) <--- (N) EngineeringTicket`: Links actionable engineering work (and ticket-to-ticket dependencies) to approved PRDs or escalated bugs.
- `Case (1) <--- (N) FollowUp`: Tracks reminders, resolution validation checks, and post-closure reopenings.
- `KnowledgeRecord (1) <--- (N) KnowledgeVersion`: Enables superseding outdated rules and tracking human feedback.
