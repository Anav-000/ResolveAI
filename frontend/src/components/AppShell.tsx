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
  ShieldAlert,
  ShieldCheck,
  Ticket,
  X,
} from "lucide-react";
import type { AuthUser, NavSectionId } from "../types/api";
import { NAV_ITEMS } from "./navItems";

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
    <div className="flex h-full flex-col border-r border-slate-800 bg-slate-900/95 px-3 py-5">
      <div className="mb-6 flex items-center justify-between px-2">
        <div className="flex items-center gap-2.5">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-indigo-600 text-white shadow-sm">
            <ShieldCheck className="h-5 w-5" />
          </div>
          <div>
            <p className="text-sm font-semibold tracking-tight text-slate-100">ResolveAI</p>
            <p className="text-[11px] text-slate-400">Phase 4 — Governance &amp; Learning</p>
          </div>
        </div>
        <button
          type="button"
          onClick={onCloseMobile}
          className="rounded-md p-1 text-slate-400 hover:bg-slate-800 hover:text-slate-100 lg:hidden"
          aria-label="Close navigation"
        >
          <X className="h-5 w-5" />
        </button>
      </div>

      <nav aria-label="Primary Navigation" className="flex-1 space-y-1">
        {NAV_ITEMS.map((item) => {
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
              className={`flex w-full items-center justify-between rounded-lg px-3 py-2.5 text-left text-sm transition-colors ${
                isActive
                  ? "bg-indigo-600/20 text-indigo-300 ring-1 ring-indigo-500/40"
                  : "text-slate-300 hover:bg-slate-800/70 hover:text-slate-100"
              }`}
            >
              <span className="flex items-center gap-2.5">
                <Icon className="h-4 w-4 shrink-0" />
                <span className="font-medium">{item.label}</span>
              </span>
              <span
                className={`rounded px-1.5 py-0.5 text-[10px] font-medium ${
                  item.implemented
                    ? "bg-emerald-500/15 text-emerald-300 border border-emerald-500/30"
                    : "bg-slate-800 text-slate-400 border border-slate-700"
                }`}
              >
                {item.implemented ? "Live" : item.phase}
              </span>
            </button>
          );
        })}
      </nav>

      <div className="mt-4 rounded-lg border border-slate-800 bg-slate-950/70 p-3 text-xs text-slate-400">
        <p className="font-medium text-slate-300">Safety Boundary Active</p>
        <p className="mt-1 leading-relaxed">
          Unimplemented workflow modules are explicitly disabled until their respective phases are
          verified.
        </p>
      </div>
    </div>
  );

  return (
    <>
      {/* Desktop sidebar */}
      <aside className="hidden w-72 shrink-0 lg:block">{navContent}</aside>

      {/* Mobile drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-40 flex lg:hidden">
          <div
            className="fixed inset-0 bg-slate-950/70 backdrop-blur-sm"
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
  onOpenMobile: () => void;
  currentUser: AuthUser;
  onLogout: () => void;
}

export function TopBar({ activeTitle, onOpenMobile, currentUser, onLogout }: TopBarProps) {
  return (
    <header className="flex h-16 items-center justify-between border-b border-slate-800 bg-slate-900/60 px-4 sm:px-6">
      <div className="flex items-center gap-3">
        <button
          type="button"
          onClick={onOpenMobile}
          className="rounded-md p-2 text-slate-400 hover:bg-slate-800 hover:text-slate-100 lg:hidden"
          aria-label="Open navigation"
        >
          <Menu className="h-5 w-5" />
        </button>
        <div>
          <h1 className="text-base font-semibold text-slate-100 sm:text-lg">{activeTitle}</h1>
          <p className="text-xs text-slate-400">
            Autonomous Product &amp; Engineering Agent Platform
          </p>
        </div>
      </div>

      <div className="flex items-center gap-2.5">
        <div className="hidden text-right sm:block">
          <p className="text-xs font-medium text-slate-200">{currentUser.display_name}</p>
          <p className="text-[10px] font-mono text-indigo-300">
            {currentUser.email} • {currentUser.role}
          </p>
        </div>
        <button
          type="button"
          onClick={onLogout}
          className="inline-flex items-center gap-1 rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-slate-300 hover:bg-slate-800 hover:text-white"
        >
          <LogOut className="h-3.5 w-3.5" />
          Sign Out
        </button>
      </div>
    </header>
  );
}
