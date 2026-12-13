# Known Limitations (Phase 7)

This document accurately reflects current capabilities and boundaries after **Phase 7**:

1. **Docker Isolation Policy & Container Prerequisites**:
   - Candidate sandbox tests require the running Docker daemon (`29.9.3` verified on host) and the built runner image `resolveai-sandbox-runner:latest` (`sandbox/Dockerfile.runner`).
   - Host subprocess execution of AI-generated Python is disabled by default (`SANDBOX_ALLOW_HOST_SUBPROCESS_FALLBACK=false`), failing safely with `DOCKER_ISOLATION_UNAVAILABLE`. Automated unit tests running without Docker socket mounts explicitly opt into `sandbox_allow_host_subprocess_fallback=True` only in test configuration.

2. **GitHub Remote Pull Request Scope**:
   - Approved fixes open real pull requests against the dedicated sandbox repository (`Anav-000/ResolveAI-Sandbox`, `main` base branch) — never against the main ResolveAI platform repository and never auto-merged.
   - Scenario 1 PR `#1` (`resolveai/fix-rai-0003-f85c842b`) remains open (unmerged) at `https://github.com/Anav-000/ResolveAI-Sandbox/pull/1`.

3. **Token Overhead Across Multi-Turn Tool Loops**:
   - Stale tool-turn compaction, Pydantic `"title"` stripping, tool stage scoping, `100,000` token run budget, and single-PRD-per-run de-duplication reduce repeated token waste.
   - Cumulative usage checks happen after each Gemini `generateContent` response, so an individual step completing near `AGENT_MAX_TOKENS_PER_RUN` may overshoot the budget by up to that single response's tokens before halting cleanly with resumable state.

4. **Continuous Learning & Knowledge Retrieval Scope**:
   - Continuous learning captures validated case outcomes into reviewed `KnowledgeRecord` + immutable `KnowledgeVersion` entries (`proposed` -> human `active`); no model weight fine-tuning is performed or claimed.
   - Retrieval uses provenance-aware lexical token/tag overlap (`retrieval_method="provenance_aware_lexical_mvp"`) rather than vector embeddings; pure synonym queries without shared tokens rely on broader keyword search.

5. **Notifications & Authentication Scope**:
   - Follow-up scheduling delivers alerts to a persistent **in-app notification inbox** (`InAppNotification`) and runs an in-process async lifespan scheduler; external email or Slack connectors are not implemented.
   - Demo accounts are seeded strictly when `DEMO_AUTH_ENABLED=true` and `ENVIRONMENT != "production"`, with `admin@resolveai.local` omitted from public `/api/v1/auth/demo-accounts`. In Phase 5, the UI demo selector pre-fills the chosen demo email while still requiring explicit password entry on Sign In / Switch Account (`demo_password_hint`), avoiding hardcoded passwords in frontend bundles. Any `ENVIRONMENT=production` deployment must supply a strong random `AUTH_SECRET_KEY` and disable `DEMO_AUTH_ENABLED`.

6. **Tool Execution Trace Timing**:
   - Agent tool execution summaries, token counts, and evidence items are fetched and rendered cleanly upon completion of each bounded backend `/messages` or `/resume` call; live token-by-token / WebSocket streaming is not implemented in this phase.

7. **Original Assignment File & Multi-Attempt Live Scenario 5 Note**:
   - The original assignment specification (`AI Engg Assignment - 2026-27 (1).pdf`) was provided externally and is not present as a file inside the repository tree; requirements traceability is audited against its documented requirements (`Areas A–F`, `Sections 1–8`, `DS-01`..`DS-05`).
   - Historical case `RAI-0005` reflects a single live Gemini patch attempt (`151,013` tokens) before escalation; the complete two-attempt bounded retry + distinct patch + double-rollback exhaustion flow is verified deterministically in `DET-DS05` (inside `docker_isolated`) and separately exercised live in `LIVE-DS05-RETRY` (hitting `token_budget_reached` at `91,180` tokens after 1 patch, 3 tests, and clean escalation).
   - Running consecutive live Gemini evaluation cases without `--live-cooldown` can trigger free-tier/TPM `PROVIDER_RATE_LIMITED` (`429`) throttling; the evaluation runner uses a 20s cooldown between live runs.
   - Historical case `RAI-0004` (Scenario 3) began with an explicitly disclosed `seeded_initial_hypothesis` (`bug`) classification before live Gemini reclassified it to `configuration_operational`; Scenario 5 (`RAI-0005`, `DET-DS05`, `LIVE-DS05-RETRY`) uses an explicitly labeled evaluation-only fault-injection gate (`fault_injection_active=True`, disabled by default).
   - All sandbox business data, payments, and outbound calling restrictions (`08:00-19:00 Asia/Kolkata`) are synthetic demonstration fixtures; the AI never modifies or deploys to a live external production environment.

8. **Packaged Docker Deployment & Runner Scope**:
   - The default `docker-compose.yml` runs non-root (`UID 10001`) with no `/var/run/docker.sock` mount (`SANDBOX_USE_DOCKER_IF_AVAILABLE=false`) to avoid shipping a privileged socket configuration by default. Executing Docker-isolated candidate tests from inside the packaged backend container requires explicitly enabling `docker-compose.trusted-runner.yml` (trusted local use only; unsuitable for untrusted public multi-tenant hosting).
   - Full scalability under heavy multi-user concurrency is constrained by SQLite's single-writer lock compared with PostgreSQL.
