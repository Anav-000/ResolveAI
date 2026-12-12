import { FormEvent, useEffect, useRef, useState } from "react";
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
  const [infoNotice, setInfoNotice] = useState<string | null>(null);
  const passwordInputRef = useRef<HTMLInputElement | null>(null);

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
    setInfoNotice(null);
    await performLogin(email.trim(), password);
  }

  function handleSelectDemoAccount(acc: DemoAccountInfo) {
    setEmail(acc.email);
    setError(null);
    if (password.trim().length > 0) {
      setInfoNotice(null);
      void performLogin(acc.email, password);
      return;
    }
    const hint = acc.demo_password_hint || acc.password_hint || "Configured via DEMO_ACCOUNT_PASSWORD";
    setInfoNotice(`Selected ${acc.display_name} (${acc.email}). Enter password (${hint}) and click Sign In.`);
    passwordInputRef.current?.focus();
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-50 p-4 text-slate-900">
      <div className="w-full max-w-md space-y-6 rounded-2xl border border-slate-200 bg-white p-7 shadow-sm">
        <div className="flex items-center gap-3">
          <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-indigo-600 text-white shadow-sm">
            <ShieldCheck className="h-6 w-6" />
          </div>
          <div>
            <h1 className="text-lg font-bold tracking-tight text-slate-900">Sign in to ResolveAI</h1>
            <p className="text-xs text-slate-500">
              From ambiguous requests to verified outcomes.
            </p>
          </div>
        </div>

        {sessionNotice && (
          <div className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-800">
            {sessionNotice}
          </div>
        )}

        {infoNotice && (
          <div className="rounded-lg border border-indigo-200 bg-indigo-50 p-3 text-xs text-indigo-800">
            {infoNotice}
          </div>
        )}

        {error && (
          <div
            role="alert"
            className="rounded-lg border border-rose-200 bg-rose-50 p-3 text-xs font-medium text-rose-700"
          >
            {error}
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label htmlFor="login-email" className="block text-xs font-semibold text-slate-700">
              Email Address
            </label>
            <input
              id="login-email"
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="ops-manager@resolveai.local"
              className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-indigo-500 focus:ring-1 focus:ring-indigo-500 focus:outline-none"
            />
          </div>

          <div>
            <label htmlFor="login-password" className="block text-xs font-semibold text-slate-700">
              Password
            </label>
            <input
              ref={passwordInputRef}
              id="login-password"
              type="password"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="Enter password"
              className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-indigo-500 focus:ring-1 focus:ring-indigo-500 focus:outline-none"
            />
          </div>

          <button
            type="submit"
            disabled={submitting}
            className="flex w-full items-center justify-center gap-2 rounded-lg bg-indigo-600 px-4 py-2.5 text-sm font-medium text-white transition hover:bg-indigo-700 disabled:opacity-50"
          >
            {submitting ? <Loader2 className="h-4 w-4 animate-spin" /> : <KeyRound className="h-4 w-4" />}
            Sign In
          </button>
        </form>

        {demoEnabled && demoAccounts.length > 0 && (
          <div className="space-y-2.5 border-t border-slate-200 pt-4">
            <div className="flex items-center gap-1.5 text-xs font-semibold text-slate-700">
              <Users className="h-3.5 w-3.5 text-indigo-600" />
              Synthetic Demo Accounts (Real Password Auth)
            </div>
            <p className="text-[11px] text-slate-500">
              Select a synthetic role profile to authenticate via <code className="font-mono">POST /api/v1/auth/login</code>:
            </p>
            <div className="grid gap-1.5">
              {demoAccounts.map((acc) => (
                <button
                  key={acc.email}
                  type="button"
                  disabled={submitting}
                  onClick={() => handleSelectDemoAccount(acc)}
                  className="flex items-center justify-between rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-left text-xs transition hover:border-indigo-300 hover:bg-indigo-50/60"
                >
                  <div>
                    <p className="font-semibold text-slate-800">{acc.display_name}</p>
                    <p className="text-[11px] text-slate-500">{acc.email}</p>
                  </div>
                  <span className="rounded-md border border-indigo-200 bg-white px-2 py-0.5 font-mono text-[10px] font-medium text-indigo-700">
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
