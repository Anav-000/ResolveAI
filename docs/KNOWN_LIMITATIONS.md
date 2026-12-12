# Known Limitations (Phase 2 Integration Corrections)

This document accurately reflects current capabilities and boundaries after **Phase 2 Integration Corrections**:

1. **Docker Isolation Policy & Container Prerequisites**:
   - Candidate sandbox tests require the running Docker daemon (`29.9.3` verified on host) and the built runner image `resolveai-sandbox-runner:latest` (`sandbox/Dockerfile.runner`).
   - Host subprocess execution of AI-generated Python is disabled by default (`SANDBOX_ALLOW_HOST_SUBPROCESS_FALLBACK=false`), failing safely with `DOCKER_ISOLATION_UNAVAILABLE`. Note: unit tests running inside constrained sandbox shells without Docker socket access must opt into `sandbox_allow_host_subprocess_fallback=True` explicitly in test settings.
   - AST screening (`validate_python_ast`) provides syntax and import hygiene checks only and is never treated as a substitute for container isolation.

2. **GitHub Remote Pull Request Scope**:
   - Approved fixes open real pull requests against the dedicated sandbox repository (`Anav-000/ResolveAI-Sandbox`, `main` base branch) — never against the main ResolveAI platform repository and never auto-merged.
   - Scenario 1 PR verified open (unmerged) at `https://github.com/Anav-000/ResolveAI-Sandbox/pull/1` (`resolveai/fix-rai-0003-f85c842b`, commit `0fa99560559f59917305c6b8976049efd3395ea3`, changing only `sandbox/collection_app/services/dashboard.py`).

3. **Token Overhead Across Multi-Step Gemini Tool Loops**:
   - Compaction of stale `role="tool"` turns, stripping Pydantic schema `"title"` keys, scoping engineering tools, and tightening tool return previews reduced Scenario 5 total tokens from `151,013` to `90,751` (`-39.9%`).
   - Because Gemini `generateContent` counts full tool declarations (~10.8 KB / 17 engineering tools) + system instructions + snapshot on every sequential iteration without explicit provider context-caching, investigations taking 15+ turns still consume ~6k prompt tokens per step and pause cleanly at `AGENT_MAX_TOKENS_PER_RUN` (`100000`) for safe resumption.

4. **Workflow Modules Scheduled for Phases 4–7**:
   - Full user authentication, JWT/session RBAC enforcement, follow-up automation, ticket lifecycle updates, and full knowledge conflict resolution (**Phase 4**).
   - Additional frontend polish/integration (**Phase 5**), automated behavioural evaluation suite (**Phase 6**), and full application Docker deployment packaging (**Phase 7**).

5. **Temporary Multi-Stakeholder Identity Mechanism**:
   - Until Phase 4 session/JWT authentication is implemented, `resolve_actor_from_header()` maps an optional `X-ResolveAI-Actor` email header strictly to server-seeded active records in `users` + `roles` (defaulting to `DEV_USER_EMAIL` when omitted). Client request bodies cannot assert arbitrary roles, and unknown actors are rejected with `403 UNAUTHORISED_ACTOR`.

6. **Evaluation-Only Fault Injection & Live Browser Subagent Quota Note**:
   - `test_evaluation_only_fault_injection_gate` is skipped by default and only triggers when `EngineeringWorkspace.fault_injection_enabled` is explicitly enabled via `POST /api/v1/cases/{id}/workspace/fault-injection` (or `RESOLVEAI_EVAL_FAULT_INJECTION=true`).
   - Phase 3 frontend views (`PRDsPage`, `ApprovalsPage`, `TicketsPage`, `ProductManagementPanel`) passed ESLint, TypeScript checks, production Vite build, and 6 Vitest tests (mocked APIs); during live browser subagent inspection against `http://127.0.0.1:5173`, the `browser` subagent (`flash`) encountered `429 RESOURCE_EXHAUSTED` quota prior to capturing final live UI screenshots.
