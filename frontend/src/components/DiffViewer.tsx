interface DiffViewerProps {
  diff: string;
}

export function DiffViewer({ diff }: DiffViewerProps) {
  const lines = diff.split("\n");
  return (
    <div className="max-h-64 overflow-auto rounded-lg border border-slate-200 bg-white font-mono text-[11px] leading-5">
      {lines.map((line, i) => {
        const isAdd = line.startsWith("+") && !line.startsWith("+++");
        const isDel = line.startsWith("-") && !line.startsWith("---");
        const isHunk = line.startsWith("@@") || line.startsWith("---") || line.startsWith("+++");
        const rowClass = isAdd
          ? "bg-emerald-50 text-emerald-900 border-l-2 border-emerald-500"
          : isDel
            ? "bg-rose-50 text-rose-900 border-l-2 border-rose-500"
            : isHunk
              ? "bg-indigo-50 text-indigo-800 font-semibold border-l-2 border-indigo-400"
              : "text-slate-700";
        return (
          <div key={i} className={`whitespace-pre px-3 py-0.5 ${rowClass}`}>
            {line || " "}
          </div>
        );
      })}
    </div>
  );
}
