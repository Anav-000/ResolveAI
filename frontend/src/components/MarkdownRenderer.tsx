import { Fragment } from "react";

interface MarkdownRendererProps {
  content: string;
}

function renderInline(text: string) {
  // Split inline code spans and bold markers safely without raw HTML injection
  const parts = text.split(/(`[^`]+`|\*\*[^*]+\*\*)/g);
  return parts.map((part, idx) => {
    if (part.startsWith("`") && part.endsWith("`") && part.length >= 2) {
      return (
        <code
          key={idx}
          className="rounded bg-slate-100 px-1 py-0.5 font-mono text-[0.9em] text-indigo-700 border border-slate-200"
        >
          {part.slice(1, -1)}
        </code>
      );
    }
    if (part.startsWith("**") && part.endsWith("**") && part.length >= 4) {
      return (
        <strong key={idx} className="font-semibold text-slate-900">
          {part.slice(2, -2)}
        </strong>
      );
    }
    return <Fragment key={idx}>{part}</Fragment>;
  });
}

export function MarkdownRenderer({ content }: MarkdownRendererProps) {
  const blocks = content.split(/```([\s\S]*?)```/g);

  return (
    <div className="space-y-2 text-sm leading-relaxed text-slate-800">
      {blocks.map((block, blockIdx) => {
        if (blockIdx % 2 === 1) {
          const lines = block.replace(/^\w+\n/, "").trimEnd();
          return (
            <pre
              key={blockIdx}
              className="overflow-x-auto rounded-lg border border-slate-200 bg-slate-900 p-3 font-mono text-xs text-slate-100"
            >
              <code>{lines}</code>
            </pre>
          );
        }

        const lines = block.split("\n");
        const elements: JSX.Element[] = [];
        let listItems: { ordered: boolean; text: string }[] = [];
        let tableLines: string[] = [];

        const flushList = (keyPrefix: string) => {
          if (listItems.length === 0) return;
          const ordered = listItems[0].ordered;
          const Tag = ordered ? "ol" : "ul";
          elements.push(
            <Tag
              key={`${keyPrefix}-list`}
              className={`${ordered ? "list-decimal" : "list-disc"} space-y-1 pl-5 text-slate-700`}
            >
              {listItems.map((item, idx) => (
                <li key={idx}>{renderInline(item.text)}</li>
              ))}
            </Tag>
          );
          listItems = [];
        };

        const flushTable = (keyPrefix: string) => {
          if (tableLines.length === 0) return;
          const rows = tableLines
            .filter((line) => !/^\s*\|?[\s:-]+\|[\s|:-]*$/.test(line))
            .map((line) =>
              line
                .trim()
                .replace(/^\||\|$/g, "")
                .split("|")
                .map((cell) => cell.trim())
            );
          if (rows.length > 0) {
            const [header, ...body] = rows;
            elements.push(
              <div key={`${keyPrefix}-tbl`} className="overflow-x-auto rounded-lg border border-slate-200">
                <table className="w-full border-collapse text-left text-xs">
                  <thead className="bg-slate-100 text-slate-700">
                    <tr>
                      {header.map((cell, ci) => (
                        <th key={ci} className="border-b border-slate-200 px-2.5 py-1.5 font-semibold">
                          {renderInline(cell)}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-200 bg-white">
                    {body.map((row, ri) => (
                      <tr key={ri}>
                        {row.map((cell, ci) => (
                          <td key={ci} className="px-2.5 py-1.5 text-slate-700">
                            {renderInline(cell)}
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            );
          }
          tableLines = [];
        };

        lines.forEach((rawLine, lineIdx) => {
          const line = rawLine.trimEnd();
          const trimmed = line.trim();
          const key = `${blockIdx}-${lineIdx}`;

          if (trimmed.startsWith("|") && trimmed.includes("|", 1)) {
            flushList(key);
            tableLines.push(trimmed);
            return;
          }
          flushTable(key);

          const ulMatch = trimmed.match(/^[-*]\s+(.+)$/);
          const olMatch = trimmed.match(/^\d+\.\s+(.+)$/);
          if (ulMatch || olMatch) {
            listItems.push({
              ordered: Boolean(olMatch),
              text: (ulMatch?.[1] ?? olMatch?.[1] ?? "").trim(),
            });
            return;
          }
          flushList(key);

          if (!trimmed) return;

          const hMatch = trimmed.match(/^(#{1,3})\s+(.+)$/);
          if (hMatch) {
            const level = hMatch[1].length;
            elements.push(
              <p
                key={key}
                className={`font-semibold text-slate-900 ${
                  level === 1 ? "text-base" : level === 2 ? "text-sm" : "text-xs uppercase tracking-wide text-slate-600"
                }`}
              >
                {renderInline(hMatch[2])}
              </p>
            );
            return;
          }

          elements.push(
            <p key={key} className="text-slate-800">
              {renderInline(trimmed)}
            </p>
          );
        });

        flushList(`${blockIdx}-end`);
        flushTable(`${blockIdx}-end`);
        return <Fragment key={blockIdx}>{elements}</Fragment>;
      })}
    </div>
  );
}
