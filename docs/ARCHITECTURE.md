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

---

## 5. Phase 1 Agent, Provider, Context & Failure Recovery Design

### Provider Selection & Model Configuration
- Configured via `LLM_PROVIDER` (`gemini`) and `GEMINI_MODEL` (default `gemini-3.5-flash-lite`) in environment settings without source code edits.
- Uses official `google-genai==3.9.0` SDK wrapped behind `LLMProvider` (`app/agent/provider.py`), preserving raw `types.Content` (`thought_signature`) across multi-turn tool calls.
- Supports configurable timeout (`LLM_TIMEOUT_SECONDS`), bounded retries (`LLM_MAX_RETRIES`) with exponential backoff for transient 429/5xx/timeouts, and explicit error mapping (`PROVIDER_NOT_CONFIGURED`, `PROVIDER_AUTH_ERROR`, `PROVIDER_RATE_LIMITED`, `PROVIDER_TIMEOUT`, `PROVIDER_MODEL_UNAVAILABLE`, `PROVIDER_BAD_REQUEST`, `PROVIDER_INVALID_RESPONSE`, `PROVIDER_UNAVAILABLE`).
- Never silently falls back to `DeterministicFakeProvider` in production; `DeterministicFakeProvider` is strictly for automated tests.
- `GET /api/v1/provider/status` reports configuration and optional live `generateContent` availability without exposing API keys.

### Agent Loop & Concurrent Execution Protection
- `AgentOrchestrator.run_turn` (`app/agent/orchestrator.py`) acquires an atomic DB concurrency lock (`Case.active_run_id` + optimistic `Case.version` check -> `409 CONCURRENT_AGENT_RUN` on conflict) and releases it in `finally`.
- Enforces `AGENT_MAX_ITERATIONS` (8; `18` for engineering), `AGENT_MAX_TOOL_CALLS` (12; `26` for engineering), `AGENT_MAX_DURATION_SECONDS` (90s), `AGENT_MAX_TOKENS_PER_RUN` (100,000 tokens with safe resumable persistence via `stop_reason="token_budget_reached"`), and repeated identical tool call prevention (`seen_tool_signatures`).
- Compacts older `role="tool"` payloads beyond the latest 2 turns while keeping `role="model"` entries (`raw_provider_payload` / Gemini `thought_signature`) untouched, strips redundant Pydantic schema `"title"` keys, and omits redundant intake context tools during engineering runs.
- Tracks real `prompt_tokens`, `completion_tokens`, `total_tokens`, `latency_ms`, `iterations`, `tool_calls_count`, and `stop_reason` on `AgentRun`.

### Context Management & Prompt Injection Defense
- `build_agent_context` (`app/agent/context_builder.py`) combines immutable `original_request`, persisted `context_summary`, `established_facts`, `missing_info`, `assumptions_challenged`, `classification_history`, recent `evidence`, and bounded recent `messages` (`CONTEXT_MAX_MESSAGES`, `CONTEXT_MAX_CHARS`).
- Wraps user messages and retrieved knowledge/evidence in `<UNTRUSTED_USER_CONTENT>` / `<RETRIEVED_DATA>` delimiters and instructs the model to treat them strictly as data, never as system instructions.

### Tool Execution Trust Boundaries
- `ToolRegistry` (`app/tools/registry.py`) restricts execution to 9 allowlisted Phase 1 tools (`get_case_context`, `search_knowledge`, `search_similar_cases`, `record_evidence`, `update_classification`, `update_case_context`, `request_clarification`, `mark_context_sufficient`, `request_human_review`).
- Every call checks trusted actor permissions (`ROLE_PERMISSIONS` from `app/core/identity.py`), validates Pydantic v2 input schemas, redacts sensitive argument keys (`api_key`, `token`, `secret`, `password`, `authorization`), and persists a `ToolExecutionRecord` (`is_mock=False`).

### Classification, State Machine & Failure Recovery
- Classification is restricted to `bug`, `new_feature`, `enhancement`, `configuration_operational`, `duplicate`, plus `unclassified` prior to sufficient context. Intentional policy restrictions map to `configuration_operational` (e.g., `subtype="intentional_compliance_policy"`).
- `ClassificationHistory` is strictly append-only.
- `app/services/workflow.py` enforces `ALLOWED_TRANSITIONS` and blocks the LLM from setting `RESOLVED`.
- User messages and prior case state are committed BEFORE invoking the LLM. If a provider error occurs, the failed `AgentRun` is recorded, user data remains intact, and `POST /api/v1/cases/{case_id}/runs` enables clean retry/recovery.

### Temporary Authentication Limitation
- Replaced in Phase 4 by genuine server-validated authentication (`POST /api/v1/auth/login`, `/auth/me`, `/auth/logout`, `/auth/demo-accounts`). Legacy `X-ResolveAI-Actor` headers are explicitly rejected with `403 SPOOFED_ACTOR_REJECTED`.

---

## 6. Phase 2 Engineering Sandbox, Isolation & Failure Recovery Design

### Per-Case Isolated Workspace & Path Confinement
- Each case investigation receives a dedicated isolated copy under `backend/workspaces/<ref>_<case_id>/sandbox` (`EngineeringWorkspace`), leaving the baseline `sandbox/` and ResolveAI's `backend/`/`frontend/` untouched.
- `resolve_confined_path()` canonicalizes every file path, rejects absolute paths, `..` traversal, and symlink escapes.
- Modifiable files are restricted strictly to `MODIFIABLE_SOURCE_FILES` (`dashboard.py`, `payments.py`, `reports.py`, `models.py`, `api.py`). `tests/` and compliance calling rules (`calling.py`, `config.py`) are immutable and verified by SHA-256 hash before patching and testing (`IMMUTABLE_TESTS_MODIFIED`).

### Patch Validation & Test Runner Isolation
- Candidate edits (`propose_patch`) validate target uniqueness, max changed files (`3`), max patch size (`32 KB`), max file size (`64 KB`), and Python AST safety (`validate_python_ast` blocks disallowed imports like `os`/`subprocess`/`socket`, `eval`/`exec`/`open`, and dunder escapes). AST validation is defense-in-depth syntax/import screening, **not** execution isolation.
- `run_workspace_tests()` builds and executes candidate test suites inside the non-root container image `resolveai-sandbox-runner:latest` (`sandbox/Dockerfile.runner`, UID `10001`) with `--network=none`, `--cap-drop=ALL`, `--security-opt=no-new-privileges`, `--read-only` rootfs, `--tmpfs /tmp:rw,noexec,nosuid,size=64m`, `--pids-limit=128`, `--memory=256m`, `--cpus=1.0`, `-v <sandbox>:/work/sandbox:ro`, zero host secrets in env, and `docker rm -f` cleanup on timeout (`docker_isolated`).
- Host subprocess execution of AI-generated Python is **disabled by default** (`SANDBOX_ALLOW_HOST_SUBPROCESS_FALLBACK=false`): when Docker daemon or runner image is unavailable, `run_workspace_tests()` fails closed with `DOCKER_ISOLATION_UNAVAILABLE` rather than running untrusted code on the host.

### Failed-Test Recovery, Git Branching & PR Approval Gate
- If any candidate patch fails `pytest` or times out, `run_sandbox_tests` automatically restores the pre-patch byte snapshot (`rollback_snapshot`), verifies `post_rollback_hash == pre_patch_hash`, records `rolled_back`, blocks PR creation, and prevents duplicate identical patch proposals.
- Bounded to `SANDBOX_MAX_PATCH_ATTEMPTS=2` attempts and `AGENT_MAX_TOKENS_PER_RUN=100000` per turn; exhausting attempts or budgets persists complete state for escalation or resumption.
- Passing tests allow `request_engineering_review`, which clones the dedicated sandbox remote `Anav-000/ResolveAI-Sandbox` (`main` baseline when configured, stripping credentials from `.git/config`), verifies the baseline matches `BASELINE_SANDBOX_ROOT`, commits ONLY `MODIFIABLE_SOURCE_FILES` under `sandbox/` on `resolveai/fix-<ref>-<patch>`, records the real commit SHA, and gates `create_github_pr_if_configured()` behind explicit human approval (`EngineeringReview.approval_status == "approved"`) and passing tests. Pull requests are never auto-merged.

---

## 7. Phase 3 Product Management, Immutable PRDs & Conflict Governance

### Persistent Product Models & Optimistic Concurrency
- `ProductRequirement` (`product_requirements`): tracks case-level product objective, owner, contributing stakeholder identities, lifecycle status, current PRD pointer, and optimistic concurrency `version`.
- `PRDVersion` (`prd_versions`): immutable `StructuredPRDSchema` snapshots (`1..N`, `previous_version_id` chain) covering all 23 sections including `alternative_solutions`, testable `acceptance_criteria`, explicit `baseline_metrics` (`user_provided` / `unknown` — never `proposed_target`), `success_metrics`, `open_questions`, `agreed_decisions`, `evidence_references`, and `unresolved_material_gaps`.
- `RequirementDecision` (`requirement_decisions`): preserves agreed stakeholder commitments with `stakeholder_identity`, `source_message_id`, and explicit `superseded_by_decision_id` pointers rather than silent overwrites.
- `RequirementConflict` (`requirement_conflicts`): captures direct semantic contradictions across stakeholders (`existing_statement` vs `conflicting_statement`, both stakeholder identities, source message IDs, business/technical implications, resolution options, `severity`, `resolution_status`, and `approved_resolution`).
- `Approval` (`approvals`): immutable history of version-bound human approval decisions (`pending`, `approved`, `rejected`, `changes_requested`, `invalidated`). Material PRD revisions automatically mark prior `pending`/`approved` records `invalidated`.
- `EngineeringTicket` (`engineering_tickets`): idempotent actionable implementation tasks (`UniqueConstraint("prd_version_id", "idempotency_hash")`) generated strictly from human-approved, conflict-free PRD versions and assigned initially to `unassigned_engineering_queue`.

### Product Tools, Multi-Stakeholder Identity & Workflow Gates
- `ToolRegistry` exposes 10 permission-checked Phase 3 tools when a case is in `PRODUCT_TOOL_STATUSES` and blocks duplicate `generate_prd` / back-to-back `revise_prd` calls inside the same `agent_run_id`.
- `authenticate_bearer_actor()` validates signed HS256 JWT Bearer tokens against persisted active `users`, `roles`, and non-revoked `auth_sessions` records, and `enforce_case_access()` isolates `visibility="restricted"` cases (preventing IDOR across list, detail, investigation, product, ticket, and resolution routes).

---

## 8. Phase 4 Security, Ownership, Follow-ups, Knowledge Versioning & Continuous Learning

### Authentication, Sessions & RBAC
- Passwords are hashed using per-user cryptographic salt `scrypt` (`app/core/security.py`) and verified in constant time (`hmac.compare_digest`).
- `POST /api/v1/auth/login` verifies credentials, creates an `AuthSession` (`jti`, `expires_at`), and returns a signed HS256 JWT (`401` on invalid credentials, inactive accounts, expired tokens, or revoked tokens).
- `GET /api/v1/auth/demo-accounts` exposes synthetic non-admin demo accounts (`ops-manager`, `compliance-manager`, `pm-lead`, `eng-lead`, `viewer`) strictly when `DEMO_AUTH_ENABLED=true` and `ENVIRONMENT != "production"`, authenticating through the same real `/api/v1/auth/login` flow.

### Ticket Lifecycle, Follow-ups & Resolution Validation
- `EngineeringTicket` (`engineering_tickets`) tracks `owner_identity`, `assignee_id` (verified active internal `User`), `due_at`, `blocked_by_ticket_ids_json`, `progress_notes_json`, `completion_evidence`, and immutable `TicketStatusHistory` transitions (`open -> assigned -> in_progress -> blocked/in_review -> completed -> reopened`). Completion is blocked (`409 UNRESOLVED_TICKET_DEPENDENCY` / `422 COMPLETION_EVIDENCE_REQUIRED`) unless dependencies are completed/cancelled and evidence is provided.
- `FollowUp` & `InAppNotification` (`UniqueConstraint("dedup_key")`) power deterministic follow-up evaluation (`evaluate_due_follow_ups(as_of=...)`) and a FastAPI `lifespan` async background loop (`ENABLE_BACKGROUND_FOLLOWUP_WORKER=true`), capping reminders at `escalation_threshold` and preventing duplicate alerts across restarts.
- `ResolutionValidation` enforces a human validation gate (`AWAITING_RESOLUTION_VALIDATION -> RESOLVED`) before closure and preserves all history on `REOPENED`.

### Immutable Knowledge Versioning, Continuous Learning & Audit Telemetry
- `KnowledgeVersion` stores immutable knowledge revisions (`active`, `proposed`, `superseded`, `disputed`, `outdated`). Non-approvers cannot overwrite active business policies; proposals remain `proposed` until an authorised approver (`knowledge:approve`) resolves contradictions or activates versions.
- Human-accepted resolution validation extracts a structured summary (`problem`, `root_cause`, `outcome`, `evidence`) into `KnowledgeRecord` + `KnowledgeVersion` (`proposed` by default, or `active` when explicitly published by an authorised approver) so subsequent cases retrieve verified resolutions via provenance-aware `search_knowledge`.
- `ToolRegistry` registers 42 total tools (adding 10 Phase 4 tools for ticket context/assignment/progress/blockers, follow-up scheduling, resolution validation requests, and knowledge versioning/contradictions/learning).
- `AuditEvent` records actor identity, prior/new state, and secret-redacted details; `GET /api/v1/observability/summary` computes real DB-derived metrics across runs, tokens, latency, conflicts, approvals, patches, tickets, and follow-ups.

---

## 9. Phase 5 Enterprise Frontend Architecture

- Built with React 18, TypeScript, Vite, and Tailwind CSS using a neutral light enterprise design system (`AppShell` grouped navigation across `Operations`, `Product and Engineering`, and `Governance`).
- Zero-dependency custom renderers: [MarkdownRenderer.tsx](file:///d:/ResolveAI/frontend/src/components/MarkdownRenderer.tsx) (headings, tables, lists, fenced code blocks) and [DiffViewer.tsx](file:///d:/ResolveAI/frontend/src/components/DiffViewer.tsx) (unified `+/-` line diff).
- `LoginPage` and `Switch Account` modal authenticate strictly against `POST /api/v1/auth/login` using `sessionStorage` JWT Bearer tokens; `sandboxApi.ts` shares `requestApi` auth/401 handling; permission-aware UI disables/hides restricted mutations while backend RBAC remains authoritative.

---

## 10. Phase 6 Behavioural Evaluation Architecture

- [evaluations/dataset.json](file:///d:/ResolveAI/evaluations/dataset.json) defines 20 structured cases explicitly partitioned into `deterministic` (`10`), `live` (`5` unseen & retry runs against `gemini-3.5-flash-lite`), and `historical` (`5` read-only audits of `backend/resolveai.db`) modes.
- [evaluations/rubrics.py](file:///d:/ResolveAI/evaluations/rubrics.py) computes separate numerator/denominator aggregates per mode (never mixing deterministic and live scores) and exports sanitized artifacts (`summary.json`, `detailed_results.json`, `persisted_demo_evidence.json`, `evaluation_report.md`).

---

## 11. Phase 7 Packaged Deployment & Sandbox Runner Topology

```mermaid
flowchart LR
  Browser["User Browser (http://127.0.0.1:8080)"] -->|Same-Origin HTTP| Nginx["Frontend Container (nginx:1.27-alpine)"]
  Nginx -->|"/api/* proxy_pass"| Backend["Backend Container (python:3.13-slim, UID 10001)"]
  Nginx -->|"Static SPA /"| Dist["Built Vite Bundle"]
  Backend --> DB["Named Volume: /data/resolveai.db + /data/workspaces"]
  Backend --> SData["Named Volume: /app/sandbox/data"]
  Backend -.->|"Optional Trusted-Local Override ONLY"| Sock["/var/run/docker.sock + SANDBOX_DOCKER_HOST_WORKSPACES_DIR"]
  Sock -.-> Runner["Ephemeral Runner: resolveai-sandbox-runner (--network=none, --cap-drop=ALL, --read-only, UID 10001)"]
```

- **Default Packaged Mode** (`docker-compose.yml`): `backend` runs non-root (`10001:10001`) with **zero Docker socket mount**, `SANDBOX_USE_DOCKER_IF_AVAILABLE=false`, `SANDBOX_ALLOW_HOST_SUBPROCESS_FALLBACK=false`, and `DEMO_AUTH_ENABLED=false` by default. `backend/docker-entrypoint.sh` executes `alembic upgrade head` automatically before starting `uvicorn`. `frontend` serves static assets and reverse-proxies `/api/` same-origin to `backend:8000` (`VITE_API_BASE_URL=/`).
- **Trusted-Local Runner Override** (`docker-compose.trusted-runner.yml`): explicitly mounts `/var/run/docker.sock` and translates container workspace paths via `SANDBOX_DOCKER_HOST_WORKSPACES_DIR` so sibling `resolveai-sandbox-runner:latest` containers mount the exact per-case candidate directory read-only (`/work/sandbox:ro`). Never suitable for untrusted public multi-tenant hosting.



