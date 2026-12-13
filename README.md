# ResolveAI — Autonomous Product & Engineering Agent

> **From ambiguous requests to verified outcomes.**

**Author:** Arnav Kumar  
**Demonstration Video:** `[Pending local recording & upload — follow VIDEO_DEMO_GUIDE.md]`

---

## Problem Statement & Solution Overview

Operational and engineering teams routinely receive vague, incomplete, or contradictory requests such as *"The collection dashboard is showing incorrect numbers"* or *"We need AI to improve agent productivity."* Traditional ticket forms either dump unstructured text on engineers or force rigid drop-downs.

**ResolveAI** is an AI-native modular monolith that accepts ambiguous natural-language problems, gathers missing context dynamically without repeating answered questions, classifies requests with append-only evidence history, investigates bugs inside an isolated engineering sandbox, proposes and verifies AST-checked fixes with real Docker-isolated `pytest` runs and approval-gated GitHub pull requests, manages versioned 23-section PRDs with stakeholder conflict resolution, and tracks ticket ownership, follow-ups, and continuous learning through validated closure.

---

## Key Capabilities

- **Autonomous Discovery & Classification**: Multi-turn context tracking, assumption challenging, append-only `ClassificationHistory` (`bug`, `new_feature`, `enhancement`, `configuration_operational`, `duplicate`), and evidence-driven reclassification.
- **Autonomous Bug Resolution & Sandbox Isolation**: Authorized DB/API/log/source inspection, issue reproduction, AST-screened candidate patches inside per-case isolated workspaces, `--network=none` non-root Docker `pytest` verification, automatic rollback on test failure, bounded retries, escalation packages, and approval-gated GitHub PRs.
- **Product Requirement & Conflict Governance**: 23-section `StructuredPRDSchema`, immutable `PRDVersion` snapshots, non-overwriting `RequirementDecision` records, cross-stakeholder `RequirementConflict` blocking, version-bound human approvals, and idempotent `EngineeringTicket` export.
- **Security, Ownership & Continuous Learning**: Scrypt + HS256 JWT sessions (`AuthSession` revocation), strict RBAC + restricted-case IDOR checks, deterministic follow-up scheduler + `InAppNotification` inbox, human resolution validation/reopening, reviewed `KnowledgeVersion` extraction, and secret-redacted `AuditEvent` observability.

---

## Architecture & Technology Stack

- **Backend**: Python 3.11+ (`3.13`), FastAPI, SQLAlchemy 2.x, SQLite (MVP), Alembic, Pydantic v2, `google-genai==3.9.0` (`gemini-3.5-flash-lite`), 42 typed backend-enforced tools.
- **Frontend**: React, TypeScript, Vite, Tailwind CSS, ESLint, Vitest (zero-dependency Markdown/table & unified diff viewers; Nginx same-origin `/api/` reverse proxy in packaged deployments).
- **Isolation & Packaging**: Dedicated non-root `sandbox/Dockerfile.runner` (`resolveai-sandbox-runner:latest`), `backend/Dockerfile`, multi-stage `frontend/Dockerfile`, `docker-compose.yml` (zero Docker socket by default), and opt-in `docker-compose.trusted-runner.yml` for local evaluation container orchestration.

For full system diagrams, data model relationships, and trust boundaries, see [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) and [docs/DECISION_LOG.md](docs/DECISION_LOG.md).

---

## Repository Structure

```text
ResolveAI/
  backend/                    # FastAPI app, Alembic migrations, 42 tools, tests, Dockerfile
  frontend/                   # React + TypeScript + Vite SPA, Nginx reverse proxy, Vitest
  sandbox/                    # Fictional collection app, Bug A/B fixtures, calling policy, Dockerfile.runner
  evaluations/                # 20-case behavioural/security dataset, rubrics, runner & results
  docs/                       # Architecture, decision log, traceability matrix, scenarios, limitations, status
  docker-compose.yml          # Default secure packaged deployment (no Docker socket mount)
  docker-compose.trusted-runner.yml  # Explicit trusted-local override enabling Docker-in-Docker-socket runner
  VIDEO_DEMO_GUIDE.md         # Timed 12-minute demonstration walkthrough & fallback guide
  .env.example                # Documented environment configuration template
```

---

## Prerequisites

- **Python 3.11+** (verified on Python `3.13.5`)
- **Node.js 20+** and **npm 10+** (verified on Node `v22.17.1`, npm `10.9.2`)
- **Git**
- **Docker Desktop / Docker Engine** (verified on `29.9.3`)
- **Gemini API Key** (`GEMINI_API_KEY`) for live AI reasoning

---

## Environment Configuration & Deployment Modes

Copy `.env.example` (and `backend/.env.example` / `frontend/.env.example` for native development). **Never commit `.env` files or secrets.**

Generate a strong authentication signing secret (`32+` random bytes):

```powershell
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

| Mode | `ENVIRONMENT` | `DEMO_AUTH_ENABLED` | Docker Socket / Runner | Notes |
| :--- | :--- | :--- | :--- | :--- |
| **Local Demonstration Mode** | `development` | `true` | Native backend + `resolveai-sandbox-runner:latest` (or explicit `docker-compose.trusted-runner.yml`) | Seeds synthetic demo accounts (`pm-lead`, `ops-manager`, `compliance-manager`, `eng-lead`, `viewer`) using `DEMO_ACCOUNT_PASSWORD`; evaluation fault injection stays `false` unless explicitly toggled per case |
| **Packaged Deployment Mode** | `deployment` | `false` | `docker-compose.yml` default (`SANDBOX_USE_DOCKER_IF_AVAILABLE=false`, zero `/var/run/docker.sock` mount) | Requires strong `AUTH_SECRET_KEY`, explicit user provisioning, same-origin Nginx reverse proxy (`/api/` -> `backend:8000`), and restricted CORS |

Key settings in `.env.example`:
- **Required for live AI**: `GEMINI_API_KEY` (configurable `GEMINI_MODEL`, default `gemini-3.5-flash-lite`, `LLM_TIMEOUT_SECONDS=30.0`, `AGENT_MAX_TOKENS_PER_RUN=100000`)
- **Required for Auth**: `AUTH_SECRET_KEY`, `AUTH_TOKEN_EXPIRE_MINUTES=480`, `DEMO_AUTH_ENABLED`, `DEMO_ACCOUNT_PASSWORD`
- **Persistent Storage**: `DATABASE_URL` (`sqlite:///./resolveai.db` native / `sqlite:////data/resolveai.db` Compose), `SANDBOX_WORKSPACES_DIR`
- **Sandbox & GitHub (Optional)**: `SANDBOX_USE_DOCKER_IF_AVAILABLE`, `SANDBOX_ALLOW_HOST_SUBPROCESS_FALLBACK=false`, `SANDBOX_DOCKER_IMAGE`, `SANDBOX_DOCKER_HOST_WORKSPACES_DIR`, `GITHUB_TOKEN`, `GITHUB_REPO_OWNER`, `GITHUB_REPO_NAME`, `GITHUB_BASE_BRANCH`, `ENABLE_BACKGROUND_FOLLOWUP_WORKER`, `VITE_API_BASE_URL`

---

## Quick Start

### Option 1 — Native Windows Setup (Recommended for Recording with Live Docker Runner)

```powershell
# 1. Configure environment (do not commit .env files)
Copy-Item backend\.env.example backend\.env
Copy-Item frontend\.env.example frontend\.env

# 2. Build sandbox runner image & setup backend
docker build -f sandbox/Dockerfile.runner -t resolveai-sandbox-runner:latest sandbox
python -m venv backend\.venv
backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
Set-Location backend
.\.venv\Scripts\alembic.exe upgrade head

# 3. Install frontend dependencies
Set-Location ..\frontend
npm install
Set-Location ..

# 4. Run Backend (Terminal 1 -> http://127.0.0.1:8000)
Set-Location d:\ResolveAI\backend
.\.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8000

# 5. Run Frontend (Terminal 2 -> http://127.0.0.1:5173)
Set-Location d:\ResolveAI\frontend
npm run dev
```

### Option 2 — Docker Compose Packaged Deployment (Same-Origin Nginx + FastAPI)

**Default Secure Packaged Mode** (no Docker socket mounted):

```powershell
Copy-Item .env.example .env
# Edit .env: set AUTH_SECRET_KEY (and GEMINI_API_KEY; set DEMO_AUTH_ENABLED=true only for local demo)
docker compose up --build -d
docker compose ps
# Open packaged app at http://127.0.0.1:8080 (reverse-proxies /api/ -> backend:8000)
```

**Trusted-Local Runner Mode** (explicit opt-in for executing `resolveai-sandbox-runner:latest` from inside the packaged backend container — never expose publicly):

```powershell
docker build -f sandbox/Dockerfile.runner -t resolveai-sandbox-runner:latest sandbox
$env:SANDBOX_HOST_WORKSPACES_DIR = "$PWD\.compose-workspaces"
New-Item -ItemType Directory -Force -Path $env:SANDBOX_HOST_WORKSPACES_DIR | Out-Null
docker compose -f docker-compose.yml -f docker-compose.trusted-runner.yml up --build -d
```

---

## Mandatory Demonstration Scenarios & Remote PR

All five mandatory scenarios are verified against persisted demonstration cases (synthetic data only) and documented in [docs/DEMO_SCENARIOS.md](docs/DEMO_SCENARIOS.md) and [VIDEO_DEMO_GUIDE.md](VIDEO_DEMO_GUIDE.md):

1. **Scenario 1 (`RAI-0003`) — Ambiguous Dashboard Bug**: *"The collection dashboard is showing incorrect numbers."* Resolves defective `INR 14,50,000` baseline (`INR 2,40,000` reversed included) to `INR 12,10,000`, passes `docker_isolated` `pytest`, and opens real unmerged GitHub PR: [`Anav-000/ResolveAI-Sandbox#1`](https://github.com/Anav-000/ResolveAI-Sandbox/pull/1).
2. **Scenario 2 (`RAI-0010`) — Ambiguous Product Requirement**: *"We need AI to improve agent productivity."* Probes `8 min` synthetic wrap-up baseline vs `3 min` target, evaluates alternatives, versions `PRD v1 -> v2 (approved)`, and exports `3` engineering tickets.
3. **Scenario 3 (`RAI-0004`) — Incorrect Initial Classification**: *"The system is not allowing agents to call customers after 7 PM. Please fix this."* Starts with explicitly disclosed `seeded_initial_hypothesis (bug)` -> inspects `08:00-19:00 Asia/Kolkata` policy/API -> reclassifies to `configuration_operational` (`awaiting_human_review`, zero unauthorized code edits).
4. **Scenario 4 (`RAI-0011` & `RAI-0013`) — Contradictory Stakeholder Requirements**: Detects material contradiction (`All agents` vs `Only managers`), blocks PRD approval (`409 UNRESOLVED_REQUIREMENT_CONFLICT`), preserves both positions, resolves into `v3 (approved)` + `2` tickets (`RAI-0011`), and shows active blocking on `RAI-0013`.
5. **Scenario 5 (`RAI-0005` & `DET-DS05`) — Failed Patch Recovery & Escalation**: `RAI-0005` demonstrates live failure (`fault_injection_active=True` disclosed), verified rollback, `0` PRs, and escalation; `DET-DS05` demonstrates the complete 2-attempt distinct-patch retry, double `docker_isolated` rollback, retry exhaustion, and escalation package.

---

## Evaluation & Automated Verification Results

Phase 6 evaluation modes are strictly separated (never conflating deterministic checks with live model accuracy) in [evaluations/results/evaluation_report.md](evaluations/results/evaluation_report.md):

- **Deterministic Evaluation Mode**: `10/10` (`docker_isolated` verified on `DET-DS01` & `DET-DS05`, RBAC/IDOR/security, calling boundaries, PRD/conflict/ticket gates, follow-ups, knowledge retrieval, resolution validation)
- **Live Gemini (`gemini-3.5-flash-lite`) Evaluation Mode**: `5/5` (`4/4` previously unseen engineering, product discovery, contradiction, and complementary update cases + `LIVE-DS05-RETRY`, `316,528` total tokens, `16,352.54 ms` avg latency, `0` failed runs with `--live-cooldown 20`)
- **Historical Persisted Evidence Audit Mode**: `5/5` (`RAI-0003`, `RAI-0010`, `RAI-0004`, `RAI-0011`/`RAI-0013`, `RAI-0005`, exported without secrets to [evaluations/results/persisted_demo_evidence.json](evaluations/results/persisted_demo_evidence.json))
- **Automated Regression Suites**: `41/41` backend `pytest` tests, `9/9` frontend `Vitest` tests, `tsc`, `eslint`, and `vite build`.

> These evaluation results reflect controlled synthetic scenarios and focused unseen cases rather than universal AI accuracy guarantees.

---

## Security, Governance & Known Limitations

- Unauthenticated requests (`401`), spoofed `X-ResolveAI-Actor` headers (`403`), viewer approval/mutation attempts (`403`), restricted-case IDOR (`403`), path traversal, test-file edits, and host Python fallback (`SANDBOX_ALLOW_HOST_SUBPROCESS_FALLBACK=false`) are rejected deterministically.
- Candidate sandbox tests run inside `--network=none`, `--cap-drop=ALL`, `--read-only`, `--user 10001:10001` containers with zero API keys/tokens injected.
- See [docs/KNOWN_LIMITATIONS.md](docs/KNOWN_LIMITATIONS.md) for SQLite concurrency limits, Gemini rate-limit/cooldown notes, token-budget post-response overshoot, completed-run trace rendering, and lexical KB retrieval scope.

---

## Documentation Links

- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) — System design, data model, agent/tool pipelines, and deployment topology
- [docs/DECISION_LOG.md](docs/DECISION_LOG.md) — Architectural decisions, rejected alternatives, and trade-offs
- [docs/REQUIREMENTS_TRACEABILITY.md](docs/REQUIREMENTS_TRACEABILITY.md) — Assignment requirement coverage matrix
- [docs/DEMO_SCENARIOS.md](docs/DEMO_SCENARIOS.md) — Mandatory scenario expectations and persisted case guide
- [docs/KNOWN_LIMITATIONS.md](docs/KNOWN_LIMITATIONS.md) — Explicit scope boundaries and operational limitations
- [docs/IMPLEMENTATION_STATUS.md](docs/IMPLEMENTATION_STATUS.md) — Phase-by-phase completion log
- [evaluations/README.md](evaluations/README.md) & [evaluations/results/evaluation_report.md](evaluations/results/evaluation_report.md) — Evaluation harness and recorded results
- [VIDEO_DEMO_GUIDE.md](VIDEO_DEMO_GUIDE.md) — 12-minute recording script and live fallback steps
