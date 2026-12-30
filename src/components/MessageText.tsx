"use client";

import React from "react";

/** Minimal, XSS-safe formatter for bold (**text**) and inline code (`code`). */
export function MessageText({ text }: { text: string }) {
  const lines = (text || "").split("\n");
  return (
    <div className="space-y-1 text-[13.5px] leading-[1.45] text-[#111b21]">
      {lines.map((line, i) => {
        const trimmed = line.trim();
        if (!trimmed) return <div key={i} className="h-1" />;
        const bulletMatch = trimmed.match(/^(\*|-|•)\s+(.+)$/);
        if (bulletMatch) {
          return (
            <div key={i} className="flex items-start gap-2 pl-1 break-words">
              <span className="mt-0.5 text-[#008069]">•</span>
              <span className="min-w-0 flex-1">{renderInline(bulletMatch[2])}</span>
            </div>
          );
        }
        return (
          <p key={i} className="break-words">
            {renderInline(line)}
          </p>
        );
      })}
    </div>
  );
}

function renderInline(line: string): React.ReactNode[] {
  const parts = line.split(/(\*\*[^*]+\*\*|`[^`]+`)/g);
  return parts.map((part, idx) => {
    if (part.startsWith("**") && part.endsWith("**")) {
      return (
        <strong key={idx} className="font-semibold text-[#111b21]">
          {part.slice(2, -2)}
        </strong>
      );
    }
    if (part.startsWith("`") && part.endsWith("`")) {
      return (
        <code
          key={idx}
          className="rounded bg-[#f0f2f5] px-1 py-0.5 font-mono text-[11.5px] text-[#008069]"
        >
          {part.slice(1, -1)}
        </code>
      );
    }
    return <React.Fragment key={idx}>{part}</React.Fragment>;
  });
}
