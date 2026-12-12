import type { NavItem } from "../types/api";

export const NAV_ITEMS: NavItem[] = [
  {
    id: "overview",
    label: "Platform Overview",
    phase: "Phase 0",
    implemented: true,
    description: "Live API, database, and LLM provider configuration diagnostics.",
  },
  {
    id: "workspace",
    label: "AI Workspace",
    phase: "Phase 1",
    implemented: true,
    description:
      "Natural-language problem intake, contextual follow-ups, evidence-backed classification, and tool execution traces.",
  },
  {
    id: "cases",
    label: "Cases",
    phase: "Phase 1",
    implemented: true,
    description:
      "Browse persisted cases, inspect workflow states and classifications, and resume conversations.",
  },
  {
    id: "sandbox",
    label: "Engineering Sandbox",
    phase: "Phase 2",
    implemented: true,
    description:
      "Fictional collection dashboard, payment ledger, 7 PM calling eligibility policy checker, logs, and safe reset.",
  },
  {
    id: "prds",
    label: "PRDs",
    phase: "Phase 3",
    implemented: true,
    description:
      "Immutable PRD versions, alternatives, acceptance criteria, and measurable success metrics.",
  },
  {
    id: "approvals",
    label: "Approvals & Conflicts",
    phase: "Phase 3",
    implemented: true,
    description:
      "Stakeholder approval gates, conflict resolution, and versioned decision history.",
  },
  {
    id: "tickets",
    label: "Engineering Tickets",
    phase: "Phase 3",
    implemented: true,
    description:
      "Actionable engineering work items generated strictly from human-approved PRDs.",
  },
  {
    id: "knowledge",
    label: "Knowledge & Follow-ups",
    phase: "Phase 4",
    implemented: false,
    description:
      "Historical bugs, business rules, duplicate detection, ownership tracking, and recovery.",
  },
  {
    id: "evaluations",
    label: "Evaluations & Audit",
    phase: "Phase 6",
    implemented: false,
    description:
      "Scenario acceptance suites, latency/token telemetry, and immutable audit trails.",
  },
];
