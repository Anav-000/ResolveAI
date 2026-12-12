import { requestApi } from "./casesApi";
import type {
  AgentFeedbackItem,
  AuditEventItem,
  CaseResolutionOverview,
  EngineeringTicketData,
  FollowUpEvaluationResult,
  FollowUpItem,
  InAppNotificationItem,
  KnowledgeDetailData,
  KnowledgeRecordItem,
  KnowledgeVersionItem,
  ObservabilitySummaryData,
  ResolutionValidationItem,
  TicketDetailData,
} from "../types/api";

export async function getTicketDetail(ticketId: string): Promise<TicketDetailData> {
  return requestApi<TicketDetailData>(`/api/v1/tickets/${ticketId}`, { method: "GET" });
}

export async function assignTicket(
  ticketId: string,
  payload: { owner_identity: string; due_at?: string; reason?: string }
): Promise<EngineeringTicketData> {
  return requestApi<EngineeringTicketData>(`/api/v1/tickets/${ticketId}/assign`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function transitionTicketStatus(
  ticketId: string,
  payload: {
    status: string;
    reason: string;
    completion_evidence?: string;
    blocker_info?: string;
  }
): Promise<EngineeringTicketData> {
  return requestApi<EngineeringTicketData>(`/api/v1/tickets/${ticketId}/status`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function addTicketProgress(
  ticketId: string,
  payload: { note: string; blocker_info?: string; blocked_by_ticket_ids?: string[] }
): Promise<EngineeringTicketData> {
  return requestApi<EngineeringTicketData>(`/api/v1/tickets/${ticketId}/progress`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function listFollowUps(params?: {
  status?: string;
  case_id?: string;
}): Promise<FollowUpItem[]> {
  const qs = new URLSearchParams();
  if (params?.status) qs.set("status", params.status);
  if (params?.case_id) qs.set("case_id", params.case_id);
  const suffix = qs.toString() ? `?${qs.toString()}` : "";
  return requestApi<FollowUpItem[]>(`/api/v1/followups${suffix}`, { method: "GET" });
}

export async function evaluateFollowUps(asOf?: string): Promise<FollowUpEvaluationResult> {
  return requestApi<FollowUpEvaluationResult>("/api/v1/followups/evaluate", {
    method: "POST",
    body: JSON.stringify(asOf ? { as_of: asOf } : {}),
  });
}

export async function acknowledgeFollowUp(
  followUpId: string,
  notes?: string
): Promise<FollowUpItem> {
  return requestApi<FollowUpItem>(`/api/v1/followups/${followUpId}/acknowledge`, {
    method: "POST",
    body: JSON.stringify({ notes }),
  });
}

export async function resolveFollowUp(
  followUpId: string,
  notes?: string
): Promise<FollowUpItem> {
  return requestApi<FollowUpItem>(`/api/v1/followups/${followUpId}/resolve`, {
    method: "POST",
    body: JSON.stringify({ notes }),
  });
}

export async function listNotifications(
  allRecipients = false
): Promise<InAppNotificationItem[]> {
  return requestApi<InAppNotificationItem[]>(
    `/api/v1/notifications?all_recipients=${allRecipients}`,
    { method: "GET" }
  );
}

export async function markNotificationRead(
  notificationId: string
): Promise<InAppNotificationItem> {
  return requestApi<InAppNotificationItem>(`/api/v1/notifications/${notificationId}/read`, {
    method: "POST",
  });
}

export async function getCaseResolutionOverview(
  caseId: string
): Promise<CaseResolutionOverview> {
  return requestApi<CaseResolutionOverview>(`/api/v1/cases/${caseId}/resolution`, {
    method: "GET",
  });
}

export async function requestResolutionValidation(
  caseId: string,
  payload: {
    expected_outcome: string;
    observed_outcome: string;
    completion_evidence: string;
    is_sandbox_validation: boolean;
  }
): Promise<ResolutionValidationItem> {
  return requestApi<ResolutionValidationItem>(
    `/api/v1/cases/${caseId}/resolution/validate-request`,
    {
      method: "POST",
      body: JSON.stringify(payload),
    }
  );
}

export async function decideResolutionValidation(
  caseId: string,
  validationId: string,
  payload: {
    decision: "accepted" | "rejected";
    validation_notes: string;
    observed_outcome?: string;
    publish_approved_learning?: boolean;
  }
): Promise<ResolutionValidationItem> {
  return requestApi<ResolutionValidationItem>(
    `/api/v1/cases/${caseId}/resolution/${validationId}/decide`,
    {
      method: "POST",
      body: JSON.stringify(payload),
    }
  );
}

export async function reopenCase(
  caseId: string,
  reason: string,
  createFollowUp = true
): Promise<{ case_id: string; reference_code: string; status: string }> {
  return requestApi(`/api/v1/cases/${caseId}/reopen`, {
    method: "POST",
    body: JSON.stringify({ reason, create_follow_up: createFollowUp }),
  });
}

export async function submitAgentFeedback(
  caseId: string,
  payload: { rating: "helpful" | "needs_improvement" | "incorrect"; comment: string }
): Promise<AgentFeedbackItem> {
  return requestApi<AgentFeedbackItem>(`/api/v1/cases/${caseId}/feedback`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function listAllKnowledge(
  query?: string,
  includeInactive = true
): Promise<KnowledgeRecordItem[]> {
  const qs = new URLSearchParams();
  if (query) qs.set("query", query);
  qs.set("include_inactive", String(includeInactive));
  return requestApi<KnowledgeRecordItem[]>(`/api/v1/knowledge?${qs.toString()}`, {
    method: "GET",
  });
}

export async function getKnowledgeDetail(
  knowledgeId: string
): Promise<KnowledgeDetailData> {
  return requestApi<KnowledgeDetailData>(`/api/v1/knowledge/${knowledgeId}`, {
    method: "GET",
  });
}

export async function createKnowledgeRecord(payload: {
  title: string;
  category: string;
  content: string;
  source_provenance: string;
  tags: string[];
}): Promise<KnowledgeRecordItem> {
  return requestApi<KnowledgeRecordItem>("/api/v1/knowledge", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function proposeKnowledgeVersion(
  knowledgeId: string,
  payload: { content: string; source_provenance: string; change_reason: string }
): Promise<KnowledgeVersionItem> {
  return requestApi<KnowledgeVersionItem>(`/api/v1/knowledge/${knowledgeId}/versions`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function flagKnowledgeContradiction(
  knowledgeId: string,
  payload: { conflict_notes: string; conflicting_source?: string }
): Promise<KnowledgeRecordItem> {
  return requestApi<KnowledgeRecordItem>(`/api/v1/knowledge/${knowledgeId}/contradictions`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function resolveKnowledgeContradiction(
  knowledgeId: string,
  payload: {
    decision: "approve_current" | "mark_outdated" | "replace_content";
    resolution_notes: string;
    replacement_content?: string;
  }
): Promise<KnowledgeRecordItem> {
  return requestApi<KnowledgeRecordItem>(`/api/v1/knowledge/${knowledgeId}/resolve`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function approveKnowledgeVersion(
  knowledgeId: string,
  versionId: string,
  notes?: string
): Promise<KnowledgeRecordItem> {
  return requestApi<KnowledgeRecordItem>(
    `/api/v1/knowledge/${knowledgeId}/versions/${versionId}/approve`,
    {
      method: "POST",
      body: JSON.stringify({ notes }),
    }
  );
}

export async function listAuditEvents(params?: {
  action?: string;
  entity_type?: string;
  entity_id?: string;
}): Promise<AuditEventItem[]> {
  const qs = new URLSearchParams();
  if (params?.action) qs.set("action", params.action);
  if (params?.entity_type) qs.set("entity_type", params.entity_type);
  if (params?.entity_id) qs.set("entity_id", params.entity_id);
  const suffix = qs.toString() ? `?${qs.toString()}` : "";
  return requestApi<AuditEventItem[]>(`/api/v1/audit-events${suffix}`, {
    method: "GET",
  });
}

export async function fetchObservabilitySummary(): Promise<ObservabilitySummaryData> {
  return requestApi<ObservabilitySummaryData>("/api/v1/observability/summary", {
    method: "GET",
  });
}
