# Known Limitations (Phase 2)

This document accurately reflects current capabilities and boundaries at the end of **Phase 2**:

1. **Docker Daemon Unavailable in Current Host Environment**:
   - `WorkspaceManager` supports container-isolated test execution (`docker_isolated` with `--network=none`, `--cap-drop=ALL`, read-only tests mount), **however** the Docker Desktop daemon (`//./pipe/docker_engine`) was not running during Phase 2 execution.
   - Consequently, test runs executed via the `restricted_ast_validated_subprocess` fallback: Python AST validation blocks unsafe imports (`os`, `subprocess`, `sys`, `socket`, etc.) and `eval`/`exec`/`open`, test files are verified immutable via SHA-256 hash, and the subprocess runs with secrets stripped from the environment. This is explicitly documented as **restricted AST-validated subprocess isolation**, not container-grade OS isolation.

2. **GitHub Remote Pull Request Pending Credentials**:
   - `GITHUB_TOKEN`, `GITHUB_REPO_OWNER`, and `GITHUB_REPO_NAME` are not configured in `backend/.env`.
   - Therefore, approved fixes create a genuine local review branch (`resolveai/fix-...`), real commit SHA, and real Git diff in an isolated sandbox-only Git repository (`git_review`), with `integration_status = "local_branch_only_github_unconfigured"`. Remote GitHub PR creation remains pending real repository credentials.

3. **Workflow Modules Scheduled for Phases 3–7**:
   - Versioned PRDs, stakeholder conflict detection/resolution, and engineering ticket generation (**Phase 3**).
   - Full user authentication, JWT/session RBAC enforcement, follow-up automation, and full knowledge conflict resolution (**Phase 4**).
   - Behavioural evaluation suite (**Phase 6**) and Docker deployment packaging (**Phase 7**).

4. **Temporary Development Identity**:
   - `get_trusted_actor()` resolves actor identity and permissions from server configuration (`DEV_USER_EMAIL`, `DEV_USER_ROLE`); client request bodies cannot override roles.

5. **Evaluation-Only Fault Injection Mechanism**:
   - `test_evaluation_only_fault_injection_gate` is skipped by default and only triggers when `EngineeringWorkspace.fault_injection_enabled` is explicitly enabled via `POST /api/v1/cases/{id}/workspace/fault-injection` (or `RESOLVEAI_EVAL_FAULT_INJECTION=true`). It is always labeled `[EVALUATION_ONLY_FAULT_INJECTION]` and never presented as a natural AI error.
