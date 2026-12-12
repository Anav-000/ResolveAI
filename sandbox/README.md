# Collection Management Sandbox (Fictional Target System)

This directory houses the isolated engineering sandbox target application for ResolveAI (to be implemented in **Phase 2**). All autonomous bug investigation, reproduction, test execution, and sandboxed patching operate strictly within this directory—never against production systems or the ResolveAI control plane itself.

## Directory Structure

- `collection_app/` — Fictional loan/invoice collection management backend/module (Phase 2).
- `seed/` — Deterministic SQLite/JSON seed datasets representing accounts, payments, calling windows, and agent activity (Phase 2).
- `tests/` — Automated pytest suite exercising dashboard metrics, payment reconciliation, outbound calling compliance, and report exports (Phase 2).

## Planned Functional Modules (Phase 2)

### 1. Collection Dashboard
- Aggregates daily and monthly collection totals, recovery rates, delinquency buckets, and agent performance KPIs.
- Designed to surface subtle aggregation/filtering bugs (e.g., Scenario 1: *"The collection dashboard is showing incorrect numbers."* due to timezone boundaries, reversed/refunded payment inclusion, or duplicate join counting).

### 2. Payment Records
- Tracks customer payment transactions (`posted`, `pending`, `reversed`, `refunded`), settlement timestamps, and account balances.
- Provides ledger query APIs and reconciliation summaries used during root-cause investigation.

### 3. Outbound Calling Policy
- Enforces regulatory and operational calling windows (e.g., blocking outbound customer calls after 19:00 / 7 PM local customer timezone per compliance rules).
- Supports Scenario 3 (*"The system is not allowing agents to call customers after 7 PM. Please fix this."*) where an apparent "bug" is actually an intentional compliance/configuration rule documented in business policy.

### 4. Report Export Functionality
- Exports filtered collection summaries and payment schedules (CSV/JSON) with audit trails and row-count consistency checks.
- Used to validate cross-module consistency and regression tests when patches are proposed.

## Safety Boundaries

- No external network calls or real customer PII.
- Agent tools may read/patch files inside `sandbox/` only after policy validation and path confinement checks.
- Passing `sandbox/tests/` is mandatory before any fix can be proposed for PR creation.
