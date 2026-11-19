"use client";

import { Badge } from "@/components/ui/badge";
import { Card, CardContent } from "@/components/ui/card";
import type { ChunkItem } from "@/lib/api/types";

export function formatPageSpan(
  startPage: number | null | undefined,
  endPage: number | null | undefined,
): string | null {
  if (startPage == null) return null;
  if (endPage == null || endPage === startPage) {
    return `p. ${startPage}`;
  }
  return `pp. ${startPage}–${endPage}`;
}

export function ChunkList({
  chunks,
  emptyMessage = "No chunks found for this document.",
}: {
  chunks: ChunkItem[];
  emptyMessage?: string;
}) {
  if (chunks.length === 0) {
    return (
      <p className="rounded-lg border border-dashed border-slate-300 bg-slate-50 px-4 py-8 text-center text-sm text-slate-600">
        {emptyMessage}
      </p>
    );
  }

  return (
    <ol className="space-y-3" aria-label="Document chunks">
      {chunks.map((chunk) => {
        const pageSpan = formatPageSpan(chunk.start_page, chunk.end_page);
        return (
          <li key={chunk.chunk_id}>
            <Card>
              <CardContent className="space-y-2.5 p-4">
                <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 pb-2 text-xs text-slate-600">
                  <div className="flex flex-wrap items-center gap-2">
                    <Badge variant="info">Chunk #{chunk.ordinal}</Badge>
                    {pageSpan ? <Badge variant="default">{pageSpan}</Badge> : null}
                    <span className="font-mono">
                      lines {chunk.start_line}–{chunk.end_line}
                    </span>
                    <span className="font-mono text-slate-500">
                      chars {chunk.start_char}–{chunk.end_char}
                    </span>
                    {chunk.parser ? (
                      <Badge variant="default">{chunk.parser}</Badge>
                    ) : null}
                  </div>
                  <div className="flex items-center gap-2 font-mono text-[11px] text-slate-500">
                    {chunk.embedding_model ? (
                      <span>{chunk.embedding_model}</span>
                    ) : null}
                    {chunk.embedding_dim != null ? (
                      <span>({chunk.embedding_dim}d)</span>
                    ) : null}
                  </div>
                </div>

                {chunk.heading_path.length > 0 ? (
                  <p className="text-xs font-medium text-slate-700">
                    Section: {chunk.heading_path.join(" › ")}
                  </p>
                ) : null}

                <pre className="whitespace-pre-wrap break-words rounded-md bg-slate-50 p-3 font-sans text-sm leading-relaxed text-slate-900">
                  {chunk.text}
                </pre>
              </CardContent>
            </Card>
          </li>
        );
      })}
    </ol>
  );
}
