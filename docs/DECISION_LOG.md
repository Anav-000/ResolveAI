# Architecture Decision Log

## ADR-001: Modular Monolith over Microservices
- **Status**: Accepted (Phase 0)
- **Selected Approach**: Modular monolith in FastAPI (`api/`, `services/`, `agent/`, `tools/`, `repositories/`).
- **Reasoning**: Avoids distributed transaction complexity while preserving strict package boundaries.

## ADR-002: SQLite + SQLAlchemy 2.x + Alembic for MVP Persistence
- **Status**: Accepted (Phase 0)
- **Selected Approach**: SQLite with WAL mode and `PRAGMA foreign_keys=ON`, managed exclusively via Alembic (`render_as_batch=True`).

## ADR-003: Custom Lightweight Tool-Calling Agent Loop over Heavy Frameworks
- **Status**: Accepted (Phase 0, Implemented in Phase 1)
- **Selected Approach**: Custom Python `AgentOrchestrator` wrapping `LLMProvider` (`GeminiProvider` / test-only `DeterministicFakeProvider`) and `ToolRegistry`.
- **Reasoning**: Provides deterministic iteration/tool/duration bounds, repeated-call loop detection, explicit permission checks at tool boundaries, and complete latency/token telemetry.

## ADR-004: Standardized API Envelope and Real Readiness Probe
- **Status**: Accepted (Phase 0)
- **Selected Approach**: Uniform `ApiResponse` (`status`, `data`, `error`, `meta`) with `X-Request-ID` propagation and `/api/v1/health/ready` running `SELECT 1`.

## ADR-005: Explicit Unimplemented Module Labeling in Frontend
- **Status**: Accepted (Phase 0, Updated in Phase 1)
- **Selected Approach**: Phases 0–1 modules (`Platform Overview`, `AI Workspace`, `Cases`) are live; Phases 2–6 modules remain explicitly labeled `Planned (Phase X)` with no fake data.

## ADR-006: Official `google-genai` SDK (`3.9.0`) & `gemini-3.5-flash-lite` Default Model
- **Status**: Accepted (Phase 1)
- **Context**: Live probing showed `gemini-2.5-flash` returned `404 NOT_FOUND` on `generateContent` for new API keys, and older SDK `1.5.0` stripped Gemini 3.x `thought_signature` fields required for multi-turn tool calls (`400 INVALID_ARGUMENT`).
- **Selected Approach**: Upgrade to `google-genai==3.9.0`, preserve `raw_provider_payload` (`types.Content`) across tool-call iterations, default `GEMINI_MODEL` to `gemini-3.5-flash-lite` (configurable via env without code changes), and have `check_availability(verify_live=True)` execute a lightweight `generate_content` probe.
- **Rejected**: Leaving outdated `gemini-2.5-flash` hardcoded or silently falling back to a fake provider on failure.

## ADR-007: Lexical Token + Tag Retrieval for Phase 1 MVP Knowledge Search
- **Status**: Accepted (Phase 1)
- **Context**: `search_knowledge` and `search_similar_cases` need deterministic, zero-external-infra retrieval over SQLite.
- **Selected Approach**: Case-insensitive tokenized overlap + phrase bonus over active `knowledge_records` and Jaccard/token overlap over `cases`.
- **Limitation**: Lexical matching does not capture pure semantic synonyms without shared tokens; vector/hybrid retrieval can be added in Phase 4 if needed.

## ADR-008: Server-Side Trusted Development Identity Until Phase 4 Auth
- **Status**: Accepted (Phase 1)
- **Context**: Full authentication/RBAC is scheduled for Phase 4, but Phase 1–2 tools require permission boundaries.
- **Selected Approach**: `get_trusted_actor()` derives actor identity and `ROLE_PERMISSIONS` strictly from server configuration (`DEV_USER_ROLE`, `DEV_USER_EMAIL`), never trusting client-supplied role claims.

## ADR-009: Fail-Closed Docker Sandbox Isolation, Remote Sandbox PR Clone, and Token Budget/Compaction
- **Status**: Accepted (Phase 2, Updated in Phase 2 Integration Corrections)
- **Context**: Host subprocess fallback cannot isolate untrusted AI-generated Python; local `git init` review snapshots fail GitHub PR creation (`unrelated histories`) against an initialized remote baseline; and unbounded multi-turn engineering loops caused Scenario 5 to consume `151,013` tokens.
- **Selected Approach**:
  1. Build dedicated non-root `sandbox/Dockerfile.runner` (`resolveai-sandbox-runner:latest`, UID `10001`) and execute pytest with `--network=none`, `--cap-drop=ALL`, `--security-opt=no-new-privileges`, `--read-only`, `--tmpfs /tmp:rw,noexec,nosuid,size=64m`, `--pids-limit=128`, `--memory=256m`, `--cpus=1.0`, `-v <sandbox>:/work/sandbox:ro`, zero host secrets, and `docker rm -f` timeout cleanup. Disable host subprocess fallback by default (`SANDBOX_ALLOW_HOST_SUBPROCESS_FALLBACK=false`), failing safely with `DOCKER_ISOLATION_UNAVAILABLE`. AST screening remains pre-execution hygiene only, never security isolation.
  2. When GitHub is configured, clone `Anav-000/ResolveAI-Sandbox` (`main`, baseline verified against local `BASELINE_SANDBOX_ROOT`, credentials stripped immediately from `.git/config`) before creating `resolveai/fix-...` branches and PRs (`github_base_branch="main"`). Keep local `git init` only when GitHub is unconfigured for offline unit tests.
  3. Reduce token overhead cleanly by compacting stale `role="tool"` turns beyond the latest 2 while preserving `role="model"` (`raw_provider_payload` / Gemini `thought_signature`), bounding tool preview sizes (full data persisted in DB), stripping Pydantic JSON Schema `"title"` keys, scoping context tools out of engineering turns, and enforcing `AGENT_MAX_TOKENS_PER_RUN=100000` with resumable saved state.
- **Rejected**: Leaving host subprocess fallback enabled by default, claiming AST validation is isolation, or dropping model `thought_signature` payloads during history trimming.

## ADR-010: Server-Validated Multi-Stakeholder Identity Header & Immutable Version-Bound PRD Approvals
- **Status**: Accepted (Phase 3)
- **Context**: Phase 3 scenarios require multiple stakeholders (`ops-manager`, `compliance-manager`, `pm-lead`) collaborating on the same case with strict RBAC and conflict preservation while Phase 4 full JWT/OAuth auth is not yet implemented.
- **Selected Approach**:
  1. `resolve_actor_from_header()` reads an optional `X-ResolveAI-Actor` email header and verifies it strictly against active `users` + `roles` rows seeded server-side (`UNAUTHORISED_ACTOR` on unknown/inactive actors, falling back to `get_trusted_actor()` when omitted). Client request bodies can never supply roles.
  2. `PRDVersion` rows are append-only (`UniqueConstraint("requirement_id", "version_number")`). Any material revision automatically marks prior `pending`/`approved` `Approval` records `invalidated`, blocking stale approvals (`STALE_PRD_VERSION`) and requiring fresh sign-off.
  3. Engineering tickets enforce `UniqueConstraint("prd_version_id", "idempotency_hash")` and require `approval_status == "approved"` plus zero unresolved material conflicts before creation.
- **Rejected**: Accepting client-specified role fields in JSON bodies, mutating existing `PRDVersion` content in place, or allowing the LLM to approve PRDs or overwrite agreed `RequirementDecision` records.

## ADR-011: Stdlib Scrypt + HS256 JWT Sessions, Deduped Follow-up Worker, and Reviewed Continuous Learning
- **Status**: Accepted (Phase 4)
- **Context**: Phase 4 requires genuine authentication/RBAC (replacing `X-ResolveAI-Actor`), IDOR protection, scheduled follow-ups without duplicate spam or external email dependencies, and non-hallucinatory continuous learning.
- **Selected Approach**:
  1. Use Python stdlib `hashlib.scrypt` + signed HS256 JWT tokens (`app/core/security.py`) backed by persisted `AuthSession` (`jti` revocation on `/auth/logout`) and active `User`/`Role` lookup, avoiding fragile external auth dependency bloat while rejecting spoofed `X-ResolveAI-Actor` headers (`403`) and missing/expired/revoked tokens (`401`).
  2. Support deterministic clock evaluation (`POST /api/v1/followups/evaluate` with optional `as_of`) plus an in-process async lifespan worker, using `InAppNotification.dedup_key` uniqueness and bounded `escalation_threshold` to eliminate duplicate alerts across restarts.
  3. Extract validated case resolutions into `KnowledgeRecord` + `KnowledgeVersion` (`status="proposed"`, requiring `"knowledge:approve"` for activation) rather than claiming fine-tuning or silently rewriting active policies.
- **Rejected**: Keeping `X-ResolveAI-Actor` header trust in production code, adding external Redis/Celery brokers for MVP follow-ups, or allowing autonomous agents to self-approve PRDs, resolutions, or policy mutations.

## ADR-012: Single General-Purpose Orchestrator & Dynamic Tool Selection vs Multi-Agent / Keyword Routing
- **Status**: Accepted (Retrospective consolidation of Phases 1–4)
- **Context**: Requests span ambiguous intake, bug patching, policy reclassification, and multi-stakeholder PRD conflict management, sometimes transitioning mid-conversation (Scenario 3).
- **Alternatives Considered**: Separate specialized LLM agents behind a keyword/regex router.
- **Selected Approach**: Single `AgentOrchestrator` with stage-aware tool exposure (`ToolRegistry`) allowing the LLM to pivot dynamically based on retrieved evidence and case state.
- **Rationale & Limitations**: Eliminates brittle keyword routing and inter-agent handoff drift; bounded by per-run iteration/token caps (`100,000` tokens).

## ADR-013: Zero-Dependency Enterprise UI Renderers vs Heavy Rich-Text/Board Libraries
- **Status**: Accepted (Phase 5)
- **Selected Approach**: Build lightweight `MarkdownRenderer` and `DiffViewer` React components inside Tailwind CSS rather than adding heavy third-party Markdown/editor/drag-and-drop bundles.
- **Reasoning**: Keeps production bundle size small (`328.89 kB` JS) and avoids CVE/supply-chain surface under deadline.

## ADR-014: Non-Conflated Three-Mode Behavioural Evaluation Harness
- **Status**: Accepted (Phase 6)
- **Context**: Combining deterministic unit/API assertions with non-deterministic live Gemini runs creates misleading accuracy percentages.
- **Selected Approach**: Report `deterministic` (`10/10`), `live` (`5/5`), and `historical` (`5/5`) results separately in `evaluations/rubrics.py` with explicit `numerator/denominator` and sanitized evidence export (`persisted_demo_evidence.json`).
- **Limitation**: Live runs remain subject to external Gemini TPM rate limits (`--live-cooldown 20`).

## ADR-015: Same-Origin Nginx Reverse Proxy & Opt-In Trusted Docker Socket Override
- **Status**: Accepted (Phase 7)
- **Context**: Exposing `/var/run/docker.sock` inside a default web-facing backend container grants host-equivalent privileges, while container-local workspace paths break host Docker bind mounts.
- **Selected Approach**: Package `frontend` as an Nginx same-origin reverse proxy (`/api/` -> `backend:8000`), keep `docker-compose.yml` non-root (`10001:10001`) with zero Docker socket by default, and isolate Docker socket + `SANDBOX_DOCKER_HOST_WORKSPACES_DIR` host-path mapping inside an explicit `docker-compose.trusted-runner.yml` override.
- **Limitation**: Public multi-tenant cloud deployments should avoid `docker-compose.trusted-runner.yml` and delegate candidate execution to remote ephemeral microVMs or isolated runner VMs.


