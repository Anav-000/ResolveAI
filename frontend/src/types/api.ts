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

export interface CaseDetailData {
  case: CaseSummary;
  active_conversation: ConversationData | null;
  classification_history: ClassificationHistoryItem[];
  evidence: EvidenceItem[];
  agent_runs: AgentRunItem[];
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
  tags: string[];
  created_at: string;
  updated_at: string;
}

export type NavSectionId =
  | "overview"
  | "workspace"
  | "cases"
  | "sandbox"
  | "prds"
  | "knowledge"
  | "evaluations";

export interface NavItem {
  id: NavSectionId;
  label: string;
  phase: string;
  implemented: boolean;
  description: string;
}
