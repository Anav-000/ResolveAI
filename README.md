# ResolveAI — Autonomous Product & Engineering Agent

ResolveAI is an AI-native platform that accepts ambiguous natural-language business and operational problems, gathers context dynamically, classifies requests with evidence, investigates issues in an isolated engineering sandbox, proposes and validates AST-checked patches with real `pytest` execution, stages reviewable Git branches (and GitHub PRs when configured and approved), and escalates unresolved failures with complete evidence.

> **Current Stage:** **Phase 6 — Behavioural Evaluation, Mandatory Scenarios & Assignment Acceptance** (`10/10` deterministic Docker-isolated checks, `5/5` live Gemini `gemini-3.5-flash-lite` unseen & retry checks, `5/5` audited persisted scenarios, sanitized evidence bundle under `evaluations/results/`, and `VIDEO_DEMO_GUIDE.md`). See [docs/IMPLEMENTATION_STATUS.md](docs/IMPLEMENTATION_STATUS.md).

---

## Repository Structure

```text
ResolveAI/
  backend/         # FastAPI + SQLAlchemy 2.x + Alembic + Pydantic v2 + google-genai
  frontend/        # React + TypeScript + Vite + Tailwind CSS + Vitest
  sandbox/         # Isolated fictional collection management app + seeded defects & tests
  evaluations/     # Behavioural dataset (20 cases), rubrics, evaluation runner & sanitized results
  docs/            # Architecture, traceability, decisions, scenarios, limitations, status
  scripts/         # Helper scripts for setup and verification
```

---

## Prerequisites

- **Python** 3.11+ (verified on Python 3.13.5)
- **Node.js** 20+ and **npm** 10+ (verified on Node v22.17.1, npm 10.9.2)
- **Git** (verified on 2.55.0)
- **Gemini API Key** configured in `backend/.env` (`GEMINI_API_KEY`) for live AI execution
- **Docker Desktop** running + runner image built (`docker build -f sandbox/Dockerfile.runner -t resolveai-sandbox-runner:latest sandbox`) for isolated sandbox test execution (`SANDBOX_ALLOW_HOST_SUBPROCESS_FALLBACK=false` by default)
- **GitHub Sandbox Repo Integration**: `GITHUB_TOKEN`, `GITHUB_REPO_OWNER=Anav-000`, `GITHUB_REPO_NAME=ResolveAI-Sandbox`, `GITHUB_BASE_BRANCH=main` in `backend/.env` for remote PR creation

---

## Local Setup (Windows PowerShell)

```powershell
Copy-Item .env.example .env
Copy-Item backend\.env.example backend\.env
Copy-Item frontend\.env.example frontend\.env
```

Never commit `.env` files or secrets to Git.

```powershell
# Backend setup & migrations
python -m venv backend\.venv
backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
Set-Location backend
.\.venv\Scripts\alembic.exe upgrade head
Set-Location ..

# Frontend setup
Set-Location frontend
npm install
Set-Location ..
```

---

## Running & Stopping the Application

```powershell
# Terminal 1 — Backend (http://127.0.0.1:8000)
Set-Location backend
.\.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8000 --reload

# Terminal 2 — Frontend (http://127.0.0.1:5173)
Set-Location frontend
npm run dev
```

Press `Ctrl+C` in each terminal to stop.

---

## Verification Commands

```powershell
# ResolveAI platform tests (Phase 0–4)
Set-Location backend
.\.venv\Scripts\pytest.exe

# Baseline sandbox tests (intentionally shows Bug A + Bug B failures on baseline)
Set-Location ..\sandbox
..\backend\.venv\Scripts\pytest.exe

# Frontend checks
Set-Location ..\frontend
npm run lint
npm run typecheck
npm run test
npm run build
Set-Location ..

# Phase 6 evaluation suite (deterministic, historical evidence audit, or all modes)
.\backend\.venv\Scripts\python.exe evaluations/run_evaluation.py --mode deterministic
.\backend\.venv\Scripts\python.exe evaluations/run_evaluation.py --mode all --export-evidence --live-cooldown 20
```

See [VIDEO_DEMO_GUIDE.md](VIDEO_DEMO_GUIDE.md) for the complete 12-minute walkthrough script.
