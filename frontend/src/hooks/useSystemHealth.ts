import { useCallback, useEffect, useState } from "react";
import { fetchLiveness, fetchReadiness, getApiBaseUrl } from "../services/healthApi";
import type { LivenessData, ReadinessData } from "../types/api";

export interface SystemHealthState {
  loading: boolean;
  apiReachable: boolean;
  liveness: LivenessData | null;
  readiness: ReadinessData | null;
  requestId: string | null;
  errorMessage: string | null;
  lastCheckedAt: string | null;
  apiBaseUrl: string;
  refresh: () => void;
}

export function useSystemHealth(): SystemHealthState {
  const [loading, setLoading] = useState<boolean>(true);
  const [apiReachable, setApiReachable] = useState<boolean>(false);
  const [liveness, setLiveness] = useState<LivenessData | null>(null);
  const [readiness, setReadiness] = useState<ReadinessData | null>(null);
  const [requestId, setRequestId] = useState<string | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [lastCheckedAt, setLastCheckedAt] = useState<string | null>(null);
  const [reloadNonce, setReloadNonce] = useState<number>(0);

  const refresh = useCallback(() => {
    setReloadNonce((n) => n + 1);
  }, []);

  useEffect(() => {
    const controller = new AbortController();

    async function loadHealth() {
      setLoading(true);
      setErrorMessage(null);
      try {
        const [liveRes, readyRes] = await Promise.all([
          fetchLiveness(controller.signal),
          fetchReadiness(controller.signal),
        ]);

        setApiReachable(true);
        setLiveness(liveRes.data);
        setRequestId(readyRes.meta?.request_id ?? liveRes.meta?.request_id ?? null);

        if (readyRes.status === "success" && readyRes.data) {
          setReadiness(readyRes.data);
        } else {
          const details = readyRes.error?.details as ReadinessData | undefined;
          setReadiness(details ?? null);
          setErrorMessage(readyRes.error?.message ?? "Backend reported not ready");
        }
        setLastCheckedAt(new Date().toISOString());
      } catch (err) {
        if (controller.signal.aborted) return;
        setApiReachable(false);
        setLiveness(null);
        setReadiness(null);
        setRequestId(null);
        setErrorMessage(
          err instanceof Error ? err.message : "Unable to reach ResolveAI backend API"
        );
        setLastCheckedAt(new Date().toISOString());
      } finally {
        if (!controller.signal.aborted) {
          setLoading(false);
        }
      }
    }

    void loadHealth();
    return () => controller.abort();
  }, [reloadNonce]);

  return {
    loading,
    apiReachable,
    liveness,
    readiness,
    requestId,
    errorMessage,
    lastCheckedAt,
    apiBaseUrl: getApiBaseUrl(),
    refresh,
  };
}
