import { requestApi } from "./casesApi";
import type {
  ApprovalGovernanceOverview,
  ApprovalRecordData,
  CaseInteractionData,
  EngineeringTicketData,
  ProductRequirementDetailData,
  ProductRequirementListItem,
  RequirementConflictData,
  TrustedActorProfile,
} from "../types/api";

export async function listTrustedActors(): Promise<TrustedActorProfile[]> {
  return requestApi<TrustedActorProfile[]>("/api/v1/actors", { method: "GET" });
}

export async function listPRDs(): Promise<ProductRequirementListItem[]> {
  return requestApi<ProductRequirementListItem[]>("/api/v1/prds", { method: "GET" });
}

export async function getCaseProductDetail(
  caseId: string
): Promise<ProductRequirementDetailData | null> {
  return requestApi<ProductRequirementDetailData | null>(
    `/api/v1/cases/${caseId}/product`,
    { method: "GET" }
  );
}

export async function startProductPlanning(
  caseId: string
): Promise<CaseInteractionData> {
  return requestApi<CaseInteractionData>(`/api/v1/cases/${caseId}/product/start`, {
    method: "POST",
  });
}

export async function decidePRDVersion(
  caseId: string,
  versionId: string,
  payload: {
    decision: "approved" | "rejected" | "changes_requested";
    comments: string;
    expected_requirement_version?: number;
  }
): Promise<ApprovalRecordData> {
  return requestApi<ApprovalRecordData>(
    `/api/v1/cases/${caseId}/prd/versions/${versionId}/decision`,
    {
      method: "POST",
      body: JSON.stringify(payload),
    }
  );
}

export async function resolveRequirementConflict(
  caseId: string,
  conflictId: string,
  payload: {
    approved_resolution: string;
    supersede_existing_decision?: boolean;
    resolution_notes?: string;
  }
): Promise<RequirementConflictData> {
  return requestApi<RequirementConflictData>(
    `/api/v1/cases/${caseId}/conflicts/${conflictId}/resolve`,
    {
      method: "POST",
      body: JSON.stringify(payload),
    }
  );
}

export async function generateTicketsForPRD(
  caseId: string,
  versionId: string
): Promise<EngineeringTicketData[]> {
  return requestApi<EngineeringTicketData[]>(
    `/api/v1/cases/${caseId}/prd/versions/${versionId}/tickets/generate`,
    {
      method: "POST",
      body: JSON.stringify({}),
    }
  );
}

export async function fetchApprovalsGovernance(): Promise<ApprovalGovernanceOverview> {
  return requestApi<ApprovalGovernanceOverview>("/api/v1/approvals", {
    method: "GET",
  });
}

export async function listEngineeringTickets(
  caseId?: string
): Promise<EngineeringTicketData[]> {
  const qs = caseId ? `?case_id=${encodeURIComponent(caseId)}` : "";
  return requestApi<EngineeringTicketData[]>(`/api/v1/tickets${qs}`, {
    method: "GET",
  });
}
