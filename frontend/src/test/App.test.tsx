import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import App from "../App";

function jsonResponse(data: unknown, status = 200) {
  return new Response(
    JSON.stringify({
      status: "success",
      data,
      error: null,
      meta: { request_id: "req-test-1", timestamp: "2026-12-12T00:00:00Z" },
    }),
    { status, headers: { "Content-Type": "application/json" } }
  );
}

const PM_TEST_USER = {
  id: "u-pm",
  email: "pm-lead@resolveai.local",
  display_name: "Product Lead (Demo)",
  role: "product_manager",
  permissions: [
    "cases:read",
    "cases:create",
    "cases:comment",
    "cases:run_agent",
    "cases:approve_prd",
    "cases:resolve_conflict",
    "cases:approve_engineering",
    "cases:investigate",
    "tickets:assign",
    "tickets:update",
    "knowledge:read",
    "knowledge:propose",
    "knowledge:approve",
    "followups:manage",
    "followups:evaluate",
    "resolution:request",
    "resolution:validate",
    "cases:reopen",
  ],
  is_demo_account: true,
};

function authenticateMockUser(user = PM_TEST_USER) {
  window.sessionStorage.setItem("resolveai_access_token", "mock-jwt-token");
  return user;
}

describe("ResolveAI Phase 1-4 Frontend", () => {
  afterEach(() => {
    vi.restoreAllMocks();
    window.sessionStorage.clear();
  });

  it("displays live backend, database, and provider configuration status", async () => {
    authenticateMockUser();
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.endsWith("/api/v1/auth/me")) {
        return jsonResponse(PM_TEST_USER);
      }
      if (url.endsWith("/api/v1/observability/summary")) {
        return jsonResponse({
          total_cases: 5,
          open_tickets: 2,
          blocked_tickets: 0,
          overdue_follow_ups: 1,
          pending_follow_ups: 1,
          open_conflicts: 0,
          pending_approvals: 0,
          disputed_knowledge: 0,
          proposed_knowledge: 0,
          agent_runs_total: 8,
          agent_runs_completed: 7,
          agent_runs_failed: 1,
          total_tokens_consumed: 24500,
          avg_provider_latency_ms: 420.5,
          tool_executions_total: 18,
          patches_passed: 2,
          patches_failed: 1,
        });
      }
      if (url.endsWith("/api/v1/health/live")) {
        return jsonResponse({
          status: "alive",
          service: "ResolveAI",
          version: "0.1.0",
          environment: "development",
        });
      }
      if (url.endsWith("/api/v1/health/ready")) {
        return jsonResponse({
          status: "ready",
          service: "ResolveAI",
          version: "0.1.0",
          environment: "development",
          database: {
            connected: true,
            dialect: "sqlite",
            latency_ms: 1.25,
            error: null,
          },
        });
      }
      if (url.includes("/api/v1/provider/status")) {
        return jsonResponse({
          provider: "gemini",
          model: "gemini-2.5-flash",
          configured: true,
          available: true,
          checked_live: false,
          supports_tool_calling: true,
          latency_ms: null,
          error_code: null,
          message: "Gemini provider configured.",
        });
      }
      return jsonResponse({});
    });

    render(<App />);

    await waitFor(() => {
      expect(screen.getByText("Alive")).toBeInTheDocument();
      expect(screen.getByText("Connected")).toBeInTheDocument();
      expect(screen.getByText("gemini-2.5-flash")).toBeInTheDocument();
    });
  });

  it("renders error alert when backend is unreachable and labels unimplemented modules", async () => {
    authenticateMockUser();
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.endsWith("/api/v1/auth/me")) {
        return jsonResponse(PM_TEST_USER);
      }
      throw new Error("Connection refused");
    });

    render(<App />);

    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent("Connection refused");
    });

    const nav = await screen.findByRole("navigation", { name: "Primary Navigation" });
    fireEvent.click(within(nav).getByRole("button", { name: /Evaluations/i }));

    await waitFor(() => {
      expect(
        screen.getByText(/Not Yet Implemented — Scheduled for Phase 6/i)
      ).toBeInTheDocument();
    });
  });

  it("creates a case in AI Workspace, renders conversation, classification, and tool trace", async () => {
    authenticateMockUser();
    const sampleCase = {
      id: "case-1",
      reference_code: "RAI-0003",
      title: "The collection dashboard is showing incorrect numbers.",
      original_request: "The collection dashboard is showing incorrect numbers.",
      requester_identity: "pm-lead@resolveai.local",
      current_classification: "bug",
      classification_subtype: null,
      classification_provisional: true,
      status: "awaiting_user",
      priority: "unset",
      priority_justification: null,
      context_summary: "Dashboard totals mismatch reported.",
      established_facts: ["Affects daily collection KPI card."],
      missing_info: ["Which date range shows the discrepancy?"],
      assumptions_challenged: [],
      human_review_reason: null,
      duplicate_of_case_id: null,
      version: 2,
      active_run_id: null,
      created_at: "2026-12-12T00:00:00Z",
      updated_at: "2026-12-12T00:00:01Z",
    };

    const sampleDetail = {
      case: sampleCase,
      active_conversation: {
        id: "conv-1",
        case_id: "case-1",
        title: "Intake Conversation (RAI-0003)",
        channel: "web",
        created_by_identity: "pm-lead@resolveai.local",
        is_active: true,
        created_at: "2026-12-12T00:00:00Z",
        updated_at: "2026-12-12T00:00:01Z",
        messages: [
          {
            id: "m1",
            conversation_id: "conv-1",
            case_id: "case-1",
            sequence_number: 1,
            role: "user",
            author_identity: "pm-lead@resolveai.local",
            content: "The collection dashboard is showing incorrect numbers.",
            metadata: null,
            created_at: "2026-12-12T00:00:00Z",
          },
          {
            id: "m2",
            conversation_id: "conv-1",
            case_id: "case-1",
            sequence_number: 2,
            role: "assistant",
            author_identity: "agent:gemini-2.5-flash",
            content: "Which date range and metric on the collection dashboard appear incorrect?",
            metadata: null,
            created_at: "2026-12-12T00:00:01Z",
          },
        ],
      },
      classification_history: [
        {
          id: "ch-1",
          case_id: "case-1",
          previous_classification: "unclassified",
          new_classification: "bug",
          subtype: null,
          rationale: "User reports numeric discrepancy in dashboard metrics.",
          supporting_evidence_ids: [],
          is_provisional: true,
          confidence: 0.65,
          uncertainty_notes: null,
          source: "agent_run:run-1",
          created_at: "2026-12-12T00:00:01Z",
        },
      ],
      evidence: [
        {
          id: "ev-1",
          case_id: "case-1",
          evidence_type: "user_report",
          source: "user_message:m1",
          content: "The collection dashboard is showing incorrect numbers.",
          provenance: "user_reported",
          verification_status: "unverified_user_claim",
          retrieved_at: "2026-12-12T00:00:00Z",
          metadata: null,
        },
      ],
      agent_runs: [
        {
          id: "run-1",
          case_id: "case-1",
          conversation_id: "conv-1",
          status: "awaiting_user",
          provider: "gemini",
          model: "gemini-2.5-flash",
          started_at: "2026-12-12T00:00:00Z",
          completed_at: "2026-12-12T00:00:01Z",
          iterations: 2,
          tool_calls_count: 1,
          prompt_tokens: 150,
          completion_tokens: 45,
          total_tokens: 195,
          latency_ms: 420.5,
          error_code: null,
          error_message: null,
          stop_reason: "model_final_response",
          tool_executions: [
            {
              id: "t-1",
              agent_run_id: "run-1",
              case_id: "case-1",
              tool_name: "search_knowledge",
              arguments: { query: "collection dashboard" },
              result: { results_count: 1 },
              success: true,
              error_message: null,
              duration_ms: 3.2,
              is_mock: false,
              created_at: "2026-12-12T00:00:00Z",
            },
          ],
        },
      ],
    };

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = String(input);
      if (url.endsWith("/api/v1/auth/me")) {
        return jsonResponse(PM_TEST_USER);
      }
      if (url.endsWith("/api/v1/health/live")) {
        return jsonResponse({
          status: "alive",
          service: "ResolveAI",
          version: "0.1.0",
          environment: "development",
        });
      }
      if (url.endsWith("/api/v1/health/ready")) {
        return jsonResponse({
          status: "ready",
          service: "ResolveAI",
          version: "0.1.0",
          environment: "development",
          database: { connected: true, dialect: "sqlite", latency_ms: 1.0, error: null },
        });
      }
      if (url.includes("/api/v1/provider/status")) {
        return jsonResponse({
          provider: "gemini",
          model: "gemini-2.5-flash",
          configured: true,
          available: true,
          checked_live: false,
          supports_tool_calling: true,
          latency_ms: null,
          error_code: null,
          message: "Configured",
        });
      }
      if (url.endsWith("/api/v1/cases") && init?.method === "POST") {
        return jsonResponse(
          {
            case: sampleCase,
            conversation: sampleDetail.active_conversation,
            latest_run: sampleDetail.agent_runs[0],
            assistant_message: sampleDetail.active_conversation.messages[1],
            provider_error: null,
          },
          201
        );
      }
      if (url.endsWith("/api/v1/cases/case-1")) {
        return jsonResponse(sampleDetail);
      }
      if (url.endsWith("/api/v1/cases")) {
        return jsonResponse([sampleCase]);
      }
      return jsonResponse({});
    });

    render(<App />);

    const nav = await screen.findByRole("navigation", { name: "Primary Navigation" });
    fireEvent.click(within(nav).getByRole("button", { name: /AI Workspace/i }));

    const textarea = screen.getByLabelText(/Describe the problem or request/i);
    fireEvent.change(textarea, {
      target: { value: "The collection dashboard is showing incorrect numbers." },
    });
    fireEvent.click(screen.getByRole("button", { name: /Submit Case/i }));

    await waitFor(() => {
      expect(
        screen.getByText(/Which date range and metric on the collection dashboard/i)
      ).toBeInTheDocument();
      expect(screen.getByText("search_knowledge")).toBeInTheDocument();
      expect(screen.getByText("Affects daily collection KPI card.")).toBeInTheDocument();
      expect(screen.getAllByText("awaiting_user").length).toBeGreaterThanOrEqual(1);
    });

    // Switch to Cases page and verify listing
    fireEvent.click(within(nav).getByRole("button", { name: /^Cases/i }));
    await waitFor(() => {
      expect(screen.getByText("RAI-0003")).toBeInTheDocument();
      expect(screen.getByRole("button", { name: /Open in Workspace/i })).toBeInTheDocument();
    });
  });

  it("displays provider error banner and retry button when run fails", async () => {
    authenticateMockUser();
    const failedCase = {
      id: "case-err",
      reference_code: "RAI-0004",
      title: "Provider error case",
      original_request: "We need AI to improve agent productivity.",
      requester_identity: "pm-lead@resolveai.local",
      current_classification: "unclassified",
      classification_subtype: null,
      classification_provisional: true,
      status: "gathering_context",
      priority: "unset",
      priority_justification: null,
      context_summary: null,
      established_facts: [],
      missing_info: [],
      assumptions_challenged: [],
      human_review_reason: null,
      duplicate_of_case_id: null,
      version: 2,
      active_run_id: null,
      created_at: "2026-12-12T00:00:00Z",
      updated_at: "2026-12-12T00:00:00Z",
    };

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = String(input);
      if (url.endsWith("/api/v1/auth/me")) {
        return jsonResponse(PM_TEST_USER);
      }
      if (url.endsWith("/api/v1/health/live")) {
        return jsonResponse({
          status: "alive",
          service: "ResolveAI",
          version: "0.1.0",
          environment: "development",
        });
      }
      if (url.endsWith("/api/v1/health/ready")) {
        return jsonResponse({
          status: "ready",
          service: "ResolveAI",
          version: "0.1.0",
          environment: "development",
          database: { connected: true, dialect: "sqlite", latency_ms: 1.0, error: null },
        });
      }
      if (url.includes("/api/v1/provider/status")) {
        return jsonResponse({
          provider: "gemini",
          model: "gemini-2.5-flash",
          configured: false,
          available: false,
          checked_live: false,
          supports_tool_calling: true,
          latency_ms: null,
          error_code: "PROVIDER_NOT_CONFIGURED",
          message: "Missing key",
        });
      }
      if (url.endsWith("/api/v1/cases") && init?.method === "POST") {
        return jsonResponse(
          {
            case: failedCase,
            conversation: {
              id: "conv-err",
              case_id: "case-err",
              title: "Intake",
              channel: "web",
              created_by_identity: "pm-lead@resolveai.local",
              is_active: true,
              created_at: "2026-12-12T00:00:00Z",
              updated_at: "2026-12-12T00:00:00Z",
              messages: [
                {
                  id: "m-err",
                  conversation_id: "conv-err",
                  case_id: "case-err",
                  sequence_number: 1,
                  role: "user",
                  author_identity: "pm-lead@resolveai.local",
                  content: "We need AI to improve agent productivity.",
                  metadata: null,
                  created_at: "2026-12-12T00:00:00Z",
                },
              ],
            },
            latest_run: null,
            assistant_message: null,
            provider_error: {
              code: "PROVIDER_NOT_CONFIGURED",
              message: "GEMINI_API_KEY is missing or placeholder",
            },
          },
          201
        );
      }
      if (url.endsWith("/api/v1/cases/case-err")) {
        return jsonResponse({
          case: failedCase,
          active_conversation: {
            id: "conv-err",
            case_id: "case-err",
            title: "Intake",
            channel: "web",
            created_by_identity: "pm-lead@resolveai.local",
            is_active: true,
            created_at: "2026-12-12T00:00:00Z",
            updated_at: "2026-12-12T00:00:00Z",
            messages: [
              {
                id: "m-err",
                conversation_id: "conv-err",
                case_id: "case-err",
                sequence_number: 1,
                role: "user",
                author_identity: "pm-lead@resolveai.local",
                content: "We need AI to improve agent productivity.",
                metadata: null,
                created_at: "2026-12-12T00:00:00Z",
              },
            ],
          },
          classification_history: [],
          evidence: [],
          agent_runs: [
            {
              id: "run-err",
              case_id: "case-err",
              conversation_id: "conv-err",
              status: "failed",
              provider: "gemini",
              model: "gemini-2.5-flash",
              started_at: "2026-12-12T00:00:00Z",
              completed_at: "2026-12-12T00:00:01Z",
              iterations: 1,
              tool_calls_count: 0,
              prompt_tokens: null,
              completion_tokens: null,
              total_tokens: null,
              latency_ms: 5.0,
              error_code: "PROVIDER_NOT_CONFIGURED",
              error_message: "GEMINI_API_KEY is missing or placeholder",
              stop_reason: "provider_error:PROVIDER_NOT_CONFIGURED",
              tool_executions: [],
            },
          ],
        });
      }
      return jsonResponse({});
    });

    render(<App />);

    const nav = await screen.findByRole("navigation", { name: "Primary Navigation" });
    fireEvent.click(within(nav).getByRole("button", { name: /AI Workspace/i }));

    fireEvent.change(screen.getByLabelText(/Describe the problem or request/i), {
      target: { value: "We need AI to improve agent productivity." },
    });
    fireEvent.click(screen.getByRole("button", { name: /Submit Case/i }));

    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent("PROVIDER_NOT_CONFIGURED");
      expect(screen.getByRole("button", { name: /Retry Agent Run/i })).toBeInTheDocument();
    });
  });

  it("renders engineering patches, failed tests, rollback, escalation, and sandbox page", async () => {
    authenticateMockUser();
    const escalatedCase = {
      id: "case-eng",
      reference_code: "RAI-0009",
      title: "Report reconciliation failure",
      original_request: "Reports show wrong net total",
      requester_identity: "pm-lead@resolveai.local",
      current_classification: "bug",
      classification_subtype: null,
      classification_provisional: false,
      status: "escalated",
      priority: "high",
      priority_justification: "Finance reconciliation",
      context_summary: "Report test failure escalation",
      established_facts: ["Net total ignores refunds"],
      missing_info: [],
      assumptions_challenged: [],
      human_review_reason: null,
      duplicate_of_case_id: null,
      version: 4,
      active_run_id: null,
      created_at: "2026-12-12T00:00:00Z",
      updated_at: "2026-12-12T00:00:00Z",
    };

    const escalatedDetail = {
      case: escalatedCase,
      active_conversation: {
        id: "conv-eng",
        case_id: "case-eng",
        title: "Intake",
        channel: "web",
        created_by_identity: "pm-lead@resolveai.local",
        is_active: true,
        created_at: "2026-12-12T00:00:00Z",
        updated_at: "2026-12-12T00:00:00Z",
        messages: [
          {
            id: "me1",
            conversation_id: "conv-eng",
            case_id: "case-eng",
            sequence_number: 1,
            role: "user",
            author_identity: "pm-lead@resolveai.local",
            content: "Reports show wrong net total",
            metadata: null,
            created_at: "2026-12-12T00:00:00Z",
          },
        ],
      },
      classification_history: [],
      evidence: [],
      agent_runs: [],
      engineering_workspace: {
        id: "ws-1",
        case_id: "case-eng",
        workspace_path: "/tmp/ws-1",
        baseline_hash: "aaaa1111bbbb2222",
        current_hash: "aaaa1111bbbb2222",
        status: "active",
        git_branch: null,
        fault_injection_enabled: true,
        created_at: "2026-12-12T00:00:00Z",
        updated_at: "2026-12-12T00:00:00Z",
      },
      engineering_investigation: {
        id: "inv-1",
        case_id: "case-eng",
        workspace_id: "ws-1",
        expected_behaviour: "Net total subtracts refunds",
        actual_behaviour: "Returned 1360000.00",
        reproduction_status: "reproduced",
        investigation_summary: "Two patch attempts failed fault-injection gate",
        root_cause_hypothesis: "reports.py includes pending and skips refund subtraction",
        supporting_evidence_ids: [],
        status: "escalated",
        patch_attempts_count: 1,
        created_at: "2026-12-12T00:00:00Z",
        updated_at: "2026-12-12T00:00:00Z",
        patch_attempts: [
          {
            id: "p-1",
            investigation_id: "inv-1",
            case_id: "case-eng",
            attempt_number: 1,
            baseline_hash: "aaaa1111bbbb2222",
            proposed_diff: "- old\n+ new",
            patch_signature: "sig-1",
            rationale: "Exclude pending payments",
            expected_impact: "Fixes gross settled",
            supporting_evidence_ids: [],
            affected_files: ["collection_app/services/reports.py"],
            validation_status: "validated",
            validation_error: null,
            application_status: "reverted",
            rollback_status: "rolled_back",
            pre_patch_hash: "aaaa1111bbbb2222",
            post_rollback_hash: "aaaa1111bbbb2222",
            created_at: "2026-12-12T00:00:00Z",
            updated_at: "2026-12-12T00:00:00Z",
          },
        ],
        test_executions: [
          {
            id: "te-1",
            investigation_id: "inv-1",
            case_id: "case-eng",
            patch_attempt_id: "p-1",
            target_type: "candidate_patch",
            command_identifier: "sandbox_pytest_reports",
            exit_code: 1,
            stdout: "FAILED test_evaluation_only_fault_injection_gate",
            stderr: "",
            passed_count: 4,
            failed_count: 1,
            error_count: 0,
            skipped_count: 0,
            duration_ms: 412.5,
            timed_out: false,
            execution_environment: "restricted_ast_validated_subprocess",
            fault_injection_active: true,
            created_at: "2026-12-12T00:00:00Z",
          },
        ],
        reviews: [],
        escalations: [
          {
            id: "esc-1",
            case_id: "case-eng",
            investigation_id: "inv-1",
            reason: "Exhausted bounded retry budget due to fault injection failure",
            business_impact: "Finance export blocked",
            reproduction_steps: "Run sandbox_pytest_reports",
            evidence_ids: [],
            attempted_patch_ids: ["p-1"],
            test_failure_summary: "FAILED test_evaluation_only_fault_injection_gate",
            remaining_uncertainties: "Fault injection gate active",
            recommended_actions: "Inspect reports.py and disable eval gate",
            status: "open",
            created_at: "2026-12-12T00:00:00Z",
            updated_at: "2026-12-12T00:00:00Z",
          },
        ],
      },
    };

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.endsWith("/api/v1/auth/me")) {
        return jsonResponse(PM_TEST_USER);
      }
      if (url.endsWith("/api/v1/health/live")) {
        return jsonResponse({ status: "alive", service: "ResolveAI", version: "0.1.0", environment: "test" });
      }
      if (url.endsWith("/api/v1/health/ready")) {
        return jsonResponse({
          status: "ready",
          service: "ResolveAI",
          version: "0.1.0",
          environment: "test",
          database: { connected: true, dialect: "sqlite", latency_ms: 1.0, error: null },
        });
      }
      if (url.includes("/api/v1/provider/status")) {
        return jsonResponse({
          provider: "gemini",
          model: "gemini-3.5-flash-lite",
          configured: true,
          available: true,
          checked_live: false,
          supports_tool_calling: true,
          latency_ms: null,
          error_code: null,
          message: "Configured",
        });
      }
      if (url.endsWith("/api/v1/cases")) {
        return jsonResponse([escalatedCase]);
      }
      if (url.endsWith("/api/v1/cases/case-eng")) {
        return jsonResponse(escalatedDetail);
      }
      if (url.endsWith("/api/v1/sandbox/health")) {
        return jsonResponse({
          status: "healthy",
          sandbox_db: "sandbox.db",
          timezone: "Asia/Kolkata",
          calling_window: "08:00-19:00",
          fault_injection_enabled: false,
          is_sample_sandbox: true,
        });
      }
      if (url.includes("/api/v1/sandbox/dashboard/summary")) {
        return jsonResponse({
          reporting_date: "2026-12-11",
          timezone: "Asia/Kolkata",
          currency: "INR",
          daily_collected_paise: 145000000,
          daily_collected_inr: "1450000.00",
          successful_payment_count: 8,
          pending_payment_inr: "150000.00",
          pending_payment_count: 2,
          reversed_payment_inr: "240000.00",
          reversed_payment_count: 3,
          refunded_payment_inr: "35000.00",
          total_delinquent_principal_inr: "3100000.00",
          reversed_payments: [],
        });
      }
      if (url.includes("/api/v1/sandbox/payments")) {
        return jsonResponse({ count: 0, items: [] });
      }
      if (url.includes("/api/v1/sandbox/logs")) {
        return jsonResponse({ count: 0, entries: [] });
      }
      return jsonResponse({});
    });

    render(<App />);
    const nav = await screen.findByRole("navigation", { name: "Primary Navigation" });

    // Open Cases -> Open escalated case -> verify patch, rollback, test failure, escalation
    fireEvent.click(within(nav).getByRole("button", { name: /^Cases/i }));
    await waitFor(() => {
      expect(screen.getByText("RAI-0009")).toBeInTheDocument();
    });
    fireEvent.click(screen.getByRole("button", { name: /Open in Workspace/i }));

    await waitFor(() => {
      expect(screen.getByText(/rolled_back/i)).toBeInTheDocument();
      expect(screen.getByText(/Exhausted bounded retry budget/i)).toBeInTheDocument();
      expect(screen.getAllByText(/sandbox_pytest_reports/i).length).toBeGreaterThanOrEqual(1);
    });

    // Open Sandbox page
    fireEvent.click(within(nav).getByRole("button", { name: /^Sandbox$/i }));
    await waitFor(() => {
      expect(screen.getByText("INR 1450000.00")).toBeInTheDocument();
      expect(screen.getByText("INR 240000.00")).toBeInTheDocument();
    });
  });

  it("renders Phase 3 PRD versions, resolves stakeholder conflict, approves PRD, and lists tickets", async () => {
    authenticateMockUser();
    let conflictResolved = false;
    let prdApproved = false;

    const samplePrdContent = {
      executive_summary: "Role-gated CSV/JSON report export for collection reporting.",
      business_problem: "Operations teams need downloadable reports without exposing agent PII.",
      affected_users: ["Operations Manager", "Compliance Manager", "Collection Agents"],
      current_workflow: "Users view summary JSON only via API without export.",
      business_impact: "Eliminates manual spreadsheet copying.",
      goals: ["Export filtered CSV collection reports cleanly"],
      non_goals: ["Raw unmasked phone dump for all agents"],
      existing_capabilities: ["GET /reports/collection summary endpoint"],
      proposed_solution: "Role-gated CSV export endpoint with masked PII.",
      alternative_solutions: [
        {
          option: "Manager-only report download with PII masking",
          pros: ["Meets compliance rules"],
          cons: ["Agents request extracts via supervisor"],
          recommended: true,
        },
      ],
      rationale_and_tradeoffs: "Balances auditability and speed.",
      functional_requirements: ["GET /reports/collection/export?format=csv"],
      non_functional_requirements: ["Max 50,000 rows synchronously"],
      dependencies: ["Existing report service"],
      constraints: ["PII masking enforced"],
      edge_cases: ["Empty reporting date returns header-only CSV"],
      risks: ["Unauthorized data exfiltration if role guard omitted"],
      acceptance_criteria: [
        {
          id: "AC-1",
          criterion: "Only authorized manager roles can download CSV collection reports",
          verification_method: "Pytest RBAC integration test",
        },
      ],
      success_metrics: [
        {
          name: "Report export latency",
          value_or_target: "< 2s p95",
          source_type: "proposed_target",
          measurement_method: "API middleware duration",
        },
      ],
      baseline_metrics: [
        {
          name: "Current manual copy time",
          value_or_target: "unknown",
          source_type: "unknown",
          measurement_method: "Stakeholder confirmation pending",
        },
      ],
      open_questions: [],
      agreed_decisions: ["Only managers may download customer collection reports."],
      evidence_references: ["ev-p1"],
      unresolved_material_gaps: [],
    };

    const productCase = {
      id: "case-prod",
      reference_code: "RAI-0010",
      title: "Customer collection report export",
      original_request: "All agents should be able to download customer collection reports.",
      requester_identity: "ops-manager@resolveai.local",
      current_classification: "new_feature",
      classification_subtype: null,
      classification_provisional: false,
      status: "requirement_conflict",
      priority: "medium",
      priority_justification: null,
      context_summary: "Report export feature with access control conflict.",
      established_facts: ["Ops requested export", "Compliance restricted to managers"],
      missing_info: [],
      assumptions_challenged: [],
      human_review_reason: null,
      duplicate_of_case_id: null,
      version: 4,
      active_run_id: null,
      created_at: "2026-12-12T00:00:00Z",
      updated_at: "2026-12-12T00:00:01Z",
    };

    const buildDetail = () => ({
      case: {
        ...productCase,
        status: prdApproved
          ? "prd_approved"
          : conflictResolved
            ? "awaiting_stakeholder_approval"
            : "requirement_conflict",
      },
      active_conversation: {
        id: "conv-prod",
        case_id: "case-prod",
        title: "Product Thread",
        channel: "web",
        created_by_identity: "ops-manager@resolveai.local",
        is_active: true,
        created_at: "2026-12-12T00:00:00Z",
        updated_at: "2026-12-12T00:00:01Z",
        messages: [
          {
            id: "pm1",
            conversation_id: "conv-prod",
            case_id: "case-prod",
            sequence_number: 1,
            role: "user",
            author_identity: "ops-manager@resolveai.local",
            content: "All agents should be able to download customer collection reports.",
            metadata: null,
            created_at: "2026-12-12T00:00:00Z",
          },
        ],
      },
      classification_history: [],
      evidence: [],
      agent_runs: [],
      engineering_workspace: null,
      engineering_investigation: null,
      product_requirement: {
        id: "req-1",
        case_id: "case-prod",
        title: "Collection Report Export",
        business_objective: "Provide role-gated CSV exports.",
        current_version_number: 2,
        current_version_id: "prdv-2",
        owner_identity: "pm-lead@resolveai.local",
        stakeholder_identities: ["ops-manager@resolveai.local", "compliance-manager@resolveai.local"],
        status: prdApproved ? "approved" : conflictResolved ? "awaiting_approval" : "conflict",
        version: 3,
        created_at: "2026-12-12T00:00:00Z",
        updated_at: "2026-12-12T00:00:02Z",
        prd_versions: [
          {
            id: "prdv-2",
            requirement_id: "req-1",
            case_id: "case-prod",
            version_number: 2,
            previous_version_id: "prdv-1",
            content: samplePrdContent,
            change_summary: "Updated RBAC per compliance review",
            author_identity: "agent:pm-lead@resolveai.local",
            supporting_evidence_ids: ["ev-p1"],
            approval_status: prdApproved ? "approved" : "awaiting_approval",
            has_unresolved_material_gaps: false,
            created_at: "2026-12-12T00:00:02Z",
          },
          {
            id: "prdv-1",
            requirement_id: "req-1",
            case_id: "case-prod",
            version_number: 1,
            previous_version_id: null,
            content: samplePrdContent,
            change_summary: "Initial draft",
            author_identity: "agent:pm-lead@resolveai.local",
            supporting_evidence_ids: ["ev-p1"],
            approval_status: "superseded",
            has_unresolved_material_gaps: false,
            created_at: "2026-12-12T00:00:01Z",
          },
        ],
        decisions: [
          {
            id: "dec-1",
            requirement_id: "req-1",
            case_id: "case-prod",
            prd_version_id: "prdv-1",
            statement: "All agents should be able to download customer collection reports.",
            category: "access_control",
            stakeholder_identity: "ops-manager@resolveai.local",
            source_message_id: "pm1",
            supporting_evidence_ids: [],
            status: conflictResolved ? "superseded" : "agreed",
            superseded_by_decision_id: conflictResolved ? "dec-2" : null,
            created_at: "2026-12-12T00:00:01Z",
          },
        ],
        conflicts: [
          {
            id: "conf-1",
            requirement_id: "req-1",
            prd_version_id: "prdv-1",
            case_id: "case-prod",
            existing_decision_id: "dec-1",
            existing_statement: "All agents should be able to download customer collection reports.",
            conflicting_statement: "Only managers should be allowed to download customer collection reports.",
            stakeholder_a_identity: "ops-manager@resolveai.local",
            stakeholder_b_identity: "compliance-manager@resolveai.local",
            source_message_a_id: "pm1",
            source_message_b_id: null,
            explanation: "Direct access-control contradiction between agent-wide and manager-only download.",
            business_implications: "PII exposure risk vs operational friction.",
            technical_implications: "RBAC guard required on export endpoint.",
            resolution_options: ["Manager-only download", "Agent download with masked PII"],
            severity: "material",
            resolution_status: conflictResolved ? "resolved" : "unresolved",
            approved_resolution: conflictResolved ? "Manager-only download approved." : null,
            resolution_author_identity: conflictResolved ? "pm-lead@resolveai.local" : null,
            resolved_at: conflictResolved ? "2026-12-12T00:05:00Z" : null,
            created_at: "2026-12-12T00:01:00Z",
          },
        ],
        approvals: [],
        tickets: [
          {
            id: "tkt-1",
            case_id: "case-prod",
            requirement_id: "req-1",
            prd_version_id: "prdv-2",
            ticket_key: "ENG-RAI-0010-01",
            title: "Implement role-gated CSV export endpoint",
            description: "Add GET /reports/collection/export gated to manager roles.",
            scope: "sandbox/collection_app/services/reports.py",
            acceptance_criteria: ["Manager downloads succeed; agent role returns 403"],
            dependencies: ["Report service"],
            edge_cases: ["Empty date range"],
            priority: "high",
            assigned_role: "unassigned_engineering_queue",
            status: "ready",
            blocker_info: null,
            created_at: "2026-12-12T00:06:00Z",
            updated_at: "2026-12-12T00:06:00Z",
          },
        ],
      },
    });

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.endsWith("/api/v1/auth/me")) {
        return jsonResponse(PM_TEST_USER);
      }
      if (url.endsWith("/api/v1/health/live")) {
        return jsonResponse({ status: "alive", service: "ResolveAI", version: "0.1.0", environment: "test" });
      }
      if (url.endsWith("/api/v1/health/ready")) {
        return jsonResponse({
          status: "ready",
          service: "ResolveAI",
          version: "0.1.0",
          environment: "test",
          database: { connected: true, dialect: "sqlite", latency_ms: 1.0, error: null },
        });
      }
      if (url.includes("/api/v1/provider/status")) {
        return jsonResponse({
          provider: "gemini",
          model: "gemini-3.5-flash-lite",
          configured: true,
          available: true,
          checked_live: false,
          supports_tool_calling: true,
          latency_ms: null,
          error_code: null,
          message: "Configured",
        });
      }
      if (url.endsWith("/api/v1/actors")) {
        return jsonResponse([
          {
            identity: "pm-lead@resolveai.local",
            display_name: "Product Lead (Dev)",
            role: "product_manager",
            can_approve_prd: true,
            can_resolve_conflict: true,
          },
        ]);
      }
      if (url.endsWith("/api/v1/cases")) {
        return jsonResponse([productCase]);
      }
      if (url.endsWith("/api/v1/cases/case-prod")) {
        return jsonResponse(buildDetail());
      }
      if (url.endsWith("/api/v1/cases/case-prod/conflicts/conf-1/resolve")) {
        conflictResolved = true;
        return jsonResponse(buildDetail().product_requirement.conflicts[0]);
      }
      if (url.endsWith("/api/v1/cases/case-prod/prd/versions/prdv-2/decision")) {
        prdApproved = true;
        return jsonResponse({
          id: "appr-1",
          requirement_id: "req-1",
          prd_version_id: "prdv-2",
          case_id: "case-prod",
          required_role: "product_manager",
          status: "approved",
          decision_comments: "Approved after compliance resolution.",
          requested_by_identity: "agent:pm-lead@resolveai.local",
          approver_identity: "pm-lead@resolveai.local",
          decided_at: "2026-12-12T00:05:30Z",
          created_at: "2026-12-12T00:05:00Z",
        });
      }
      if (url.endsWith("/api/v1/prds")) {
        return jsonResponse([
          {
            id: "req-1",
            case_id: "case-prod",
            case_reference_code: "RAI-0010",
            title: "Collection Report Export",
            business_objective: "Provide role-gated CSV exports.",
            current_version_number: 2,
            current_version_id: "prdv-2",
            latest_approval_status: prdApproved ? "approved" : "awaiting_approval",
            unresolved_conflicts_count: conflictResolved ? 0 : 1,
            tickets_count: 1,
            status: "conflict",
            updated_at: "2026-12-12T00:00:02Z",
          },
        ]);
      }
      if (url.endsWith("/api/v1/cases/case-prod/product")) {
        return jsonResponse(buildDetail().product_requirement);
      }
      if (url.endsWith("/api/v1/tickets")) {
        return jsonResponse(buildDetail().product_requirement.tickets);
      }
      return jsonResponse({});
    });

    render(<App />);
    const nav = await screen.findByRole("navigation", { name: "Primary Navigation" });

    // Open Cases -> Open Product Case
    fireEvent.click(within(nav).getByRole("button", { name: /^Cases/i }));
    await waitFor(() => {
      expect(screen.getByText("RAI-0010")).toBeInTheDocument();
    });
    fireEvent.click(screen.getByRole("button", { name: /Open in Workspace/i }));

    await waitFor(() => {
      expect(screen.getAllByText(/PRD v2/i).length).toBeGreaterThanOrEqual(1);
      expect(screen.getByText(/UNRESOLVED \(APPROVAL BLOCKED\)/i)).toBeInTheDocument();
    });

    // Resolve conflict -> unblocks approval -> approve PRD
    fireEvent.change(screen.getByPlaceholderText(/Enter authorised human resolution/i), {
      target: { value: "Manager-only download approved." },
    });
    fireEvent.click(screen.getByRole("button", { name: /^Resolve$/i }));

    await waitFor(() => {
      expect(screen.getByText(/Resolved by pm-lead@resolveai.local/i)).toBeInTheDocument();
    });

    fireEvent.change(screen.getByPlaceholderText(/Enter stakeholder approval\/review comment/i), {
      target: { value: "Approved after compliance resolution." },
    });
    fireEvent.click(screen.getByRole("button", { name: /Approve PRD/i }));

    await waitFor(() => {
      expect(screen.getAllByText(/approved/i).length).toBeGreaterThanOrEqual(1);
    });

    // Navigate to PRDs and Tickets pages
    fireEvent.click(within(nav).getByRole("button", { name: /^PRDs/i }));
    await waitFor(() => {
      expect(screen.getByText(/Product Requirements & Immutable PRD Versions/i)).toBeInTheDocument();
    });

    fireEvent.click(within(nav).getByRole("button", { name: /Engineering Tickets/i }));
    await waitFor(() => {
      expect(screen.getByText("ENG-RAI-0010-01")).toBeInTheDocument();
      expect(screen.getByText("Implement role-gated CSV export endpoint")).toBeInTheDocument();
    });
  });

  it("gates unauthenticated users behind LoginPage and authenticates via demo login endpoint", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = String(input);
      if (url.endsWith("/api/v1/auth/demo-accounts")) {
        return jsonResponse({
          demo_auth_enabled: true,
          accounts: [
            {
              email: "ops-manager@resolveai.local",
              display_name: "Operations Manager (Demo)",
              role: "ops_stakeholder",
              demo_password_hint: "Configured via DEMO_ACCOUNT_PASSWORD",
            },
          ],
        });
      }
      if (url.endsWith("/api/v1/auth/login") && init?.method === "POST") {
        return jsonResponse({
          access_token: "signed-jwt-ops",
          token_type: "bearer",
          expires_at: "2026-12-13T00:00:00Z",
          user: {
            ...PM_TEST_USER,
            email: "ops-manager@resolveai.local",
            display_name: "Operations Manager (Demo)",
            role: "ops_stakeholder",
          },
        });
      }
      if (url.endsWith("/api/v1/health/live")) {
        return jsonResponse({ status: "alive", service: "ResolveAI", version: "0.1.0", environment: "test" });
      }
      if (url.endsWith("/api/v1/health/ready")) {
        return jsonResponse({
          status: "ready",
          service: "ResolveAI",
          version: "0.1.0",
          environment: "test",
          database: { connected: true, dialect: "sqlite", latency_ms: 1.0, error: null },
        });
      }
      return jsonResponse({});
    });

    render(<App />);

    await waitFor(() => {
      expect(screen.getByText("Sign in to ResolveAI")).toBeInTheDocument();
      expect(screen.getByText("Operations Manager (Demo)")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByText("Operations Manager (Demo)"));
    await waitFor(() => {
      expect(screen.getByLabelText(/Email Address/i)).toHaveValue("ops-manager@resolveai.local");
    });
    fireEvent.change(screen.getByLabelText(/^Password$/i), {
      target: { value: "ResolveAI!Demo2026" },
    });
    fireEvent.click(screen.getByRole("button", { name: /^Sign In$/i }));

    await waitFor(() => {
      expect(screen.getByText(/ops-manager@resolveai\.local • ops_stakeholder/i)).toBeInTheDocument();
    });
  });

  it("renders permission-aware Follow-ups, Knowledge versions, and Audit observability pages", async () => {
    const viewerUser = {
      ...PM_TEST_USER,
      email: "viewer@resolveai.local",
      display_name: "Audit Viewer (Demo)",
      role: "viewer",
      permissions: ["cases:read", "knowledge:read", "audit:read", "observability:read"],
    };
    authenticateMockUser(viewerUser);

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.endsWith("/api/v1/auth/me")) {
        return jsonResponse(viewerUser);
      }
      if (url.endsWith("/api/v1/followups")) {
        return jsonResponse([
          {
            id: "fu-1",
            case_id: "case-1",
            ticket_id: null,
            responsible_identity: "ops-manager@resolveai.local",
            reason: "Validate export acceptance criteria",
            follow_up_type: "resolution_validation",
            due_at: "2026-12-10T00:00:00Z",
            status: "reminded",
            reminder_count: 1,
            escalation_threshold: 3,
            last_notified_at: "2026-12-11T00:00:00Z",
            resolution_notes: null,
            acknowledged_at: null,
            resolved_at: null,
            created_by_identity: "system",
            created_at: "2026-12-09T00:00:00Z",
            updated_at: "2026-12-11T00:00:00Z",
          },
        ]);
      }
      if (url.includes("/api/v1/notifications")) {
        return jsonResponse([]);
      }
      if (url.includes("/api/v1/knowledge/kb-1")) {
        return jsonResponse({
          record: {
            id: "kb-1",
            slug: "outbound-calling-hours-policy",
            title: "Outbound Calling Policy",
            category: "business_policy",
            content: "Calls allowed 08:00-19:00 local time.",
            source_provenance: "policy_manual_v1",
            is_sample_sandbox: true,
            version: 1,
            status: "disputed",
            verification_status: "disputed",
            conflict_notes: "Requested exception under review",
            tags: ["calling"],
            created_at: "2026-12-09T00:00:00Z",
            updated_at: "2026-12-11T00:00:00Z",
          },
          versions: [
            {
              id: "kv-1",
              knowledge_record_id: "kb-1",
              version_number: 1,
              content: "Calls allowed 08:00-19:00 local time.",
              source_provenance: "policy_manual_v1",
              author_identity: "system",
              effective_date: "2026-12-09T00:00:00Z",
              verification_status: "disputed",
              previous_version_id: null,
              status: "disputed",
              change_reason: "Initial seed",
              created_at: "2026-12-09T00:00:00Z",
            },
          ],
        });
      }
      if (url.includes("/api/v1/knowledge")) {
        return jsonResponse([
          {
            id: "kb-1",
            slug: "outbound-calling-hours-policy",
            title: "Outbound Calling Policy",
            category: "business_policy",
            content: "Calls allowed 08:00-19:00 local time.",
            source_provenance: "policy_manual_v1",
            is_sample_sandbox: true,
            version: 1,
            status: "disputed",
            verification_status: "disputed",
            conflict_notes: "Requested exception under review",
            tags: ["calling"],
            created_at: "2026-12-09T00:00:00Z",
            updated_at: "2026-12-11T00:00:00Z",
          },
        ]);
      }
      if (url.includes("/api/v1/audit-events")) {
        return jsonResponse([
          {
            id: "aud-1",
            action: "auth.login_success",
            entity_type: "auth",
            entity_id: "u-viewer",
            actor_identity: "viewer@resolveai.local",
            previous_state: null,
            new_state: "authenticated",
            agent_run_id: null,
            details: { role: "viewer" },
            request_id: "req-1",
            created_at: "2026-12-12T00:00:00Z",
          },
        ]);
      }
      if (url.endsWith("/api/v1/observability/summary")) {
        return jsonResponse({
          total_cases: 3,
          open_tickets: 1,
          blocked_tickets: 0,
          overdue_follow_ups: 1,
          pending_follow_ups: 1,
          open_conflicts: 0,
          pending_approvals: 0,
          disputed_knowledge: 1,
          proposed_knowledge: 0,
          agent_runs_total: 4,
          agent_runs_completed: 4,
          agent_runs_failed: 0,
          total_tokens_consumed: 12000,
          avg_provider_latency_ms: 350.0,
          tool_executions_total: 9,
          patches_passed: 1,
          patches_failed: 0,
        });
      }
      if (url.endsWith("/api/v1/health/live")) {
        return jsonResponse({ status: "alive", service: "ResolveAI", version: "0.1.0", environment: "test" });
      }
      if (url.endsWith("/api/v1/health/ready")) {
        return jsonResponse({
          status: "ready",
          service: "ResolveAI",
          version: "0.1.0",
          environment: "test",
          database: { connected: true, dialect: "sqlite", latency_ms: 1.0, error: null },
        });
      }
      return jsonResponse({});
    });

    render(<App />);
    const nav = await screen.findByRole("navigation", { name: "Primary Navigation" });

    // Viewer opens Follow-ups -> Evaluate Due Follow-ups is NOT shown (permission-aware UI)
    fireEvent.click(within(nav).getByRole("button", { name: /Follow-ups/i }));
    await waitFor(() => {
      expect(screen.getByText("Validate export acceptance criteria")).toBeInTheDocument();
      expect(screen.queryByRole("button", { name: /Evaluate Due Follow-ups/i })).not.toBeInTheDocument();
    });

    // Viewer opens Knowledge -> inspects immutable versions, resolution buttons hidden
    fireEvent.click(within(nav).getByRole("button", { name: /^Knowledge$/i }));
    await waitFor(() => {
      expect(screen.getByText("Outbound Calling Policy")).toBeInTheDocument();
    });
    fireEvent.click(screen.getByText("Outbound Calling Policy"));
    await waitFor(() => {
      expect(screen.getByText(/Immutable Version History/i)).toBeInTheDocument();
      expect(screen.queryByRole("button", { name: /Confirm Current Active/i })).not.toBeInTheDocument();
    });

    // Audit & Observability renders real summary and audit event
    fireEvent.click(within(nav).getByRole("button", { name: /Audit/i }));
    await waitFor(() => {
      expect(screen.getByText("auth.login_success")).toBeInTheDocument();
      expect(screen.getByText(/12,000 tok/i)).toBeInTheDocument();
    });
  });

  it("renders grouped navigation, ResolveAI tagline, markdown AI output, and Switch Account auth flow", async () => {
    authenticateMockUser();
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = String(input);
      if (url.endsWith("/api/v1/auth/me")) {
        return jsonResponse(PM_TEST_USER);
      }
      if (url.endsWith("/api/v1/auth/demo-accounts")) {
        return jsonResponse({
          demo_auth_enabled: true,
          accounts: [
            {
              email: "compliance-manager@resolveai.local",
              display_name: "Compliance Manager (Demo)",
              role: "compliance_stakeholder",
              demo_password_hint: "Configured via DEMO_ACCOUNT_PASSWORD",
            },
          ],
        });
      }
      if (url.endsWith("/api/v1/auth/logout")) {
        return jsonResponse({ logged_out: true });
      }
      if (url.endsWith("/api/v1/auth/login") && init?.method === "POST") {
        return jsonResponse({
          access_token: "switched-jwt",
          token_type: "bearer",
          expires_at: "2026-12-13T00:00:00Z",
          user: {
            ...PM_TEST_USER,
            email: "compliance-manager@resolveai.local",
            display_name: "Compliance Manager (Demo)",
            role: "compliance_stakeholder",
          },
        });
      }
      if (url.endsWith("/api/v1/health/live")) {
        return jsonResponse({ status: "alive", service: "ResolveAI", version: "0.1.0", environment: "test" });
      }
      if (url.endsWith("/api/v1/health/ready")) {
        return jsonResponse({
          status: "ready",
          service: "ResolveAI",
          version: "0.1.0",
          environment: "test",
          database: { connected: true, dialect: "sqlite", latency_ms: 1.0, error: null },
        });
      }
      return jsonResponse({});
    });

    render(<App />);
    const nav = await screen.findByRole("navigation", { name: "Primary Navigation" });
    expect(within(nav).getByText("Operations")).toBeInTheDocument();
    expect(within(nav).getByText("Product and Engineering")).toBeInTheDocument();
    expect(within(nav).getByText("Governance")).toBeInTheDocument();
    expect(
      screen.getByText("From ambiguous requests to verified outcomes.")
    ).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Switch Account/i }));
    await waitFor(() => {
      expect(screen.getByText("Switch Authenticated Stakeholder")).toBeInTheDocument();
    });
    fireEvent.change(screen.getByLabelText(/Account Password/i), {
      target: { value: "ResolveAI!Demo2026" },
    });
    fireEvent.click(screen.getByText(/Compliance Manager \(Demo\)/i));

    await waitFor(() => {
      expect(
        screen.getByText(/compliance-manager@resolveai\.local • compliance_stakeholder/i)
      ).toBeInTheDocument();
    });
  });
});
