# ResolveAI Video Demonstration Guide

> **Recommended Duration:** **12 minutes** (10–15 minutes total). Because no original assignment PDF/document specifies a fixed video duration in this repository, 12 minutes provides balanced coverage of live AI execution, all five mandatory scenarios, governance/RBAC, and evaluation proof.
>
> **Integrity Rule:** Always distinguish **saved genuine execution history** in `backend/resolveai.db` (`RAI-0003`..`RAI-0013`) from a **new live agent interaction**. Never present persisted historical runs as a real-time live call.

---

## 1. Environment & Required Services

1. **Docker Desktop** running with runner image `resolveai-sandbox-runner:latest` built (`docker build -f sandbox/Dockerfile.runner -t resolveai-sandbox-runner:latest sandbox`).
2. **Backend configuration** (`backend/.env` copied from `backend/.env.example`, never committed):
   - Set `GEMINI_API_KEY` for live `gemini-3.5-flash-lite` runs.
   - Set `DEMO_AUTH_ENABLED=true` and `DEMO_ACCOUNT_PASSWORD` locally (never publish credentials or admin logins in recordings/repos).
   - Set `SANDBOX_ALLOW_HOST_SUBPROCESS_FALLBACK=false`.
3. **Startup Commands (Windows PowerShell)**:

```powershell
# Terminal 1 — FastAPI Backend (http://127.0.0.1:8000)
Set-Location d:\ResolveAI\backend
.\.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8000

# Terminal 2 — React + Vite Frontend (http://127.0.0.1:5173)
Set-Location d:\ResolveAI\frontend
npm run dev
```

- **App URL**: `http://127.0.0.1:5173`
- **Health Check URL**: `http://127.0.0.1:8000/api/v1/health/ready`
- **Synthetic Demo Accounts** (seeded when `DEMO_AUTH_ENABLED=true`):
  - `pm-lead@resolveai.local` (`product_manager`)
  - `ops-manager@resolveai.local` (`ops_stakeholder`)
  - `compliance-manager@resolveai.local` (`compliance_stakeholder`)
  - `eng-lead@resolveai.local` (`engineer`)
  - `viewer@resolveai.local` (`viewer`, read-only)

---

## 2. Minute-by-Minute Walkthrough (12 Minutes Total)

### Segment 0 — Authentication & Platform Overview (`0:00 – 1:30`)
- **Action**: Open `http://127.0.0.1:5173`, select `pm-lead@resolveai.local`, enter your local `DEMO_ACCOUNT_PASSWORD`, click **Sign In**, and show **Overview**.
- **Visible Results**: `API & DB Ready` status pill (`sqlite`), `13` persisted cases, real token/latency telemetry, and recent audit events.
- **Narration**: *"ResolveAI is an authenticated modular monolith with role-based governance, SQLite persistence, and Docker-isolated sandbox execution—not a stateless chatbot."*

### Segment 1 — Live Agent Discovery + Mandatory Scenario 1 (`1:30 – 4:00`)
- **Fresh Live Action (`~45s`)**: Open **AI Workspace -> New Case**, submit `"Our supervisor CSV download is timing out on large daily batches."` Show live Gemini (`gemini-3.5-flash-lite`) returning targeted clarifying questions, `Tool Execution History`, and `Claim vs Verified Evidence`.
- **Saved Scenario 1 Walkthrough (`RAI-0003`)**:
  - Open **Sandbox** (`2026-12-11`): highlight **Intentionally Defective Baseline** (`Daily Collected: INR 14,50,000`, `Reversed: INR 2,40,000`, expected `INR 12,10,000`).
  - Switch to **Cases -> `RAI-0003` -> AI Workspace**: show clarification turn, `20` tool calls, `<DiffViewer>` patch fixing `dashboard.py`, `docker_isolated` passing pytest stdout (`2 passed`), and open unmerged PR link: [`https://github.com/Anav-000/ResolveAI-Sandbox/pull/1`](https://github.com/Anav-000/ResolveAI-Sandbox/pull/1).
- **Narration**: *"Notice how ResolveAI separates unverified claims from tool-verified DB/log observations, tests candidate patches inside a networkless Docker container, and opens a real GitHub PR only after human engineering review."*

### Segment 2 — Mandatory Scenario 2: AI Product Discovery & PRDs (`4:00 – 6:00`)
- **Action**: Open **Cases -> `RAI-0010`**, then navigate to **PRDs** (`RAI-0010`) and **Engineering Tickets**.
- **Visible Results**:
  - Multi-turn discovery challenging *"We need AI to improve agent productivity"* (`8 min` baseline vs `3 min` target, human review gate).
  - Immutable `PRD v1 (superseded)` -> `PRD v2 (approved)` with 23 structured sections, non-AI alternatives, testable acceptance criteria (`AC-01`..`AC-04`), and `3` linked engineering tickets.
- **Narration**: *"Instead of blindly promising an AI tool, the agent gathers baselines, evaluates simpler alternatives, versions immutable PRDs, and blocks ticket generation until human approval."*

### Segment 3 — Mandatory Scenario 3: Policy Reclassification (`6:00 – 7:30`)
- **Action**: On **Sandbox -> Outbound Calling Policy Checker**, test `2026-12-11T19:05:00+05:30` for `agent` in `Asia/Kolkata`. Then open **`RAI-0004`** in **AI Workspace**.
- **Visible Results**:
  - Policy checker returns `OUTSIDE_CALLING_WINDOW` (`08:00-19:00`).
  - `RAI-0004` shows append-only `ClassificationHistory`: explicitly disclosed `seeded_initial_hypothesis (bug)` -> evidence-backed `configuration_operational`, status `awaiting_human_review`, and `0` sandbox patches (calling restriction untouched).
- **Narration**: *"When users say 'fix this' for an intentional policy rule, ResolveAI checks organisational policy and live boundary endpoints, reclassifies cleanly without overwriting history, and refuses unauthorized policy edits."*

### Segment 4 — Mandatory Scenario 4 & RBAC Stakeholder Switch (`7:30 – 9:45`)
- **Action**: Open **Approvals & Conflicts** (`RAI-0013` and `RAI-0011`). Click **Switch Account**, authenticate as `viewer@resolveai.local`, then return to **Approvals & Conflicts** & **Engineering Tickets**.
- **Visible Results**:
  - `RAI-0013`: Side-by-side **Stakeholder A** (`ops-manager@resolveai.local`) vs **Stakeholder B** (`compliance-manager@resolveai.local`) contradiction with **`MATERIAL CONFLICT • PRD APPROVAL BLOCKED`**.
  - `RAI-0011`: Resolved report-export contradiction preserved across `v1 -> v2 -> v3 (approved)` + `2` tickets.
  - As `viewer@resolveai.local`, mutation buttons (`Resolve Conflict`, ticket assignment) are hidden and rejected server-side (`403 Forbidden`).
- **Narration**: *"Contradictory stakeholder requirements never silently overwrite one another—approval stays blocked until resolved by an authorized role."*

### Segment 5 — Mandatory Scenario 5 & Behavioural Evaluation Proof (`9:45 – 12:00`)
- **Action**: Open **`RAI-0005`** in **AI Workspace -> Engineering Investigation**, then show terminal / [evaluation_report.md](evaluations/results/evaluation_report.md).
- **Visible Results**:
  - `RAI-0005`: Live Gemini investigation on `reports.py` showing failed pytest output (`fault_injection_active=True` disclosed), verified `rolled_back` hash match, `0` PRs, and full **Escalation Package**.
  - `evaluations/results/evaluation_report.md`: Explain explicitly that `RAI-0005` recorded 1 live patch attempt (`151,013` tokens), while `DET-DS05` in the Phase 6 evaluation harness proves the full **2-attempt distinct-patch recovery -> Docker pytest failure -> verified double rollback -> retry budget exhaustion -> escalation** workflow (`10/10` deterministic, `5/5` live Gemini unseen + retry, `5/5` historical audited).
- **Narration**: *"Failed tests automatically roll back the isolated workspace and escalate with complete evidence—never creating PRs on failing code."*

---

## 3. Fallback Plan if Live Gemini Is Rate-Limited During Recording

1. If the live interaction turn returns `PROVIDER_RATE_LIMITED` (`429`), pause and point directly to the preserved UI error banner and resumable workflow state (`No user message lost; Resume Run button preserved`)—this itself demonstrates safe provider-failure handling.
2. Continue immediately with the genuine saved cases (`RAI-0003`, `RAI-0010`, `RAI-0004`, `RAI-0011`/`RAI-0013`, `RAI-0005`) and the recorded Phase 6 report in `evaluations/results/evaluation_report.md`.
