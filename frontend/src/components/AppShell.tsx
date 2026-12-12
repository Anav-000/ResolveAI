import {
  Activity,
  Bell,
  BookOpen,
  ClipboardCheck,
  ClipboardList,
  FileText,
  FlaskConical,
  FolderKanban,
  LogOut,
  Menu,
  MessageSquareCode,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
  Ticket,
  Users,
  X,
} from "lucide-react";
import type { SystemHealthState } from "../hooks/useSystemHealth";
import type { AuthUser, NavGroupId, NavSectionId } from "../types/api";
import { NAV_GROUP_LABELS, NAV_ITEMS } from "./navItems";

const ICON_MAP: Record<NavSectionId, typeof Activity> = {
  overview: Activity,
  workspace: MessageSquareCode,
  cases: FolderKanban,
  sandbox: FlaskConical,
  prds: FileText,
  approvals: ClipboardCheck,
  tickets: Ticket,
  followups: Bell,
  knowledge: BookOpen,
  audit: ShieldAlert,
  evaluations: ClipboardList,
};

const GROUP_ORDER: NavGroupId[] = ["operations", "product_engineering", "governance"];

interface SidebarProps {
  activeSection: NavSectionId;
  onSelectSection: (id: NavSectionId) => void;
  mobileOpen: boolean;
  onCloseMobile: () => void;
}

export function Sidebar({
  activeSection,
  onSelectSection,
  mobileOpen,
  onCloseMobile,
}: SidebarProps) {
  const navContent = (
    <div className="flex h-full flex-col border-r border-slate-200 bg-white px-3.5 py-5">
      <div className="mb-6 flex items-center justify-between px-2">
        <div className="flex items-center gap-2.5">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-indigo-600 text-white shadow-sm">
            <ShieldCheck className="h-5 w-5" />
          </div>
          <div>
            <p className="text-sm font-bold tracking-tight text-slate-900">ResolveAI</p>
            <p className="text-[11px] leading-tight text-slate-500">
              From ambiguous requests to verified outcomes.
            </p>
          </div>
        </div>
        <button
          type="button"
          onClick={onCloseMobile}
          className="rounded-md p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-700 lg:hidden"
          aria-label="Close navigation"
        >
          <X className="h-5 w-5" />
        </button>
      </div>

      <nav aria-label="Primary Navigation" className="flex-1 space-y-5 overflow-y-auto pr-1">
        {GROUP_ORDER.map((groupId) => {
          const groupItems = NAV_ITEMS.filter((item) => item.group === groupId);
          return (
            <div key={groupId} className="space-y-1">
              <p className="px-3 text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                {NAV_GROUP_LABELS[groupId]}
              </p>
              {groupItems.map((item) => {
                const Icon = ICON_MAP[item.id];
                const isActive = activeSection === item.id;
                return (
                  <button
                    key={item.id}
                    type="button"
                    onClick={() => {
                      onSelectSection(item.id);
                      onCloseMobile();
                    }}
                    className={`flex w-full items-center justify-between rounded-lg px-3 py-2 text-left text-sm transition-colors ${
                      isActive
                        ? "bg-indigo-50 text-indigo-700 font-semibold ring-1 ring-indigo-200"
                        : "text-slate-600 hover:bg-slate-100 hover:text-slate-900 font-medium"
                    }`}
                  >
                    <span className="flex items-center gap-2.5">
                      <Icon className={`h-4 w-4 shrink-0 ${isActive ? "text-indigo-600" : "text-slate-400"}`} />
                      <span>{item.label}</span>
                    </span>
                    {!item.implemented && (
                      <span className="rounded border border-slate-200 bg-slate-100 px-1.5 py-0.5 text-[10px] font-medium text-slate-500">
                        {item.phase}
                      </span>
                    )}
                  </button>
                );
              })}
            </div>
          );
        })}
      </nav>

      <div className="mt-4 rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs text-slate-600">
        <p className="font-semibold text-slate-800">Human Governance Guardrails</p>
        <p className="mt-1 leading-relaxed text-[11px] text-slate-500">
          Sandbox changes, policy revisions, PRDs, and case closures require explicit verified evidence
          and human sign-off.
        </p>
      </div>
    </div>
  );

  return (
    <>
      <aside className="hidden w-72 shrink-0 lg:block">{navContent}</aside>

      {mobileOpen && (
        <div className="fixed inset-0 z-40 flex lg:hidden">
          <div
            className="fixed inset-0 bg-slate-900/40 backdrop-blur-xs"
            onClick={onCloseMobile}
            aria-hidden="true"
          />
          <aside className="relative z-50 w-72 max-w-[85vw]">{navContent}</aside>
        </div>
      )}
    </>
  );
}

interface TopBarProps {
  activeTitle: string;
  activeDescription: string;
  onOpenMobile: () => void;
  currentUser: AuthUser;
  health: SystemHealthState;
  canSwitchDemoUser: boolean;
  onOpenSwitchUser: () => void;
  onLogout: () => void;
}

export function TopBar({
  activeTitle,
  activeDescription,
  onOpenMobile,
  currentUser,
  health,
  canSwitchDemoUser,
  onOpenSwitchUser,
  onLogout,
}: TopBarProps) {
  const apiDbReady =
    health.apiReachable &&
    health.liveness?.status === "alive" &&
    Boolean(health.readiness?.database.connected);

  return (
    <header className="flex min-h-16 flex-wrap items-center justify-between gap-3 border-b border-slate-200 bg-white px-4 py-2.5 sm:px-6">
      <div className="flex items-center gap-3 min-w-0">
        <button
          type="button"
          onClick={onOpenMobile}
          className="rounded-md p-2 text-slate-500 hover:bg-slate-100 hover:text-slate-800 lg:hidden"
          aria-label="Open navigation"
        >
          <Menu className="h-5 w-5" />
        </button>
        <div className="min-w-0">
          <h1 className="truncate text-base font-semibold text-slate-900 sm:text-lg">
            {activeTitle}
          </h1>
          <p className="truncate text-xs text-slate-500">{activeDescription}</p>
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-2.5">
        <span
          title={
            apiDbReady
              ? `API alive • SQLite connected (${health.readiness?.database.latency_ms ?? 0} ms)`
              : "Backend API/DB check unavailable"
          }
          className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[11px] font-medium ${
            apiDbReady
              ? "border-emerald-200 bg-emerald-50 text-emerald-700"
              : health.loading
                ? "border-slate-200 bg-slate-50 text-slate-600"
                : "border-rose-200 bg-rose-50 text-rose-700"
          }`}
        >
          {health.loading ? (
            <RefreshCw className="h-3 w-3 animate-spin" />
          ) : (
            <span
              className={`h-2 w-2 rounded-full ${
                apiDbReady ? "bg-emerald-500" : "bg-rose-500"
              }`}
            />
          )}
          {apiDbReady ? "API & DB Ready" : health.loading ? "Checking Health" : "API Offline"}
        </span>

        <div className="hidden text-right sm:block border-l border-slate-200 pl-3">
          <p className="text-xs font-semibold text-slate-800">{currentUser.display_name}</p>
          <p className="text-[11px] font-mono text-indigo-600">
            {currentUser.email} • {currentUser.role}
          </p>
        </div>

        {canSwitchDemoUser && (
          <button
            type="button"
            onClick={onOpenSwitchUser}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-100"
            title="Authenticate as another stakeholder account (requires real password login)"
          >
            <Users className="h-3.5 w-3.5 text-indigo-600" />
            Switch Account
          </button>
        )}

        <button
          type="button"
          onClick={onLogout}
          className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 hover:text-slate-900"
        >
          <LogOut className="h-3.5 w-3.5 text-slate-500" />
          Sign Out
        </button>
      </div>
    </header>
  );
}
