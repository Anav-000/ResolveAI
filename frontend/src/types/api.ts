export interface ResponseMeta {
  request_id: string | null;
  timestamp: string;
}

export interface ErrorDetail {
  code: string;
  message: string;
  details?: unknown;
}

export interface ApiEnvelope<T> {
  status: "success" | "error";
  data: T | null;
  error: ErrorDetail | null;
  meta: ResponseMeta;
}

export interface LivenessData {
  status: "alive";
  service: string;
  version: string;
  environment: string;
}

export interface DatabaseCheckStatus {
  connected: boolean;
  dialect: string;
  latency_ms: number;
  error: string | null;
}

export interface ReadinessData {
  status: "ready" | "not_ready";
  service: string;
  version: string;
  environment: string;
  database: DatabaseCheckStatus;
}

export interface ProviderStatusData {
  provider: string;
  model: string;
  configured: boolean;
  available: boolean;
  checked_live: boolean;
  supports_tool_calling: boolean;
  latency_ms: number | null;
  error_code: string | null;
  message: string;
}

export interface CaseSummary {
  id: string;
  reference_code: string;
  title: string;
  original_request: string;
  requester_identity: string;
  owner_identity?: string | null;
  visibility?: string;
  resolution_status?: string | null;
  resolved_by_identity?: string | null;
  resolved_at?: string | null;
  current_classification: string;
  classification_subtype: string | null;
  classification_provisional: boolean;
  status: string;
  priority: string;
  priority_justification: string | null;
  context_summary: string | null;
  established_facts: string[];
  missing_info: string[];
  assumptions_challenged: string[];
  human_review_reason: string | null;
  duplicate_of_case_id: string | null;
  version: number;
  active_run_id: string | null;
  created_at: string;
  updated_at: string;
}

export interface CaseMessage {
  id: string;
  conversation_id: string;
  case_id: string;
  sequence_number: number;
  role: string;
  author_identity: string;
  content: string;
  metadata: Record<string, unknown> | null;
  created_at: string;
}

export interface ConversationData {
  id: string;
  case_id: string;
  title: string;
  channel: string;
  created_by_identity: string;
  is_active: boolean;
  created_at: string;
  updated_at: string;
  messages: CaseMessage[];
}

export interface ClassificationHistoryItem {
  id: string;
  case_id: string;
  previous_classification: string;
  new_classification: string;
  subtype: string | null;
  rationale: string;
  supporting_evidence_ids: string[];
  is_provisional: boolean;
  confidence: number | null;
  uncertainty_notes: string | null;
  source: string;
  created_at: string;
}

export interface EvidenceItem {
  id: string;
  case_id: string;
  evidence_type: string;
  source: string;
  content: string;
  provenance: string;
  verification_status: string;
  retrieved_at: string;
  metadata: Record<string, unknown> | null;
}

export interface ToolExecutionItem {
  id: string;
  agent_run_id: string;
  case_id: string;
  tool_name: string;
  arguments: Record<string, unknown>;
  result: Record<string, unknown> | null;
  success: boolean;
  error_message: string | null;
  duration_ms: number;
  is_mock: boolean;
  created_at: string;
}

export interface AgentRunItem {
  id: string;
  case_id: string;
  conversation_id: string;
  status: string;
  provider: string;
  model: string;
  started_at: string;
  completed_at: string | null;
  iterations: number;
  tool_calls_count: number;
  prompt_tokens: number | null;
  completion_tokens: number | null;
  total_tokens: number | null;
  latency_ms: number | null;
  error_code: string | null;
  error_message: string | null;
  stop_reason: string | null;
  tool_executions: ToolExecutionItem[];
}

export interface ProviderErrorNotice {
  code: string;
  message: string;
}

export interface EngineeringWorkspaceData {
  id: string;
  case_id: string;
  workspace_path: string;
  baseline_hash: string;
  current_hash: string;
  status: string;
  git_branch: string | null;
  fault_injection_enabled: boolean;
  created_at: string;
  updated_at: string;
}

export interface PatchAttemptData {
  id: string;
  investigation_id: string;
  case_id: string;
  attempt_number: number;
  baseline_hash: string;
  proposed_diff: string;
  patch_signature: string;
  rationale: string;
  expected_impact: string | null;
  supporting_evidence_ids: string[];
  affected_files: string[];
  validation_status: string;
  validation_error: string | null;
  application_status: string;
  rollback_status: string;
  pre_patch_hash: string | null;
  post_rollback_hash: string | null;
  created_at: string;
  updated_at: string;
}

export interface TestExecutionData {
  id: string;
  investigation_id: string;
  case_id: string;
  patch_attempt_id: string | null;
  target_type: string;
  command_identifier: string;
  exit_code: number;
  stdout: string;
  stderr: string;
  passed_count: number | null;
  failed_count: number | null;
  error_count: number | null;
  skipped_count: number | null;
  duration_ms: number;
  timed_out: boolean;
  execution_environment: string;
  fault_injection_active: boolean;
  created_at: string;
}

export interface EngineeringReviewData {
  id: string;
  investigation_id: string;
  case_id: string;
  patch_attempt_id: string;
  approval_status: string;
  approver_identity: string | null;
  decision_notes: string | null;
  git_branch: string | null;
  commit_sha: string | null;
  git_diff: string | null;
  pr_url: string | null;
  integration_status: string;
  failure_details: string | null;
  created_at: string;
  updated_at: string;
}

export interface EscalationData {
  id: string;
  case_id: string;
  investigation_id: string;
  reason: string;
  business_impact: string;
  reproduction_steps: string;
  evidence_ids: string[];
  attempted_patch_ids: string[];
  test_failure_summary: string;
  remaining_uncertainties: string;
  recommended_actions: string;
  status: string;
  created_at: string;
  updated_at: string;
}

export interface EngineeringInvestigationData {
  id: string;
  case_id: string;
  workspace_id: string | null;
  expected_behaviour: string | null;
  actual_behaviour: string | null;
  reproduction_status: string;
  investigation_summary: string | null;
  root_cause_hypothesis: string | null;
  supporting_evidence_ids: string[];
  status: string;
  patch_attempts_count: number;
  created_at: string;
  updated_at: string;
  patch_attempts: PatchAttemptData[];
  test_executions: TestExecutionData[];
  reviews: EngineeringReviewData[];
  escalations: EscalationData[];
}

export interface AlternativeOptionData {
  option: string;
  pros: string[];
  cons: string[];
  recommended: boolean;
}

export interface AcceptanceCriterionData {
  id: string;
  criterion: string;
  verification_method: string;
}

export interface MetricSpecData {
  name: string;
  value_or_target: string;
  source_type: "user_provided" | "proposed_target" | "unknown";
  measurement_method: string;
}

export interface StructuredPRDContent {
  executive_summary: string;
  business_problem: string;
  affected_users: string[];
  current_workflow: string;
  business_impact: string;
  goals: string[];
  non_goals: string[];
  existing_capabilities: string[];
  proposed_solution: string;
  alternative_solutions: AlternativeOptionData[];
  rationale_and_tradeoffs: string;
  functional_requirements: string[];
  non_functional_requirements: string[];
  dependencies: string[];
  constraints: string[];
  edge_cases: string[];
  risks: string[];
  acceptance_criteria: AcceptanceCriterionData[];
  success_metrics: MetricSpecData[];
  baseline_metrics: MetricSpecData[];
  open_questions: string[];
  agreed_decisions: string[];
  evidence_references: string[];
  unresolved_material_gaps: string[];
}

export interface PRDVersionData {
  id: string;
  requirement_id: string;
  case_id: string;
  version_number: number;
  previous_version_id: string | null;
  content: StructuredPRDContent;
  change_summary: string;
  author_identity: string;
  supporting_evidence_ids: string[];
  approval_status: string;
  has_unresolved_material_gaps: boolean;
  created_at: string;
}

export interface RequirementDecisionData {
  id: string;
  requirement_id: string;
  case_id: string;
  prd_version_id: string | null;
  statement: string;
  category: string;
  stakeholder_identity: string;
  source_message_id: string | null;
  supporting_evidence_ids: string[];
  status: string;
  superseded_by_decision_id: string | null;
  created_at: string;
}

export interface RequirementConflictData {
  id: string;
  requirement_id: string;
  prd_version_id: string | null;
  case_id: string;
  existing_decision_id: string | null;
  existing_statement: string;
  conflicting_statement: string;
  stakeholder_a_identity: string;
  stakeholder_b_identity: string;
  source_message_a_id: string | null;
  source_message_b_id: string | null;
  explanation: string;
  business_implications: string;
  technical_implications: string;
  resolution_options: string[];
  severity: string;
  resolution_status: string;
  approved_resolution: string | null;
  resolution_author_identity: string | null;
  resolved_at: string | null;
  created_at: string;
}

export interface ApprovalRecordData {
  id: string;
  requirement_id: string;
  prd_version_id: string;
  case_id: string;
  required_role: string;
  status: string;
  decision_comments: string | null;
  requested_by_identity: string;
  approver_identity: string | null;
  decided_at: string | null;
  created_at: string;
}

export interface TicketProgressNote {
  author_identity: string;
  note: string;
  created_at: string;
}

export interface EngineeringTicketData {
  id: string;
  case_id: string;
  requirement_id: string;
  prd_version_id: string;
  ticket_key: string;
  title: string;
  description: string;
  scope: string;
  acceptance_criteria: string[];
  dependencies: string[];
  edge_cases: string[];
  priority: string;
  assigned_role: string;
  status: string;
  blocker_info: string | null;
  owner_identity?: string | null;
  assignee_id?: string | null;
  due_at?: string | null;
  blocked_by_ticket_ids?: string[];
  progress_notes?: TicketProgressNote[];
  completion_evidence?: string | null;
  investigation_id?: string | null;
  created_at: string;
  updated_at: string;
}

export interface ProductRequirementDetailData {
  id: string;
  case_id: string;
  title: string;
  business_objective: string;
  current_version_number: number;
  current_version_id: string | null;
  owner_identity: string;
  stakeholder_identities: string[];
  status: string;
  version: number;
  created_at: string;
  updated_at: string;
  prd_versions: PRDVersionData[];
  decisions: RequirementDecisionData[];
  conflicts: RequirementConflictData[];
  approvals: ApprovalRecordData[];
  tickets: EngineeringTicketData[];
}

export interface ProductRequirementListItem {
  id: string;
  case_id: string;
  case_reference_code: string;
  title: string;
  business_objective: string;
  current_version_number: number;
  current_version_id: string | null;
  latest_approval_status: string | null;
  unresolved_conflicts_count: number;
  tickets_count: number;
  status: string;
  updated_at: string;
}

export interface ApprovalGovernanceOverview {
  approvals: ApprovalRecordData[];
  unresolved_conflicts: RequirementConflictData[];
  requirements: ProductRequirementListItem[];
}

export interface TrustedActorProfile {
  identity: string;
  display_name: string;
  role: string;
  can_approve_prd: boolean;
  can_resolve_conflict: boolean;
}

export interface CaseDetailData {
  case: CaseSummary;
  active_conversation: ConversationData | null;
  classification_history: ClassificationHistoryItem[];
  evidence: EvidenceItem[];
  agent_runs: AgentRunItem[];
  engineering_workspace: EngineeringWorkspaceData | null;
  engineering_investigation: EngineeringInvestigationData | null;
  product_requirement: ProductRequirementDetailData | null;
}

export interface CaseInteractionData {
  case: CaseSummary;
  conversation: ConversationData;
  latest_run: AgentRunItem | null;
  assistant_message: CaseMessage | null;
  provider_error: ProviderErrorNotice | null;
}

export interface KnowledgeRecordItem {
  id: string;
  slug: string;
  title: string;
  category: string;
  content: string;
  source_provenance: string;
  is_sample_sandbox: boolean;
  version: number;
  status: string;
  current_version_id?: string | null;
  verification_status?: string;
  conflict_notes?: string | null;
  approved_by_identity?: string | null;
  tags: string[];
  created_at: string;
  updated_at: string;
}

export interface AuthUser {
  id: string;
  email: string;
  display_name: string;
  role: string;
  permissions: string[];
  is_demo_account: boolean;
  expires_at?: string | null;
}

export interface AuthTokenResponse {
  access_token: string;
  token_type: string;
  expires_at: string;
  user: AuthUser;
}

export interface DemoAccountInfo {
  email: string;
  display_name: string;
  role: string;
  demo_password_hint?: string;
  password_hint?: string;
}

export interface DemoAccountsResponse {
  demo_auth_enabled: boolean;
  accounts: DemoAccountInfo[];
}

export interface TicketStatusHistoryItem {
  id: string;
  ticket_id: string;
  from_status: string | null;
  to_status: string;
  changed_by_identity: string;
  reason: string | null;
  created_at: string;
}

export interface TicketDetailData {
  ticket_id: string;
  ticket_key: string;
  title: string;
  status: string;
  owner_identity: string | null;
  assignee_id: string | null;
  due_at: string | null;
  blocked_by_ticket_ids: string[];
  progress_notes: TicketProgressNote[];
  completion_evidence: string | null;
  blocker_info: string | null;
  history: TicketStatusHistoryItem[];
}

export interface FollowUpItem {
  id: string;
  case_id: string | null;
  ticket_id: string | null;
  responsible_identity: string;
  reason: string;
  follow_up_type: string;
  due_at: string;
  status: string;
  reminder_count: number;
  escalation_threshold: number;
  last_notified_at: string | null;
  resolution_notes: string | null;
  acknowledged_at: string | null;
  resolved_at: string | null;
  created_by_identity: string;
  created_at: string;
  updated_at: string;
}

export interface InAppNotificationItem {
  id: string;
  follow_up_id: string | null;
  case_id: string | null;
  recipient_identity: string;
  title: string;
  message: string;
  severity: string;
  is_read: boolean;
  read_at: string | null;
  created_at: string;
}

export interface FollowUpEvaluationResult {
  evaluated_at: string;
  due_checked: number;
  notifications_created: number;
  escalated_count: number;
}

export interface KnowledgeVersionItem {
  id: string;
  knowledge_record_id: string;
  version_number: number;
  content: string;
  source_provenance: string;
  author_identity: string;
  effective_date: string;
  verification_status: string;
  previous_version_id: string | null;
  status: string;
  change_reason: string | null;
  created_at: string;
}

export interface KnowledgeDetailData {
  record: KnowledgeRecordItem;
  versions: KnowledgeVersionItem[];
}

export interface ResolutionValidationItem {
  id: string;
  case_id: string;
  requested_by_identity: string;
  expected_outcome: string;
  observed_outcome: string | null;
  completion_evidence: string | null;
  is_sandbox_validation: boolean;
  status: string;
  validator_identity: string | null;
  validation_notes: string | null;
  validated_at: string | null;
  created_at: string;
}

export interface AgentFeedbackItem {
  id: string;
  case_id: string;
  message_id: string | null;
  author_identity: string;
  rating: string;
  comment: string;
  created_at: string;
}

export interface CaseResolutionOverview {
  validations: ResolutionValidationItem[];
  follow_ups: FollowUpItem[];
  feedback: AgentFeedbackItem[];
}

export interface AuditEventItem {
  id: string;
  action: string;
  entity_type: string;
  entity_id: string | null;
  actor_identity: string | null;
  previous_state: string | null;
  new_state: string | null;
  agent_run_id: string | null;
  details: Record<string, unknown> | null;
  request_id: string | null;
  created_at: string;
}

export interface ObservabilitySummaryData {
  total_cases: number;
  open_tickets: number;
  blocked_tickets: number;
  overdue_follow_ups: number;
  pending_follow_ups: number;
  open_conflicts: number;
  pending_approvals: number;
  disputed_knowledge: number;
  proposed_knowledge: number;
  agent_runs_total: number;
  agent_runs_completed: number;
  agent_runs_failed: number;
  total_tokens_consumed: number;
  avg_provider_latency_ms: number | null;
  tool_executions_total: number;
  patches_passed: number;
  patches_failed: number;
}

export type NavSectionId =
  | "overview"
  | "workspace"
  | "cases"
  | "sandbox"
  | "prds"
  | "approvals"
  | "tickets"
  | "followups"
  | "knowledge"
  | "audit"
  | "evaluations";

export type NavGroupId = "operations" | "product_engineering" | "governance";

export interface NavItem {
  id: NavSectionId;
  label: string;
  group: NavGroupId;
  phase: string;
  implemented: boolean;
  description: string;
}
