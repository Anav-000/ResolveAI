import type { NavItem } from "../types/api";

export const NAV_ITEMS: NavItem[] = [
  {
    id: "overview",
    label: "Platform Overview",
    phase: "Phase 0",
    implemented: true,
    description: "Live API, database, observability KPIs, and LLM provider diagnostics.",
  },
  {
    id: "workspace",
    label: "AI Workspace",
    phase: "Phase 1",
    implemented: true,
    description:
      "Natural-language problem intake, follow-ups, evidence-backed classification, resolution validation, and traces.",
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
    phase: "Phase 4",
    implemented: true,
    description:
      "Ticket ownership, internal assignments, dependencies, blockers, and validated completion lifecycle.",
  },
  {
    id: "followups",
    label: "Follow-ups & Inbox",
    phase: "Phase 4",
    implemented: true,
    description:
      "Scheduled stakeholder reminders, overdue escalations, and persistent in-app notification inbox.",
  },
  {
    id: "knowledge",
    label: "Knowledge Base",
    phase: "Phase 4",
    implemented: true,
    description:
      "Immutable knowledge versions, disputed policy resolution, and continuous learning from resolved cases.",
  },
  {
    id: "audit",
    label: "Audit & Observability",
    phase: "Phase 4",
    implemented: true,
    description:
      "Database-derived telemetry, actor audit trails, security denials, and secret-redacted governance events.",
  },
  {
    id: "evaluations",
    label: "Evaluations",
    phase: "Phase 6",
    implemented: false,
    description:
      "Automated scenario acceptance suites and cross-model regression benchmarking.",
  },
];
