import { requestApi, setAuthToken } from "./casesApi";
import type { AuthTokenResponse, AuthUser, DemoAccountsResponse } from "../types/api";

export async function loginWithPassword(
  email: string,
  password: string
): Promise<AuthTokenResponse> {
  const result = await requestApi<AuthTokenResponse>("/api/v1/auth/login", {
    method: "POST",
    body: JSON.stringify({ email, password }),
  });
  setAuthToken(result.access_token);
  return result;
}

export async function fetchCurrentUser(): Promise<AuthUser> {
  return requestApi<AuthUser>("/api/v1/auth/me", { method: "GET" });
}

export async function logoutSession(): Promise<void> {
  try {
    await requestApi<{ logged_out: boolean }>("/api/v1/auth/logout", {
      method: "POST",
    });
  } finally {
    setAuthToken(null);
  }
}

export async function fetchDemoAccounts(): Promise<DemoAccountsResponse> {
  return requestApi<DemoAccountsResponse>("/api/v1/auth/demo-accounts", {
    method: "GET",
  });
}
