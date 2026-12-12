import { Clock } from "lucide-react";
import type { NavItem } from "../types/api";

interface PlannedModuleViewProps {
  item: NavItem;
}

export function PlannedModuleView({ item }: PlannedModuleViewProps) {
  return (
    <div className="rounded-xl border border-dashed border-slate-700 bg-slate-900/50 p-8 text-center">
      <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-full border border-slate-700 bg-slate-800 text-indigo-400">
        <Clock className="h-6 w-6" />
      </div>
      <span className="mt-4 inline-block rounded-full border border-slate-700 bg-slate-800 px-3 py-1 text-xs font-medium text-slate-300">
        Not Yet Implemented — Scheduled for {item.phase}
      </span>
      <h2 className="mt-3 text-xl font-semibold text-slate-100">{item.label}</h2>
      <p className="mx-auto mt-2 max-w-xl text-sm text-slate-400">{item.description}</p>
      <p className="mx-auto mt-4 max-w-lg text-xs text-slate-500">
        Phase 0 strictly establishes the verified backend, database, migration, and frontend
        foundation without stubbing fake AI or workflow results.
      </p>
    </div>
  );
}
