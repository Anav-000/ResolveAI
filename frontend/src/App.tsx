import { useEffect, useState } from "react";
import { X } from "lucide-react";
import { Sidebar, TopBar } from "./components/AppShell";
import { NAV_ITEMS } from "./components/navItems";
import { PlannedModuleView } from "./components/PlannedModuleView";
import { useSystemHealth } from "./hooks/useSystemHealth";
import { ApprovalsPage } from "./pages/ApprovalsPage";
import { AuditPage } from "./pages/AuditPage";
import { CasesPage } from "./pages/CasesPage";
import { FollowUpsPage } from "./pages/FollowUpsPage";
import { KnowledgePage } from "./pages/KnowledgePage";
import { LoginPage } from "./pages/LoginPage";
import { OverviewPage } from "./pages/OverviewPage";
import { PRDsPage } from "./pages/PRDsPage";
import { SandboxPage } from "./pages/SandboxPage";
import { TicketsPage } from "./pages/TicketsPage";
import { WorkspacePage } from "./pages/WorkspacePage";
import {
  fetchCurrentUser,
  fetchDemoAccounts,
  loginWithPassword,
  logoutSession,
} from "./services/authApi";
import { getAuthToken, setAuthToken, setUnauthorizedHandler } from "./services/casesApi";
import type { AuthUser, DemoAccountInfo, NavSectionId } from "./types/api";

export function App() {
  const [activeSection, setActiveSection] = useState<NavSectionId>("overview");
  const [selectedCaseId, setSelectedCaseId] = useState<string | null>(null);
  const [mobileOpen, setMobileOpen] = useState<boolean>(false);
  const [currentUser, setCurrentUser] = useState<AuthUser | null>(null);
  const [checkingAuth, setCheckingAuth] = useState<boolean>(true);
  const [sessionNotice, setSessionNotice] = useState<string | null>(null);
  const [demoAccounts, setDemoAccounts] = useState<DemoAccountInfo[]>([]);
  const [demoEnabled, setDemoEnabled] = useState<boolean>(false);
  const [switchModalOpen, setSwitchModalOpen] = useState<boolean>(false);
  const [switchPassword, setSwitchPassword] = useState<string>("");
  const [switching, setSwitching] = useState<boolean>(false);
  const [switchError, setSwitchError] = useState<string | null>(null);
  const health = useSystemHealth();

  useEffect(() => {
    setUnauthorizedHandler(() => {
      setCurrentUser(null);
      setSessionNotice("Your session expired or was revoked. Please sign in again.");
    });
    const token = getAuthToken();
    if (!token) {
      setCheckingAuth(false);
    } else {
      fetchCurrentUser()
        .then((user) => {
          setCurrentUser(user);
        })
        .catch(() => {
          setAuthToken(null);
          setCurrentUser(null);
        })
        .finally(() => {
          setCheckingAuth(false);
        });
    }
    fetchDemoAccounts()
      .then((res) => {
        setDemoEnabled(res.demo_auth_enabled);
        setDemoAccounts(res.accounts);
      })
      .catch(() => {
        setDemoEnabled(false);
        setDemoAccounts([]);
      });
    return () => setUnauthorizedHandler(null);
  }, []);

  async function handleLogout() {
    await logoutSession();
    setCurrentUser(null);
    setSelectedCaseId(null);
    setActiveSection("overview");
    setSessionNotice("Signed out cleanly.");
  }

  async function handleSwitchStakeholder(acc: DemoAccountInfo) {
    if (switchPassword.trim().length === 0) {
      setSwitchError(
        `Enter the account password (${acc.demo_password_hint ?? "DEMO_ACCOUNT_PASSWORD"}) before switching to ${acc.email}.`
      );
      return;
    }
    setSwitching(true);
    setSwitchError(null);
    try {
      await logoutSession().catch(() => undefined);
      const resp = await loginWithPassword(acc.email, switchPassword);
      setCurrentUser(resp.user);
      setSwitchPassword("");
      setSwitchModalOpen(false);
    } catch (err) {
      setSwitchError(err instanceof Error ? err.message : "Failed to switch stakeholder");
    } finally {
      setSwitching(false);
    }
  }

  if (checkingAuth) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-50 text-xs font-medium text-slate-500">
        Verifying authenticated session...
      </div>
    );
  }

  if (!currentUser) {
    return (
      <LoginPage
        sessionNotice={sessionNotice}
        onAuthenticated={(user) => {
          setCurrentUser(user);
          setSessionNotice(null);
        }}
      />
    );
  }

  const currentNav = NAV_ITEMS.find((item) => item.id === activeSection) ?? NAV_ITEMS[0];

  function handleOpenCase(caseId: string) {
    setSelectedCaseId(caseId);
    setActiveSection("workspace");
  }

  return (
    <div className="flex min-h-screen bg-slate-50 text-slate-900">
      <Sidebar
        activeSection={activeSection}
        onSelectSection={setActiveSection}
        mobileOpen={mobileOpen}
        onCloseMobile={() => setMobileOpen(false)}
      />

      <div className="flex min-w-0 flex-1 flex-col">
        <TopBar
          activeTitle={currentNav.label}
          activeDescription={currentNav.description}
          onOpenMobile={() => setMobileOpen(true)}
          currentUser={currentUser}
          health={health}
          canSwitchDemoUser={demoEnabled && demoAccounts.length > 0}
          onOpenSwitchUser={() => {
            setSwitchError(null);
            setSwitchPassword("");
            setSwitchModalOpen(true);
          }}
          onLogout={() => void handleLogout()}
        />

        <main className="mx-auto w-full max-w-7xl flex-1 p-4 sm:p-6">
          {activeSection === "overview" ? (
            <OverviewPage health={health} onNavigate={setActiveSection} />
          ) : activeSection === "workspace" ? (
            <WorkspacePage
              selectedCaseId={selectedCaseId}
              onSelectCaseId={setSelectedCaseId}
              currentUser={currentUser}
            />
          ) : activeSection === "cases" ? (
            <CasesPage onOpenCase={handleOpenCase} />
          ) : activeSection === "sandbox" ? (
            <SandboxPage currentUser={currentUser} />
          ) : activeSection === "prds" ? (
            <PRDsPage onOpenCase={handleOpenCase} />
          ) : activeSection === "approvals" ? (
            <ApprovalsPage currentUser={currentUser} onOpenCase={handleOpenCase} />
          ) : activeSection === "tickets" ? (
            <TicketsPage currentUser={currentUser} onOpenCase={handleOpenCase} />
          ) : activeSection === "followups" ? (
            <FollowUpsPage currentUser={currentUser} onOpenCase={handleOpenCase} />
          ) : activeSection === "knowledge" ? (
            <KnowledgePage currentUser={currentUser} />
          ) : activeSection === "audit" ? (
            <AuditPage />
          ) : (
            <PlannedModuleView item={currentNav} />
          )}
        </main>
      </div>

      {switchModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4 backdrop-blur-xs">
          <div className="w-full max-w-md rounded-xl border border-slate-200 bg-white p-5 shadow-lg space-y-4">
            <div className="flex items-center justify-between border-b border-slate-200 pb-3">
              <div>
                <h2 className="text-sm font-semibold text-slate-900">
                  Switch Authenticated Stakeholder
                </h2>
                <p className="text-[11px] text-slate-500">
                  Re-authenticates via POST /api/v1/auth/login with signed JWT session exchange.
                </p>
              </div>
              <button
                type="button"
                onClick={() => setSwitchModalOpen(false)}
                className="rounded p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-700"
                aria-label="Close account switcher"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            {switchError && (
              <div className="rounded-lg border border-rose-200 bg-rose-50 p-2.5 text-xs text-rose-700">
                {switchError}
              </div>
            )}

            <div>
              <label
                htmlFor="switch-account-password"
                className="block text-[11px] font-semibold text-slate-700"
              >
                Account Password (real backend authentication)
              </label>
              <input
                id="switch-account-password"
                type="password"
                value={switchPassword}
                onChange={(e) => setSwitchPassword(e.target.value)}
                placeholder="Enter password (e.g. DEMO_ACCOUNT_PASSWORD)"
                className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs text-slate-900 focus:border-indigo-500 focus:ring-1 focus:ring-indigo-500 focus:outline-none"
              />
            </div>

            <div className="space-y-2">
              {demoAccounts.map((acc) => {
                const isCurrent = acc.email === currentUser.email;
                return (
                  <button
                    key={acc.email}
                    type="button"
                    disabled={switching || isCurrent}
                    onClick={() => void handleSwitchStakeholder(acc)}
                    className={`flex w-full items-center justify-between rounded-lg border px-3 py-2.5 text-left text-xs transition ${
                      isCurrent
                        ? "border-indigo-300 bg-indigo-50/80 text-indigo-900"
                        : "border-slate-200 bg-white hover:border-indigo-300 hover:bg-slate-50"
                    }`}
                  >
                    <div>
                      <p className="font-semibold text-slate-900">
                        {acc.display_name} {isCurrent ? "(Current)" : ""}
                      </p>
                      <p className="text-[11px] text-slate-500">{acc.email}</p>
                    </div>
                    <span className="rounded border border-slate-200 bg-slate-100 px-2 py-0.5 font-mono text-[10px] font-medium text-slate-700">
                      {acc.role}
                    </span>
                  </button>
                );
              })}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
export default App;
