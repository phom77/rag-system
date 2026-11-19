"use client";

import { ExternalLink, Eye, FileText, Trash2 } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";
import { toast } from "sonner";
import { ChunkList } from "@/components/chunks/chunk-list";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Dialog, DialogContent } from "@/components/ui/dialog";
import { useCorpus } from "@/contexts/corpus-context";
import { useDeleteDocumentMutation } from "@/lib/api/mutations";
import { useDocumentChunksQuery, useDocumentsQuery } from "@/lib/api/queries";
import type { DocumentItem } from "@/lib/api/types";

const PAGE_LIMIT = 20;

export function DocumentInventory({ limit = PAGE_LIMIT }: { limit?: number }) {
  const { selectedCorpusId, selectedCorpus } = useCorpus();
  const [offset, setOffset] = useState(0);
  const [inspectDoc, setInspectDoc] = useState<DocumentItem | null>(null);
  const [confirmDeleteDoc, setConfirmDeleteDoc] = useState<DocumentItem | null>(
    null,
  );

  useEffect(() => {
    setOffset(0);
    setInspectDoc(null);
    setConfirmDeleteDoc(null);
  }, [selectedCorpusId]);

  const docsQuery = useDocumentsQuery(
    { corpus_id: selectedCorpusId, limit, offset },
    { enabled: Boolean(selectedCorpusId) },
  );

  const chunksQuery = useDocumentChunksQuery(inspectDoc?.doc_id ?? null);
  const deleteMutation = useDeleteDocumentMutation();

  const handleConfirmDelete = async () => {
    if (!confirmDeleteDoc) return;
    try {
      const removed = await deleteMutation.mutateAsync(confirmDeleteDoc.doc_id);
      toast.success(`Removed ${removed.source_path}`);
      setConfirmDeleteDoc(null);
    } catch {
      // Error surfaced inline inside dialog.
    }
  };

  const total = docsQuery.data?.total ?? 0;
  const items = docsQuery.data?.items ?? [];
  const startItem = total === 0 ? 0 : offset + 1;
  const endItem = Math.min(offset + items.length, total);

  return (
    <Card>
      <CardHeader className="flex flex-wrap items-center justify-between gap-2">
        <CardTitle className="flex items-center gap-2">
          <FileText className="h-4 w-4 text-blue-700" aria-hidden="true" />
          <span>Document Inventory</span>
          {selectedCorpus ? (
            <Badge variant="default" className="font-mono font-normal">
              {selectedCorpus.root_path}
            </Badge>
          ) : null}
        </CardTitle>
        <span className="text-xs text-slate-600">
          {total > 0 ? `Showing ${startItem}–${endItem} of ${total}` : "0 documents"}
        </span>
      </CardHeader>

      <CardContent className="space-y-4">
        {!selectedCorpusId ? (
          <p className="text-sm text-slate-600">
            Ingest documents above to populate a corpus.
          </p>
        ) : docsQuery.isLoading ? (
          <p role="status" className="text-sm text-slate-600">
            Loading documents…
          </p>
        ) : docsQuery.isError ? (
          <Alert variant="destructive" role="alert">
            Failed to load documents:{" "}
            {docsQuery.error instanceof Error
              ? docsQuery.error.message
              : "Unknown error"}
          </Alert>
        ) : items.length === 0 ? (
          <p className="text-sm text-slate-600">
            No documents found in this corpus.
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full border-collapse text-left text-sm">
              <thead>
                <tr className="border-b border-slate-200 text-xs font-semibold uppercase tracking-wide text-slate-500">
                  <th className="py-2 pr-4">Document</th>
                  <th className="py-2 pr-4">Parser</th>
                  <th className="py-2 pr-4">Embedding</th>
                  <th className="py-2 pr-4">Status</th>
                  <th className="py-2 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {items.map((doc) => (
                  <tr key={doc.doc_id} className="hover:bg-slate-50/70">
                    <td className="py-2.5 pr-4 font-mono text-xs text-slate-900">
                      {doc.source_path}
                    </td>
                    <td className="py-2.5 pr-4 text-xs text-slate-600">
                      {doc.parser ?? "—"}
                    </td>
                    <td className="py-2.5 pr-4 font-mono text-xs text-slate-600">
                      {doc.current_embedding_model ?? "none"}
                    </td>
                    <td className="py-2.5 pr-4">
                      <Badge
                        variant={doc.status === "active" ? "success" : "default"}
                      >
                        {doc.status}
                      </Badge>
                    </td>
                    <td className="py-2.5 text-right">
                      <div className="inline-flex flex-wrap justify-end gap-2">
                        <Button
                          variant="outline"
                          size="sm"
                          onClick={() => setInspectDoc(doc)}
                        >
                          <Eye className="h-3.5 w-3.5" aria-hidden="true" />
                          <span>Inspect Chunks</span>
                        </Button>
                        <Link
                          href={`/chunks?doc_id=${encodeURIComponent(doc.doc_id)}`}
                          className="inline-flex h-8 items-center gap-1 rounded-md border border-slate-300 bg-white px-2.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
                        >
                          <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
                          <span>Chunks Page</span>
                        </Link>
                        <Button
                          variant="destructive"
                          size="sm"
                          onClick={() => setConfirmDeleteDoc(doc)}
                        >
                          <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                          <span>Delete</span>
                        </Button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {total > limit ? (
          <div className="flex items-center justify-between border-t border-slate-100 pt-3">
            <Button
              variant="outline"
              size="sm"
              disabled={offset === 0}
              onClick={() => setOffset(Math.max(0, offset - limit))}
            >
              Previous
            </Button>
            <Button
              variant="outline"
              size="sm"
              disabled={offset + limit >= total}
              onClick={() => setOffset(offset + limit)}
            >
              Next
            </Button>
          </div>
        ) : null}
      </CardContent>

      <Dialog
        open={Boolean(inspectDoc)}
        onOpenChange={(open) => {
          if (!open) setInspectDoc(null);
        }}
      >
        <DialogContent
          title={
            inspectDoc
              ? `Chunks — ${inspectDoc.source_path}`
              : "Document Chunks"
          }
          description={
            inspectDoc
              ? `Document ID: ${inspectDoc.doc_id} · Parser: ${inspectDoc.parser ?? "unknown"}`
              : undefined
          }
        >
          {chunksQuery.isLoading ? (
            <p role="status" className="text-sm text-slate-600">
              Loading chunks…
            </p>
          ) : chunksQuery.isError ? (
            <Alert variant="destructive" role="alert">
              {chunksQuery.error instanceof Error
                ? chunksQuery.error.message
                : "Failed to load chunks"}
            </Alert>
          ) : (
            <ChunkList chunks={chunksQuery.data?.chunks ?? []} />
          )}
        </DialogContent>
      </Dialog>

      <Dialog
        open={Boolean(confirmDeleteDoc)}
        onOpenChange={(open) => {
          if (!open) setConfirmDeleteDoc(null);
        }}
      >
        <DialogContent
          title="Confirm Document Deletion"
          description="This marks the document removed in SQLite and deletes its indexed chunks from OpenSearch."
          className="max-w-md"
        >
          <div className="space-y-4">
            <p className="text-sm text-slate-700">
              Are you sure you want to remove{" "}
              <span className="font-mono font-semibold text-slate-900">
                {confirmDeleteDoc?.source_path}
              </span>
              ?
            </p>
            {deleteMutation.isError ? (
              <Alert variant="destructive" role="alert">
                {deleteMutation.error instanceof Error
                  ? deleteMutation.error.message
                  : "Delete failed"}
              </Alert>
            ) : null}
            <div className="flex justify-end gap-2">
              <Button
                variant="outline"
                onClick={() => setConfirmDeleteDoc(null)}
                disabled={deleteMutation.isPending}
              >
                Cancel
              </Button>
              <Button
                variant="destructive"
                onClick={handleConfirmDelete}
                disabled={deleteMutation.isPending}
                aria-busy={deleteMutation.isPending}
              >
                {deleteMutation.isPending ? "Removing…" : "Confirm Delete"}
              </Button>
            </div>
          </div>
        </DialogContent>
      </Dialog>
    </Card>
  );
}
