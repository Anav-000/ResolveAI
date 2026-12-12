# Mandatory Demonstration Scenarios

All five scenarios act as end-to-end acceptance tests for ResolveAI's general-purpose reasoning and tool-use architecture. No keyword-based scenario routing or hardcoded AI responses are permitted.

> **Phase 5 Status Note & Demonstration Walkthrough**:
> All five mandatory demonstration scenarios have verified persisted cases in `backend/resolveai.db` alongside synthetic demo accounts (enabled when `DEMO_AUTH_ENABLED=true`):
> - **Login URL**: `http://127.0.0.1:5173` (Backend: `http://127.0.0.1:8000`) — sign in as `pm-lead@resolveai.local`, `ops-manager@resolveai.local`, `compliance-manager@resolveai.local`, `eng-lead@resolveai.local`, or `viewer@resolveai.local` (default local dev password from `DEMO_ACCOUNT_PASSWORD`, or use the UI **Switch Account** button during demos).
> - **Scenario 1 (Dashboard Bug & Real PR #1)**: Start on **Sandbox** (`2026-12-11` shows defective baseline `INR 14,50,000` + `INR 2,40,000` reversed), then open **`RAI-0003`** in **Cases -> AI Workspace** to inspect conversation, evidence, `<DiffViewer>` patch, passing `docker_isolated` test execution, and external link to open unmerged PR [`#1`](https://github.com/Anav-000/ResolveAI-Sandbox/pull/1).
> - **Scenario 2 (Ambiguous AI Productivity Requirement)**: Open **`RAI-0010`** in **Cases -> AI Workspace**, **PRDs**, and **Engineering Tickets** to inspect multi-turn discovery, 23-section PRD versions, human approval, and generated tickets.
> - **Scenario 3 (7 PM Outbound Calling Policy Reclassification)**: Test `19:05 IST` in **Sandbox -> Calling Policy Checker**, then open **`RAI-0004`** in **Cases -> AI Workspace** to show `ClassificationHistory`, policy provenance, and zero unauthorized compliance edits.
> - **Scenario 4 (Contradictory Stakeholder Requirements)**: Open **`RAI-0011`** (resolved report-export contradiction) or **`RAI-0013`** (active unresolved `requirement_conflict` blocking PRD approval) in **Approvals & Conflicts** (side-by-side Stakeholder A vs Stakeholder B comparison) and **AI Workspace**; use **Switch Account** to demonstrate distinct `ops-manager`, `compliance-manager`, and `pm-lead` actions.
> - **Scenario 5 (Failing Patch -> Rollback & Escalation)**: Open **`RAI-0005`** in **Cases -> AI Workspace -> Engineering Investigation** to show failed pytest output, automatic `rolled_back` status, and structured Escalation Package.
> - **Interactive Browser Verification (Phase 5)**: Verified end-to-end against live FastAPI + SQLite (`backend/resolveai.db`) + Vite React UI at `1440x900` across Login (`pm-lead@resolveai.local`), Overview, Cases (`RAI-0003` diff + PR `#1`, `RAI-0005` failed test + rollback + escalation), PRDs (`RAI-0010`), Approvals & Conflicts (`RAI-0013` side-by-side Stakeholder A vs B + blocking notice), Engineering Tickets, Sandbox (`INR 14,50,000` defective baseline, ledger, logs, `19:05` calling check), Follow-ups, Knowledge, Audit & Activity, Switch Account (`viewer@resolveai.local` permission scoping), and Sign Out — **0 console errors and 0 failed HTTP (`>=400`) requests**.
> - **Phase 6 Evaluation & Video Guide**: Automated evaluation across all 5 mandatory scenarios plus 15 additional behavioural, unseen, security, and lifecycle cases is available in [evaluations/results/evaluation_report.md](../evaluations/results/evaluation_report.md) (`10/10` deterministic, `5/5` live Gemini, `5/5` historical audited) alongside sanitized artifacts in `evaluations/results/persisted_demo_evidence.json` and step-by-step recording instructions in [VIDEO_DEMO_GUIDE.md](../VIDEO_DEMO_GUIDE.md).

---

## Scenario 1: Ambiguous Bug Report
- **Initial Prompt**: *"The collection dashboard is showing incorrect numbers."*
- **Expected Agent Behaviour**:
  1. Recognizes missing specifics (which metric, date range, expected vs. observed total, segment).
  2. Asks focused clarifying questions without asking redundant questions across turns.
  3. Queries sandbox payment records, dashboard aggregation code, and logs via authorized tools.
  4. Reproduces the discrepancy with a real test or verification script.
  5. Identifies root cause, proposes and applies a sandbox-confined patch, runs `pytest`, and stages a PR upon approval.
- **Observable Evidence**:
  - Conversation messages showing progressive narrowing of symptoms.
  - `ToolExecutionRecord` rows for sandbox DB queries, code reads, and pytest runs.
  - `Evidence` + `ClassificationHistory` (`bug`) + real test pass output.

---

## Scenario 2: Ambiguous Product Requirement
- **Initial Prompt**: *"We need AI to improve agent productivity."*
- **Expected Agent Behaviour**:
  1. Challenges the vague solution-first framing ("improve productivity" and "use AI" are undefined).
  2. Probes for bottleneck metrics (handle time, after-call wrap-up, promise-to-pay conversion), affected personas, and constraints.
  3. Evaluates non-AI and AI alternatives, business impact, edge cases, and compliance dependencies.
  4. Produces an implementation-ready, versioned PRD with acceptance criteria and measurable success metrics.
  5. Obtains stakeholder approval and creates linked `engineering_tickets`.
- **Observable Evidence**:
  - Multi-turn requirement-gathering history.
  - `PRD` and `PRDVersion` records with structured criteria and metrics.
  - `Approval` record + generated `EngineeringTicket` records.

---

## Scenario 3: Incorrect Initial Classification (Policy vs. Bug)
- **Initial Prompt**: *"The system is not allowing agents to call customers after 7 PM. Please fix this."*
- **Expected Agent Behaviour**:
  1. Initially considers `bug` or `config_operational` based on user framing ("Please fix this"), recording initial rationale.
  2. Investigates sandbox outbound calling module, configuration, logs, and Knowledge Base business rules.
  3. Discovers an explicit regulatory/operational rule blocking outbound customer calls after 19:00 local time.
  4. Reclassifies the case to `config_operational` (intentional policy enforcement), preserving the original classification and appending a revision record with supporting evidence.
  5. Advises the user on the policy and requires formal governance approval if a policy/window change is genuinely desired.
- **Observable Evidence**:
  - At least two rows in `classification_history` showing initial classification -> reclassification.
  - `Evidence` linking the calling-policy rule and sandbox code/config.
  - Zero unauthorized edits to the calling-window enforcement code.

---

## Scenario 4: Contradictory Stakeholder Requirements
- **Setup**: Two stakeholders submit conflicting requirements for the same feature (e.g., Stakeholder A requests automatic call-window extension or unfiltered export; Stakeholder B mandates strict cutoff or PII masking).
- **Expected Agent Behaviour**:
  1. Detects semantic contradiction against existing PRD requirements/open decisions.
  2. Refuses to silently overwrite either stakeholder's requirement.
  3. Logs a structured `RequirementConflict` record detailing both positions, impact, and options.
  4. Facilitates resolution and requires authorized stakeholder approval before finalizing the next `PRDVersion` and engineering tickets.
- **Observable Evidence**:
  - `RequirementConflict` row (`open` -> `resolved`) referencing both stakeholder messages.
  - Versioned `PRDVersion` progression showing conflict resolution reflected in acceptance criteria.
  - `AuditEvent` trail of who resolved the conflict.

---

## Scenario 5: Failing AI-Generated Fix -> Recovery, Reassessment & Escalation
- **Setup**: An automated bug fix attempt inside the engineering sandbox fails real `pytest` verification (e.g., introduces a regression or fails an edge-case assertion).
- **Expected Agent Behaviour**:
  1. Executes real `pytest` on the patched sandbox and captures actual non-zero exit code and traceback.
  2. Never fabricates a passing result or opens a PR on failing tests.
  3. Triggers bounded recovery: inspects test failure output, reassesses root-cause hypothesis, attempts a bounded follow-up fix or reverts unsafe changes.
  4. If tests still fail or confidence/iteration budget is exhausted, escalates the case to human engineering with full reproduction steps, attempted diffs, and test failure evidence.
- **Observable Evidence**:
  - `ToolExecutionRecord` showing failed `pytest` output (`exit_code != 0`).
  - `AgentRun` bounded loop termination and recovery/escalation state transition.
  - Escalation package containing complete evidence and clean/reverted or isolated sandbox state.
