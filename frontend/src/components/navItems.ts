import type { NavItem } from "../types/api";

export const NAV_ITEMS: NavItem[] = [
  {
    id: "overview",
    label: "Platform Overview",
    phase: "Phase 0",
    implemented: true,
    description: "Live API & database health diagnostics and architecture baseline.",
  },
  {
    id: "cases",
    label: "Intake & Cases",
    phase: "Phase 1",
    implemented: false,
    description:
      "Conversational requirement gathering, dynamic follow-ups, and evidence-backed classification.",
  },
  {
    id: "sandbox",
    label: "Engineering Sandbox",
    phase: "Phase 2",
    implemented: false,
    description:
      "Autonomous reproduction, log/code investigation, sandbox patching, test execution, and GitHub PRs.",
  },
  {
    id: "prds",
    label: "PRDs & Approvals",
    phase: "Phase 3",
    implemented: false,
    description:
      "Versioned PRDs, stakeholder conflict resolution, approval gates, and engineering tickets.",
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
