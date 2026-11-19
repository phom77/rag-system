"use client";

import { Badge } from "@/components/ui/badge";
import type { IngestResponse } from "@/lib/api/types";

export function IngestOutcomeSummary({ result }: { result: IngestResponse }) {
  return (
    <div
      role="status"
      aria-live="polite"
      className="space-y-3 rounded-lg border border-emerald-200 bg-emerald-50/70 p-3 text-sm"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="font-medium text-emerald-950">
          Run #{result.run_id} completed ({result.total_passages} passages)
        </span>
        <div className="flex flex-wrap gap-1.5">
          {Object.entries(result.counts).map(([outcome, count]) => (
            <Badge
              key={outcome}
              variant={outcome === "failed" && count > 0 ? "destructive" : "default"}
            >
              {outcome}: {count}
            </Badge>
          ))}
        </div>
      </div>

      {result.files.length > 0 ? (
        <ul className="space-y-1 text-xs text-slate-800">
          {result.files.map((file, idx) => (
            <li
              key={`${file.source_path}-${idx}`}
              className="flex flex-wrap items-center justify-between gap-2 rounded bg-white/80 px-2.5 py-1.5"
            >
              <span className="font-mono">{file.source_path}</span>
              <span className="text-slate-600">
                {file.outcome} ({file.passages} chunks)
                {file.reason ? ` — ${file.reason}` : ""}
              </span>
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}
