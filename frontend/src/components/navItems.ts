import type { NavGroupId, NavItem } from "../types/api";

export const NAV_GROUP_LABELS: Record<NavGroupId, string> = {
  operations: "Operations",
  product_engineering: "Product and Engineering",
  governance: "Governance",
};

export const NAV_ITEMS: NavItem[] = [
  {
    id: "overview",
    label: "Overview",
    group: "operations",
    phase: "Phase 0",
    implemented: true,
    description:
      "Executive telemetry, live backend/database health, and pending governance summary.",
  },
  {
    id: "workspace",
    label: "AI Workspace",
    group: "operations",
    phase: "Phase 1",
    implemented: true,
    description:
      "Natural-language problem intake, contextual reasoning, evidence inspection, tool traces, and human review.",
  },
  {
    id: "cases",
    label: "Cases",
    group: "operations",
    phase: "Phase 1",
    implemented: true,
    description:
      "Searchable ledger of persisted cases, workflow states, and conversation restoration.",
  },
  {
    id: "prds",
    label: "PRDs",
    group: "product_engineering",
    phase: "Phase 3",
    implemented: true,
    description:
      "Structured 23-section PRD versions, alternatives evaluated, acceptance criteria, and measurable targets.",
  },
  {
    id: "approvals",
    label: "Approvals & Conflicts",
    group: "product_engineering",
    phase: "Phase 3",
    implemented: true,
    description:
      "Side-by-side stakeholder contradiction comparison, approval gates, and decision provenance.",
  },
  {
    id: "tickets",
    label: "Engineering Tickets",
    group: "product_engineering",
    phase: "Phase 4",
    implemented: true,
    description:
      "Assigned internal engineering tasks with dependency checks, blockers, and verified completion evidence.",
  },
  {
    id: "sandbox",
    label: "Sandbox",
    group: "product_engineering",
    phase: "Phase 2",
    implemented: true,
    description:
      "Fictional collection app baseline, payment records, 7 PM calling policy checker, structured logs, and reset.",
  },
  {
    id: "followups",
    label: "Follow-ups",
    group: "governance",
    phase: "Phase 4",
    implemented: true,
    description:
      "Scheduled stakeholder reminders, bounded escalation tracking, and persistent in-app notifications.",
  },
  {
    id: "knowledge",
    label: "Knowledge",
    group: "governance",
    phase: "Phase 4",
    implemented: true,
    description:
      "Immutable policy/doc versions, disputed knowledge governance, and reviewed continuous learning.",
  },
  {
    id: "audit",
    label: "Audit & Activity",
    group: "governance",
    phase: "Phase 4",
    implemented: true,
    description:
      "Chronological secret-redacted actor audit trail and database-derived AI operational telemetry.",
  },
  {
    id: "evaluations",
    label: "Evaluations",
    group: "governance",
    phase: "Phase 6",
    implemented: false,
    description:
      "Automated 5-scenario behavioral evaluation suite and cross-run regression benchmarks.",
  },
];
