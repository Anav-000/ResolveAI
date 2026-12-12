# ResolveAI — Autonomous Product & Engineering Agent

ResolveAI is an AI-native platform designed to accept ambiguous natural-language business and operational problems, autonomously gather context, classify requests with evidence, investigate issues in an isolated engineering sandbox, propose and validate fixes (including real test execution and GitHub PR workflows), manage product requirements/PRDs, and track ownership through closure.

> **Current Stage:** **Phase 1 — Intelligent AI Agent & Persistent Memory** (Persistent cases, conversations, evidence, classification history, Gemini provider abstraction, bounded tool-calling orchestrator, initial 9-tool registry, sample sandbox knowledge, and functional AI Workspace & Cases UI). See [docs/IMPLEMENTATION_STATUS.md](docs/IMPLEMENTATION_STATUS.md).

---

## Repository Structure

```text
ResolveAI/
  backend/         # FastAPI + SQLAlchemy 2.x + Alembic + Pydantic v2 + google-genai
  frontend/        # React + TypeScript + Vite + Tailwind CSS + Vitest
  sandbox/         # Isolated fictional collection management app (implemented in Phase 2)
  evaluations/     # Behavioural datasets & evaluation outputs (implemented in Phase 6)
  docs/            # Architecture, traceability, decisions, scenarios, limitations, status
  scripts/         # Helper scripts for setup and verification
```

---

## Prerequisites

- **Python** 3.11+ (verified on Python 3.13.5)
- **Node.js** 20+ and **npm** 10+ (verified on Node v22.17.1, npm 10.9.2)
- **Gemini API Key** configured in `backend/.env` (`GEMINI_API_KEY`) for live AI execution

---

## Local Setup (Windows PowerShell)

### 1. Environment Configuration

Copy the example environment files and populate `GEMINI_API_KEY` in `backend/.env`:

```powershell
Copy-Item .env.example .env
Copy-Item backend\.env.example backend\.env
Copy-Item frontend\.env.example frontend\.env
```

Never commit `.env` files or secrets to Git. Model selection is configurable via `GEMINI_MODEL` (default: `gemini-3.5-flash-lite`) without modifying source code.

### 2. Backend Setup & Database Migration

```powershell
# Create project-specific virtual environment
python -m venv backend\.venv

# Install Python dependencies (includes google-genai==3.9.0)
backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt

# Apply Alembic migrations (creates/updates backend/resolveai.db)
Set-Location backend
.\.venv\Scripts\alembic.exe upgrade head
Set-Location ..
```

### 3. Frontend Setup

```powershell
Set-Location frontend
npm install
Set-Location ..
```

---

## Running the Application

### Start Backend API

```powershell
Set-Location backend
.\.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8000 --reload
```

- Liveness probe: `http://127.0.0.1:8000/api/v1/health/live`
- Readiness probe (real DB check): `http://127.0.0.1:8000/api/v1/health/ready`
- Provider status (no secrets exposed): `http://127.0.0.1:8000/api/v1/provider/status`
- OpenAPI Swagger UI: `http://127.0.0.1:8000/docs`

### Start Frontend UI

```powershell
Set-Location frontend
npm run dev
```

- Frontend URL: `http://127.0.0.1:5173`

### Stopping the Application

Press `Ctrl+C` in each terminal running `uvicorn` and `vite`.

---

## Running Verification & Tests

### Backend Tests

```powershell
Set-Location backend
.\.venv\Scripts\pytest.exe
```

### Frontend Checks (Lint, Typecheck, Tests, Production Build)

```powershell
Set-Location frontend
npm run lint
npm run typecheck
npm run test
npm run build
```

---

## Documentation Index

- [Architecture & Data Model](docs/ARCHITECTURE.md)
- [Requirements Traceability Matrix](docs/REQUIREMENTS_TRACEABILITY.md)
- [Architecture Decision Log](docs/DECISION_LOG.md)
- [Mandatory Demo Scenarios](docs/DEMO_SCENARIOS.md)
- [Known Limitations](docs/KNOWN_LIMITATIONS.md)
- [Implementation Status](docs/IMPLEMENTATION_STATUS.md)
