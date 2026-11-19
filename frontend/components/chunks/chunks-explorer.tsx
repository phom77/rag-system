"use client";

import { FileText, Layers, Search } from "lucide-react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useEffect, useMemo, useState } from "react";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { useCorpus } from "@/contexts/corpus-context";
import { useDocumentChunksQuery, useDocumentsQuery } from "@/lib/api/queries";
import { ChunkList } from "./chunk-list";

export function ChunksExplorer() {
  const searchParams = useSearchParams();
  const docIdParam = searchParams.get("doc_id");
  const { selectedCorpusId, selectedCorpus } = useCorpus();

  const docsQuery = useDocumentsQuery(
    { corpus_id: selectedCorpusId, limit: 100, offset: 0 },
    { enabled: Boolean(selectedCorpusId) || Boolean(docIdParam) },
  );
  const documents = docsQuery.data?.items ?? [];

  const [manualDocId, setManualDocId] = useState<string | null>(docIdParam);
  const [filterText, setFilterText] = useState("");

  useEffect(() => {
    setManualDocId(docIdParam);
    setFilterText("");
  }, [docIdParam]);

  useEffect(() => {
    setFilterText("");
    if (!docIdParam) {
      setManualDocId(null);
    }
  }, [selectedCorpusId, docIdParam]);

  const activeDocId = useMemo(() => {
    if (manualDocId) {
      if (
        documents.length === 0 ||
        documents.some((doc) => doc.doc_id === manualDocId) ||
        manualDocId === docIdParam
      ) {
        return manualDocId;
      }
    }
    return documents[0]?.doc_id ?? null;
  }, [manualDocId, documents, docIdParam]);

  const chunksQuery = useDocumentChunksQuery(activeDocId);
  const allChunks = chunksQuery.data?.chunks ?? [];

  const filteredChunks = useMemo(() => {
    const q = filterText.trim().toLowerCase();
    if (!q) return allChunks;
    return allChunks.filter((chunk) => {
      if (chunk.text.toLowerCase().includes(q)) return true;
      if (chunk.heading_path.some((h) => h.toLowerCase().includes(q))) {
        return true;
      }
      if (chunk.start_page !== null && String(chunk.start_page) === q) {
        return true;
      }
      return false;
    });
  }, [allChunks, filterText]);

  const activeDocument = chunksQuery.data?.document;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="flex items-center gap-2 text-2xl font-bold tracking-tight text-slate-900">
            <Layers className="h-6 w-6 text-blue-700" aria-hidden="true" />
            <span>Chunks Explorer</span>
          </h1>
          <p className="mt-1 text-sm text-slate-600">
            Inspect stored passages, character/line/page spans, headings, and
            embedding metadata for each ingested document.
          </p>
        </div>
        <Link
          href="/knowledge"
          className="inline-flex h-9 items-center rounded-md border border-slate-300 bg-white px-3 text-sm font-medium text-slate-800 hover:bg-slate-50"
        >
          Manage Documents
        </Link>
      </div>

      <Card>
        <CardContent className="grid gap-4 sm:grid-cols-2">
          <div>
            <label
              htmlFor="chunk-document-select"
              className="mb-1.5 block text-xs font-semibold uppercase tracking-wide text-slate-600"
            >
              Document ({selectedCorpus?.root_path ?? "Active corpus"})
            </label>
            <select
              id="chunk-document-select"
              aria-label="Select document to inspect chunks"
              disabled={docsQuery.isLoading || documents.length === 0}
              value={activeDocId ?? ""}
              onChange={(event) =>
                setManualDocId(event.target.value ? event.target.value : null)
              }
              className="h-9 w-full rounded-md border border-slate-300 bg-white px-3 text-sm text-slate-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-600 disabled:bg-slate-100 disabled:text-slate-500"
            >
              {docsQuery.isLoading ? (
                <option value="">Loading documents…</option>
              ) : documents.length === 0 ? (
                <option value="">No documents in active corpus</option>
              ) : (
                documents.map((doc) => (
                  <option key={doc.doc_id} value={doc.doc_id}>
                    {doc.source_path} ({doc.parser ?? "unknown"})
                  </option>
                ))
              )}
            </select>
          </div>

          <div>
            <label
              htmlFor="chunk-filter-input"
              className="mb-1.5 block text-xs font-semibold uppercase tracking-wide text-slate-600"
            >
              Filter Chunks
            </label>
            <div className="relative">
              <Search
                className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400"
                aria-hidden="true"
              />
              <Input
                id="chunk-filter-input"
                type="search"
                placeholder="Filter by text, section heading, or page number…"
                value={filterText}
                onChange={(event) => setFilterText(event.target.value)}
                disabled={!activeDocId || allChunks.length === 0}
                className="pl-9"
              />
            </div>
          </div>
        </CardContent>
      </Card>

      {docsQuery.isError ? (
        <Alert variant="destructive" role="alert">
          Failed to load documents:{" "}
          {docsQuery.error instanceof Error
            ? docsQuery.error.message
            : "Unknown error"}
        </Alert>
      ) : null}

      {!activeDocId && !docsQuery.isLoading ? (
        <Alert variant="info">
          Select or ingest a document in{" "}
          <Link href="/knowledge" className="font-semibold underline">
            Knowledge
          </Link>{" "}
          to inspect its chunks.
        </Alert>
      ) : null}

      {chunksQuery.isLoading && activeDocId ? (
        <div
          role="status"
          aria-live="polite"
          className="rounded-lg border border-slate-200 bg-white p-8 text-center text-sm text-slate-600"
        >
          Loading chunks…
        </div>
      ) : null}

      {chunksQuery.isError ? (
        <Alert variant="destructive" role="alert">
          Failed to load chunks:{" "}
          {chunksQuery.error instanceof Error
            ? chunksQuery.error.message
            : "Unknown error"}
        </Alert>
      ) : null}

      {activeDocument ? (
        <Card>
          <CardHeader className="flex flex-wrap items-center justify-between gap-2">
            <CardTitle className="flex items-center gap-2 text-base">
              <FileText className="h-4 w-4 text-slate-500" aria-hidden="true" />
              <span className="font-mono">{activeDocument.source_path}</span>
            </CardTitle>
            <div className="flex flex-wrap items-center gap-2 text-xs">
              <Badge variant="info">
                Showing {filteredChunks.length} of {allChunks.length} chunks
              </Badge>
              {activeDocument.parser ? (
                <Badge variant="default">Parser: {activeDocument.parser}</Badge>
              ) : null}
              {activeDocument.current_embedding_model ? (
                <Badge variant="default">
                  Model: {activeDocument.current_embedding_model}
                </Badge>
              ) : null}
            </div>
          </CardHeader>
          <CardContent>
            <ChunkList
              chunks={filteredChunks}
              emptyMessage={
                filterText.trim()
                  ? `No chunks match "${filterText.trim()}".`
                  : "No chunks found for this document."
              }
            />
          </CardContent>
        </Card>
      ) : null}
    </div>
  );
}
