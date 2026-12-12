import { useEffect, useState } from "react";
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
import { fetchCurrentUser, logoutSession } from "./services/authApi";
import { getAuthToken, setAuthToken, setUnauthorizedHandler } from "./services/casesApi";
import type { AuthUser, NavSectionId } from "./types/api";

export function App() {
  const [activeSection, setActiveSection] = useState<NavSectionId>("overview");
  const [selectedCaseId, setSelectedCaseId] = useState<string | null>(null);
  const [mobileOpen, setMobileOpen] = useState<boolean>(false);
  const [currentUser, setCurrentUser] = useState<AuthUser | null>(null);
  const [checkingAuth, setCheckingAuth] = useState<boolean>(true);
  const [sessionNotice, setSessionNotice] = useState<string | null>(null);
  const health = useSystemHealth();

  useEffect(() => {
    setUnauthorizedHandler(() => {
      setCurrentUser(null);
      setSessionNotice("Your session expired or was revoked. Please sign in again.");
    });
    const token = getAuthToken();
    if (!token) {
      setCheckingAuth(false);
      return;
    }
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
    return () => setUnauthorizedHandler(null);
  }, []);

  async function handleLogout() {
    await logoutSession();
    setCurrentUser(null);
    setSelectedCaseId(null);
    setActiveSection("overview");
    setSessionNotice("Signed out cleanly.");
  }

  if (checkingAuth) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-950 text-xs text-slate-400">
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
    <div className="flex min-h-screen bg-slate-950 text-slate-100">
      <Sidebar
        activeSection={activeSection}
        onSelectSection={setActiveSection}
        mobileOpen={mobileOpen}
        onCloseMobile={() => setMobileOpen(false)}
      />

      <div className="flex min-w-0 flex-1 flex-col">
        <TopBar
          activeTitle={currentNav.label}
          onOpenMobile={() => setMobileOpen(true)}
          currentUser={currentUser}
          onLogout={() => void handleLogout()}
        />

        <main className="mx-auto w-full max-w-6xl flex-1 p-4 sm:p-6">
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
            <SandboxPage />
          ) : activeSection === "prds" ? (
            <PRDsPage onOpenCase={handleOpenCase} />
          ) : activeSection === "approvals" ? (
            <ApprovalsPage onOpenCase={handleOpenCase} />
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
    </div>
  );
}
export default App;
