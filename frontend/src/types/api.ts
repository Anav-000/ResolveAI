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

export type NavSectionId =
  | "overview"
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
