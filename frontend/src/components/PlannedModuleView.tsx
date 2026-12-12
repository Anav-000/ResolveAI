import { Clock } from "lucide-react";
import type { NavItem } from "../types/api";

interface PlannedModuleViewProps {
  item: NavItem;
}

export function PlannedModuleView({ item }: PlannedModuleViewProps) {
  return (
    <div className="rounded-xl border border-dashed border-slate-300 bg-white p-10 text-center shadow-xs">
      <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-full border border-indigo-200 bg-indigo-50 text-indigo-600">
        <Clock className="h-6 w-6" />
      </div>
      <span className="mt-4 inline-block rounded-full border border-slate-200 bg-slate-100 px-3 py-1 text-xs font-medium text-slate-600">
        Not Yet Implemented — Scheduled for {item.phase}
      </span>
      <h2 className="mt-3 text-xl font-semibold text-slate-900">{item.label}</h2>
      <p className="mx-auto mt-2 max-w-xl text-sm text-slate-600">{item.description}</p>
      <p className="mx-auto mt-4 max-w-lg text-xs text-slate-500">
        Unimplemented workflows remain explicitly gated until their automated evaluation and
        acceptance suite is verified.
      </p>
    </div>
  );
}
