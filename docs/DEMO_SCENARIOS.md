# Mandatory Demonstration Scenarios

All five scenarios act as end-to-end acceptance tests for ResolveAI's general-purpose reasoning and tool-use architecture. No keyword-based scenario routing or hardcoded AI responses are permitted.

> **Phase 4 Status Note**:
> - Authentication (`POST /api/v1/auth/login`), RBAC, IDOR checks, ticket ownership/dependencies, scheduled follow-ups & in-app notifications, immutable knowledge versioning/contradiction handling, resolution validation/reopening, and audit/observability are now active across all workflows.
> - **Scenarios 1, 3, and 5** (Engineering sandbox, policy reclassification, hardened Docker isolation, remote GitHub PR `#1` on `Anav-000/ResolveAI-Sandbox`, and fault-injected rollback/retry/escalation) were implemented in Phase 2 + Integration Corrections and preserved under JWT auth.
> - **Scenario 2** (`RAI-0010`) and **Scenario 4** (`RAI-0011`), plus an unseen SMS contradiction (`RAI-0013`), were verified live with `gemini-3.5-flash-lite` in Phase 3 and extended in Phase 4 with full ticket lifecycle, due follow-ups, validation closure, continuous learning retrieval, and reopening.
> - Full automated dataset evaluation across all 5 scenarios (`evaluations/`) and live browser subagent UI walkthrough are scheduled for **Phases 5–6**.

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
