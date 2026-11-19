"use client";

import { useQuery } from "@tanstack/react-query";
import {
  fetchCorpora,
  fetchDocumentChunks,
  fetchDocuments,
  fetchHealth,
  type ListDocumentsParams,
} from "./client";

export const queryKeys = {
  health: ["health"] as const,
  corpora: ["corpora"] as const,
  documents: (params: ListDocumentsParams) =>
    ["documents", params.corpus_id ?? null, params.limit ?? 50, params.offset ?? 0] as const,
  documentChunks: (docId: string | null) => ["documentChunks", docId] as const,
};

export function useHealthQuery() {
  return useQuery({
    queryKey: queryKeys.health,
    queryFn: ({ signal }) => fetchHealth(signal),
    refetchInterval: 30_000,
    staleTime: 10_000,
  });
}

export function useCorporaQuery() {
  return useQuery({
    queryKey: queryKeys.corpora,
    queryFn: ({ signal }) => fetchCorpora(signal),
    staleTime: 15_000,
  });
}

export function useDocumentsQuery(
  params: ListDocumentsParams,
  options: { enabled?: boolean } = {},
) {
  return useQuery({
    queryKey: queryKeys.documents(params),
    queryFn: ({ signal }) => fetchDocuments(params, signal),
    enabled: options.enabled ?? true,
  });
}

export function useDocumentChunksQuery(docId: string | null) {
  return useQuery({
    queryKey: queryKeys.documentChunks(docId),
    queryFn: ({ signal }) => {
      if (!docId) {
        throw new Error("docId is required");
      }
      return fetchDocumentChunks(docId, signal);
    },
    enabled: Boolean(docId),
  });
}
