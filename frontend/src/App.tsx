import { useState } from "react";
import { Sidebar, TopBar } from "./components/AppShell";
import { NAV_ITEMS } from "./components/navItems";
import { PlannedModuleView } from "./components/PlannedModuleView";
import { useSystemHealth } from "./hooks/useSystemHealth";
import { OverviewPage } from "./pages/OverviewPage";
import type { NavSectionId } from "./types/api";

export function App() {
  const [activeSection, setActiveSection] = useState<NavSectionId>("overview");
  const [mobileOpen, setMobileOpen] = useState<boolean>(false);
  const health = useSystemHealth();

  const currentNav = NAV_ITEMS.find((item) => item.id === activeSection) ?? NAV_ITEMS[0];

  return (
    <div className="flex min-h-screen bg-slate-950 text-slate-100">
      <Sidebar
        activeSection={activeSection}
        onSelectSection={setActiveSection}
        mobileOpen={mobileOpen}
        onCloseMobile={() => setMobileOpen(false)}
      />

      <div className="flex min-w-0 flex-1 flex-col">
        <TopBar activeTitle={currentNav.label} onOpenMobile={() => setMobileOpen(true)} />

        <main className="mx-auto w-full max-w-6xl flex-1 p-4 sm:p-6">
          {activeSection === "overview" ? (
            <OverviewPage health={health} onNavigate={setActiveSection} />
          ) : (
            <PlannedModuleView item={currentNav} />
          )}
        </main>
      </div>
    </div>
  );
}

export default App;
