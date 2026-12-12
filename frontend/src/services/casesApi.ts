import { getApiBaseUrl } from "./healthApi";
import type {
  ApiEnvelope,
  CaseDetailData,
  CaseInteractionData,
  CaseSummary,
  EngineeringReviewData,
  EngineeringWorkspaceData,
  KnowledgeRecordItem,
  ProviderStatusData,
} from "../types/api";

const AUTH_TOKEN_STORAGE_KEY = "resolveai_access_token";
let unauthorizedHandler: (() => void) | null = null;

export function setUnauthorizedHandler(handler: (() => void) | null): void {
  unauthorizedHandler = handler;
}

export function getAuthToken(): string | null {
  try {
    return window.sessionStorage.getItem(AUTH_TOKEN_STORAGE_KEY);
  } catch {
    return null;
  }
}

export function setAuthToken(token: string | null): void {
  try {
    if (token && token.trim()) {
      window.sessionStorage.setItem(AUTH_TOKEN_STORAGE_KEY, token.trim());
    } else {
      window.sessionStorage.removeItem(AUTH_TOKEN_STORAGE_KEY);
    }
  } catch {
    // Ignore storage unavailability in non-browser test runners
  }
}

export async function requestApi<T>(
  path: string,
  options?: RequestInit
): Promise<T> {
  const url = `${getApiBaseUrl()}${path}`;
  const token = getAuthToken();
  const response = await fetch(url, {
    ...options,
    headers: {
      Accept: "application/json",
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...(options?.headers ?? {}),
    },
  });

  if (response.status === 401 && unauthorizedHandler && !path.startsWith("/api/v1/auth/login")) {
    setAuthToken(null);
    unauthorizedHandler();
  }

  const payload = (await response.json()) as ApiEnvelope<T>;
  if (!response.ok || payload.status === "error" || payload.data === null) {
    const errMsg =
      payload.error?.message ?? `Request failed with status ${response.status}`;
    const errCode = payload.error?.code ?? `HTTP_${response.status}`;
    const error = new Error(errMsg) as Error & { code?: string };
    error.code = errCode;
    throw error;
  }
  return payload.data;
}

export async function listCases(params?: {
  status?: string;
  classification?: string;
  search?: string;
}): Promise<CaseSummary[]> {
  const qs = new URLSearchParams();
  if (params?.status) qs.set("status", params.status);
  if (params?.classification) qs.set("classification", params.classification);
  if (params?.search) qs.set("search", params.search);
  const suffix = qs.toString() ? `?${qs.toString()}` : "";
  return requestApi<CaseSummary[]>(`/api/v1/cases${suffix}`, { method: "GET" });
}

export async function getCaseDetail(caseId: string): Promise<CaseDetailData> {
  return requestApi<CaseDetailData>(`/api/v1/cases/${caseId}`, { method: "GET" });
}

export async function createCase(payload: {
  request_text: string;
  title?: string;
  run_agent?: boolean;
  visibility?: "team" | "restricted";
}): Promise<CaseInteractionData> {
  return requestApi<CaseInteractionData>("/api/v1/cases", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function submitFollowupMessage(
  caseId: string,
  payload: { content: string; conversation_id?: string; run_agent?: boolean }
): Promise<CaseInteractionData> {
  return requestApi<CaseInteractionData>(`/api/v1/cases/${caseId}/messages`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function retryAgentRun(
  caseId: string,
  conversationId?: string
): Promise<CaseInteractionData> {
  return requestApi<CaseInteractionData>(`/api/v1/cases/${caseId}/runs`, {
    method: "POST",
    body: JSON.stringify(
      conversationId ? { conversation_id: conversationId } : {}
    ),
  });
}

export async function fetchProviderStatus(
  verifyLive = false
): Promise<ProviderStatusData> {
  return requestApi<ProviderStatusData>(
    `/api/v1/provider/status?verify_live=${verifyLive ? "true" : "false"}`,
    { method: "GET" }
  );
}

export async function listKnowledge(query?: string): Promise<KnowledgeRecordItem[]> {
  const suffix = query ? `?query=${encodeURIComponent(query)}` : "";
  return requestApi<KnowledgeRecordItem[]>(`/api/v1/knowledge${suffix}`, {
    method: "GET",
  });
}

export async function startEngineeringInvestigation(
  caseId: string
): Promise<CaseInteractionData> {
  return requestApi<CaseInteractionData>(
    `/api/v1/cases/${caseId}/investigation/start`,
    { method: "POST" }
  );
}

export async function decideEngineeringReview(
  caseId: string,
  reviewId: string,
  payload: { decision: "approved" | "rejected"; notes?: string; create_pr?: boolean }
): Promise<EngineeringReviewData> {
  return requestApi<EngineeringReviewData>(
    `/api/v1/cases/${caseId}/reviews/${reviewId}/decision`,
    {
      method: "POST",
      body: JSON.stringify(payload),
    }
  );
}

export async function toggleWorkspaceFaultInjection(
  caseId: string,
  enabled: boolean
): Promise<EngineeringWorkspaceData> {
  return requestApi<EngineeringWorkspaceData>(
    `/api/v1/cases/${caseId}/workspace/fault-injection`,
    {
      method: "POST",
      body: JSON.stringify({ enabled }),
    }
  );
}
