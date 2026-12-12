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

## ADR-009: Docker-First + AST-Validated Restricted Subprocess & Dedicated Sandbox Git Repo
- **Status**: Accepted (Phase 2)
- **Context**: Docker Desktop daemon may not be running in all local review environments, and executing arbitrary model-generated Python or cloning `.git` inside restricted Windows sandboxes has security and MSYS2 lock risks.
- **Selected Approach**:
  1. `DockerRunner` (`--network=none`, `--cap-drop=ALL`, read-only tests) when Docker daemon is reachable; otherwise `restricted_ast_validated_subprocess` enforcing strict Python AST import/call allowlists, SHA-256 test immutability checks, and stripped env vars.
  2. Dedicated sandbox-only Git repository (`git_review` initialized from `BASELINE_SANDBOX_ROOT`) for fix branches/commits, ensuring platform code and `.env` secrets can never be included in a branch or PR.
  3. Context-aware tool exposure (`core`+`intake` during intake; `core`+`engineering` during investigation) plus final `role="user"` turn normalization for Gemini `generateContent`.

