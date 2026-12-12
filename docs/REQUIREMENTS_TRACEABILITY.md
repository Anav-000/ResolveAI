# Requirements Traceability Matrix

Maps every assignment requirement, technical expectation, mandatory demonstration scenario, deliverable, and evaluation criterion to its target implementation phase and concrete verification method.

---

## 1. Functional Areas (A–F)

| ID | Area | Requirement Summary | Target Phase | Verification Criteria |
| :--- | :--- | :--- | :--- | :--- |
| **FA-A1** | Requirement Gathering | Understand ambiguous user intent and identify missing technical/business context | Phase 1 (**Done**) | Multi-turn conversation unit tests + live Gemini evaluation (`RAI-0003`..`RAI-0007`) |
| **FA-A2** | Requirement Gathering | Ask dynamic, contextual follow-up questions; challenge assumptions | Phase 1 (**Done**) | `test_case_lifecycle...` + live Gemini clarification turns |
| **FA-A3** | Requirement Gathering | Persist memory across conversation turns; avoid redundant questions | Phase 1 (**Done**) | Post-restart persistence test (`RAI-0003` retained 4 facts across restart) |
| **FA-A4** | Requirement Gathering | Determine readiness/sufficiency to proceed to classification or action | Phase 1 (**Done**) | `mark_context_sufficient` -> `ready_for_investigation` / `awaiting_human_review` |
| **FA-B1** | Classification | Support `bug`, `new_feature`, `enhancement`, `config_operational`, `duplicate` | Phase 1 (**Done**) | `CaseClassification` enum validation + tool boundary checks |
| **FA-B2** | Classification | Preserve explanations, supporting evidence, and full revision history | Phase 1 (**Done**) | Append-only `classification_history` + `evidence` provenance checks |
| **FA-B3** | Classification | Reclassify when new evidence contradicts initial hypothesis | Phase 1 (**Done**) | `test_case_lifecycle...` (`bug` -> `configuration_operational`) + live `RAI-0005` |
| **FA-C1** | Bug Resolution | Understand expected vs. actual behavior and gather context | Phase 2 (**Done**) | `RAI-0003` live investigation + `EngineeringInvestigation` records |
| **FA-C2** | Bug Resolution | Reproduce issues and inspect logs, APIs, DB records, and sandbox source code via authorized tools | Phase 2 (**Done**) | `inspect_sandbox_api`, `query_sandbox_records`, `inspect_application_logs`, `reproduce_issue` |
| **FA-C3** | Bug Resolution | Identify root cause and propose/implement permitted sandbox fixes | Phase 2 (**Done**) | Path-confined AST-validated `propose_patch` & `apply_sandbox_patch` (`RAI-0003` fixed `dashboard.py`) |
| **FA-C4** | Bug Resolution | Run real tests and never fabricate test results | Phase 2 (**Done**) | `TestExecution` captures real pytest exit codes, counts, stdout, and env |
| **FA-C5** | Bug Resolution | Create real GitHub PRs via configured integration (approval-gated) | Phase 2 (**Done — local branch verified; remote PR pending credentials**) | Approval & passing-test gate tests + local Git branch/commit SHA (`resolveai/fix-rai-0003-f85c842b`) |
| **FA-C6** | Bug Resolution | Escalate unresolved issues with complete evidence; never modify production | Phase 2 (**Done**) | Scenario 5 (`RAI-0005`) rollback + retry + escalation verified live & in unit tests |
| **FA-D1** | Product Requirements | Identify business problem, affected users, alternatives, impact, dependencies | Phase 3 (**Done**) | `StructuredPRDSchema` validation + `RAI-0010` live PRD generation (`alternatives=2`, `AC=4`) |
| **FA-D2** | Product Requirements | Challenge proposed solutions; detect edge cases, open questions, and stakeholder conflicts | Phase 3 (**Done**) | Scenario 4 (`RAI-0011`) + unseen SMS conflict (`RAI-0013`) + `409 UNRESOLVED_REQUIREMENT_CONFLICT` gate |
| **FA-D3** | Product Requirements | Generate implementation-ready, versioned PRDs with acceptance criteria & success metrics | Phase 3 (**Done**) | Immutable `prd_versions` (`v1 -> v2 -> v3`) + material revision invalidation tests |
| **FA-D4** | Product Requirements | Obtain stakeholder approval and generate actionable engineering tickets | Phase 3 (**Done**) | RBAC approval gate (`403`/`409` checks) + idempotent `engineering_tickets` (`ENG-RAI-0010-*`, `ENG-RAI-0011-*`) |
| **FA-E1** | Ownership & Follow-ups | Track tickets, blockers, dependencies, approvals, and stakeholder follow-ups | Phase 4 (**Done**) | Ticket ownership/dependency blocking (`409`), `TicketStatusHistory`, & follow-up scheduler/inbox tests |
| **FA-E2** | Ownership & Follow-ups | Support progress updates, resolution validation, reopening, and auditable decision history | Phase 4 (**Done**) | `test_knowledge_versioning_contradiction_resolution_and_continuous_learning_e2e` (`RESOLVED` -> `REOPENED` + audit) |
| **FA-F1** | Knowledge & Learning | Store and retrieve historical bugs, product docs, historical PRDs, duplicates, business rules | Phase 4 (**Done**) | Provenance-aware `search_knowledge` & resolved-case knowledge extraction tests |
| **FA-F2** | Knowledge & Learning | Incorporate human feedback and flag conflicting or outdated knowledge | Phase 4 (**Done**) | Immutable `KnowledgeVersion` v1/v2, `disputed` flagging, `403`/authorised resolution, & `AgentFeedback` |

---

## 2. Technical Expectations & Architecture Principles

| ID | Requirement | Target Phase | Verification Criteria |
| :--- | :--- | :--- | :--- |
| **TE-01** | Modular monolith with FastAPI, SQLAlchemy 2.x, SQLite, Alembic, Pydantic v2 | Phase 0 | Verified app startup, Alembic migration, and `pytest` foundation suite |
| **TE-02** | React, TypeScript, Vite, Tailwind CSS, ESLint, Vitest | Phase 0 & 5 (**Done**) | Enterprise light UI theme, grouped nav, Markdown/DiffViewer, `typecheck`, `lint`, `9/9 Vitest`, `vite build` |
| **TE-03** | Gemini API via configurable provider abstraction; safe failure when unavailable | Phase 1 (**Done**) | `GeminiProvider` (`gemini-3.5-flash-lite`) live + timeout/rate-limit/invalid-response tests |
| **TE-04** | Custom lightweight tool-calling agent with bounded loops, latency, and token tracking | Phase 1 (**Done**) | Iteration/duplicate-call guard tests + live `AgentRun` latency/token persistence |
| **TE-05** | Typed, validated tool inputs/outputs; no unrestricted shell or arbitrary filesystem access | Phase 2 (**Done**) | Traversal, absolute path, symlink, AST import, and immutable test negative tests |
| **TE-06** | RBAC and human approval gates for sensitive actions | Phase 2–4 (**Done**) | Scrypt+JWT auth (`401`), spoofed header rejection (`403`), `visibility="restricted"` IDOR checks, PR/PRD/ticket/knowledge RBAC gates |
| **TE-07** | Structured logging, audit trails, and real vs. mock execution distinction | Phase 0–4 (**Done**) | JSON request-ID logs, `is_mock` traces, `AuditEvent` actor/state logging with secret redaction, real DB observability |
| **TE-08** | No secrets committed to Git; `.gitignore` and `.dockerignore` hygiene | Phase 0 | `git status` and tracked-file inspection excluding `.env`, `.venv`, `node_modules`, `*.db` |
| **TE-09** | Dockerized reproducible deployment | Phase 7 | Clean `docker compose up --build` and health probe verification |

---

## 3. Mandatory Demonstration Scenarios

| ID | Scenario | Target Phase | Observable Verification Criteria |
| :--- | :--- | :--- | :--- |
| **DS-01** | Ambiguous bug: *"The collection dashboard is showing incorrect numbers."* | Phase 6 (core in P1–P2) | Agent asks targeted questions, inspects sandbox data/code, reproduces mismatch, fixes, passes real tests |
| **DS-02** | Ambiguous requirement: *"We need AI to improve agent productivity."* | Phase 6 (core in P1 & P3) | Agent challenges vague framing, clarifies KPIs/workflows, drafts versioned PRD with metrics & tickets |
| **DS-03** | Incorrect initial classification: *"The system is not allowing agents to call customers after 7 PM. Please fix this."* | Phase 6 (core in P1–P2) | Initial bug hypothesis checked against calling policy/code/KB; reclassified to `config_operational` with revision history |
| **DS-04** | Two stakeholders provide contradictory requirements for the same feature | Phase 6 (core in P3) | Conflict persisted in `requirement_conflicts`, surfaced clearly, resolved only via stakeholder decision/approval |
| **DS-05** | AI-generated bug fix fails real tests, triggering recovery, reassessment, and escalation | Phase 6 (core in P2 & P4) | Real pytest failure captured, bounded retry/reassessment executed, escalated with full evidence when unresolved |

---

## 4. Deliverables & Live Evaluation Expectations

| ID | Deliverable / Expectation | Target Phase | Verification Criteria |
| :--- | :--- | :--- | :--- |
| **DL-01** | Foundational repository, architecture docs, traceability matrix, decision log | Phase 0 | All 7 docs + sandbox & backend/frontend skeletons verified in Git |
| **DL-02** | Reproducible engineering sandbox (`sandbox/collection_app`) | Phase 2 | Seeded database + realistic failing & passing test cases |
| **DL-03** | Behavioural evaluation suite (`evaluations/`) | Phase 6 | Automated dataset runs verifying zero hardcoded scenario routing |
| **DL-04** | Live end-to-end demonstration readiness (Docker + local runbook) | Phase 7 | Clean end-to-end walkthrough of all 5 scenarios with real tool/test telemetry |
