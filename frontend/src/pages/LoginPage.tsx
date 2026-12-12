import { FormEvent, useEffect, useState } from "react";
import { KeyRound, Loader2, ShieldCheck, Users } from "lucide-react";
import { fetchDemoAccounts, loginWithPassword } from "../services/authApi";
import type { AuthUser, DemoAccountInfo } from "../types/api";

interface LoginPageProps {
  onAuthenticated: (user: AuthUser) => void;
  sessionNotice?: string | null;
}

export function LoginPage({ onAuthenticated, sessionNotice }: LoginPageProps) {
  const [email, setEmail] = useState<string>("");
  const [password, setPassword] = useState<string>("");
  const [submitting, setSubmitting] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);
  const [demoEnabled, setDemoEnabled] = useState<boolean>(false);
  const [demoAccounts, setDemoAccounts] = useState<DemoAccountInfo[]>([]);

  useEffect(() => {
    let active = true;
    fetchDemoAccounts()
      .then((res) => {
        if (active) {
          setDemoEnabled(res.demo_auth_enabled);
          setDemoAccounts(res.accounts);
        }
      })
      .catch(() => {
        if (active) {
          setDemoEnabled(false);
          setDemoAccounts([]);
        }
      });
    return () => {
      active = false;
    };
  }, []);

  async function performLogin(targetEmail: string, targetPassword: string) {
    setSubmitting(true);
    setError(null);
    try {
      const resp = await loginWithPassword(targetEmail, targetPassword);
      onAuthenticated(resp.user);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Authentication failed");
    } finally {
      setSubmitting(false);
    }
  }

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    await performLogin(email.trim(), password);
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-950 p-4 text-slate-100">
      <div className="w-full max-w-md space-y-6 rounded-2xl border border-slate-800 bg-slate-900/90 p-6 shadow-2xl">
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-indigo-600 text-white">
            <ShieldCheck className="h-6 w-6" />
          </div>
          <div>
            <h1 className="text-lg font-semibold text-slate-100">Sign in to ResolveAI</h1>
            <p className="text-xs text-slate-400">
              Server-validated JWT authentication &amp; RBAC enabled
            </p>
          </div>
        </div>

        {sessionNotice && (
          <div className="rounded-lg border border-amber-500/40 bg-amber-950/30 p-3 text-xs text-amber-200">
            {sessionNotice}
          </div>
        )}

        {error && (
          <div
            role="alert"
            className="rounded-lg border border-rose-500/40 bg-rose-950/30 p-3 text-xs text-rose-200"
          >
            {error}
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label htmlFor="login-email" className="block text-xs font-medium text-slate-300">
              Email Address
            </label>
            <input
              id="login-email"
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="ops-manager@resolveai.local"
              className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100 focus:border-indigo-500 focus:outline-none"
            />
          </div>

          <div>
            <label htmlFor="login-password" className="block text-xs font-medium text-slate-300">
              Password
            </label>
            <input
              id="login-password"
              type="password"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="Enter password"
              className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100 focus:border-indigo-500 focus:outline-none"
            />
          </div>

          <button
            type="submit"
            disabled={submitting}
            className="flex w-full items-center justify-center gap-2 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-500 disabled:opacity-50"
          >
            {submitting ? <Loader2 className="h-4 w-4 animate-spin" /> : <KeyRound className="h-4 w-4" />}
            Sign In
          </button>
        </form>

        {demoEnabled && demoAccounts.length > 0 && (
          <div className="space-y-2.5 border-t border-slate-800 pt-4">
            <div className="flex items-center gap-1.5 text-xs font-medium text-slate-300">
              <Users className="h-3.5 w-3.5 text-indigo-400" />
              Demo Accounts (Authenticated via POST /api/v1/auth/login)
            </div>
            <p className="text-[11px] text-slate-400">
              Select a synthetic stakeholder account to authenticate with a real signed Bearer token:
            </p>
            <div className="grid gap-1.5">
              {demoAccounts.map((acc) => (
                <button
                  key={acc.email}
                  type="button"
                  disabled={submitting}
                  onClick={() => void performLogin(acc.email, acc.password_hint)}
                  className="flex items-center justify-between rounded-lg border border-slate-800 bg-slate-950/70 px-3 py-2 text-left text-xs hover:border-indigo-500/50 hover:bg-slate-800/70"
                >
                  <div>
                    <p className="font-medium text-slate-200">{acc.display_name}</p>
                    <p className="text-[11px] text-slate-400">{acc.email}</p>
                  </div>
                  <span className="rounded bg-indigo-500/15 px-2 py-0.5 font-mono text-[10px] text-indigo-300">
                    {acc.role}
                  </span>
                </button>
              ))}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
