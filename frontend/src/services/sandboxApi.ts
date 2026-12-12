import { getApiBaseUrl } from "./healthApi";
import type { ApiEnvelope } from "../types/api";

export interface SandboxHealth {
  status: string;
  sandbox_db: string;
  timezone: string;
  calling_window: string;
  fault_injection_enabled: boolean;
  is_sample_sandbox: boolean;
}

export interface SandboxDashboardSummary {
  reporting_date: string;
  timezone: string;
  currency: string;
  daily_collected_paise: number;
  daily_collected_inr: string;
  successful_payment_count: number;
  pending_payment_inr: string;
  pending_payment_count: number;
  reversed_payment_inr: string;
  reversed_payment_count: number;
  refunded_payment_inr: string;
  total_delinquent_principal_inr: string;
  reversed_payments: Array<{
    payment_ref: string;
    amount_inr: string;
    payment_method: string;
    reversal_reason: string | null;
    reversed_at: string | null;
  }>;
}

export interface SandboxPaymentItem {
  payment_id: number;
  payment_ref: string;
  account_ref: string;
  customer_name: string;
  amount_paise: number;
  amount_inr: string;
  status: string;
  payment_method: string;
  transaction_date: string;
  reversal_reason: string | null;
  reversed_at: string | null;
}

export interface SandboxCallingResult {
  allowed: boolean;
  reason_code: string;
  message: string;
  policy_name: string;
  permitted_window: string;
  customer_timezone: string;
  evaluated_local_time: string;
}

export interface SandboxLogEntry {
  timestamp: string;
  level: string;
  component: string;
  event: string;
  details: Record<string, unknown>;
}

async function fetchSandbox<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${getApiBaseUrl()}${path}`, {
    ...init,
    headers: {
      Accept: "application/json",
      "Content-Type": "application/json",
      ...(init?.headers ?? {}),
    },
  });
  const body = (await res.json()) as ApiEnvelope<T>;
  if (!res.ok || body.status === "error" || body.data === null) {
    throw new Error(body.error?.message ?? `Sandbox request failed (${res.status})`);
  }
  return body.data;
}

export function fetchSandboxHealth(): Promise<SandboxHealth> {
  return fetchSandbox<SandboxHealth>("/api/v1/sandbox/health");
}

export function fetchSandboxDashboard(date?: string): Promise<SandboxDashboardSummary> {
  const qs = date ? `?date=${encodeURIComponent(date)}` : "";
  return fetchSandbox<SandboxDashboardSummary>(`/api/v1/sandbox/dashboard/summary${qs}`);
}

export function fetchSandboxPayments(params?: {
  date?: string;
  status?: string;
}): Promise<{ count: number; items: SandboxPaymentItem[] }> {
  const qs = new URLSearchParams();
  if (params?.date) qs.set("date", params.date);
  if (params?.status) qs.set("status", params.status);
  const suffix = qs.toString() ? `?${qs.toString()}` : "";
  return fetchSandbox(`/api/v1/sandbox/payments${suffix}`);
}

export function checkSandboxCallingEligibility(payload: {
  agent_role: string;
  customer_timezone: string;
  local_time_iso?: string;
}): Promise<SandboxCallingResult> {
  return fetchSandbox<SandboxCallingResult>("/api/v1/sandbox/calling/eligibility", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function fetchSandboxLogs(limit = 20): Promise<{ count: number; entries: SandboxLogEntry[] }> {
  return fetchSandbox(`/api/v1/sandbox/logs?limit=${limit}`);
}

export function resetSandboxFixtures(): Promise<{ status: string }> {
  return fetchSandbox("/api/v1/sandbox/reset", { method: "POST" });
}
