import type { ApiEnvelope, LivenessData, ReadinessData } from "../types/api";

const DEFAULT_API_BASE_URL = "http://127.0.0.1:8000";

export function getApiBaseUrl(): string {
  const configured = import.meta.env.VITE_API_BASE_URL;
  if (typeof configured === "string" && configured.trim().length > 0) {
    return configured.trim().replace(/\/+$/, "");
  }
  return DEFAULT_API_BASE_URL;
}

async function fetchJson<T>(path: string, signal?: AbortSignal): Promise<ApiEnvelope<T>> {
  const url = `${getApiBaseUrl()}${path}`;
  const response = await fetch(url, {
    method: "GET",
    headers: { Accept: "application/json" },
    signal,
  });

  const payload = (await response.json()) as ApiEnvelope<T>;
  return payload;
}

export async function fetchLiveness(signal?: AbortSignal): Promise<ApiEnvelope<LivenessData>> {
  return fetchJson<LivenessData>("/api/v1/health/live", signal);
}

export async function fetchReadiness(signal?: AbortSignal): Promise<ApiEnvelope<ReadinessData>> {
  return fetchJson<ReadinessData>("/api/v1/health/ready", signal);
}
