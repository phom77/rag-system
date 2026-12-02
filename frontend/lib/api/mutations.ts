"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef } from "react";
import {
  askQuestion,
  deleteDocument,
  disconnectGDrive,
  ingestDirectory,
  ingestGDriveFolder,
  runEvaluation,
  searchChunks,
  startGDriveAuth,
  uploadFiles,
} from "./client";
import { queryKeys } from "./queries";
import type {
  AskRequest,
  EvalRequest,
  IngestDirectoryRequest,
  IngestGoogleDriveRequest,
  SearchRequest,
  UploadFilesParams,
} from "./types";

/**
 * Maintain a single active AbortController per mutation caller so resubmitting
 * or switching corpus cancels any prior in-flight request deterministically.
 */
export function useAbortableRunner<TArgs, TResult>(
  fn: (args: TArgs, signal: AbortSignal) => Promise<TResult>,
) {
  const controllerRef = useRef<AbortController | null>(null);

  const abort = () => {
    controllerRef.current?.abort();
    controllerRef.current = null;
  };

  useEffect(() => abort, []);

  const run = async (args: TArgs): Promise<TResult> => {
    controllerRef.current?.abort();
    const controller = new AbortController();
    controllerRef.current = controller;
    try {
      return await fn(args, controller.signal);
    } finally {
      if (controllerRef.current === controller) {
        controllerRef.current = null;
      }
    }
  };

  return { run, abort };
}

export function useUploadFilesMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (params: UploadFilesParams) => uploadFiles(params),
    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: queryKeys.corpora }),
        queryClient.invalidateQueries({ queryKey: ["documents"] }),
        queryClient.invalidateQueries({ queryKey: ["documentChunks"] }),
      ]);
    },
  });
}

export function useIngestDirectoryMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (body: IngestDirectoryRequest) => ingestDirectory(body),
    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: queryKeys.corpora }),
        queryClient.invalidateQueries({ queryKey: ["documents"] }),
        queryClient.invalidateQueries({ queryKey: ["documentChunks"] }),
      ]);
    },
  });
}

export function useDeleteDocumentMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (docId: string) => deleteDocument(docId),
    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: queryKeys.corpora }),
        queryClient.invalidateQueries({ queryKey: ["documents"] }),
        queryClient.invalidateQueries({ queryKey: ["documentChunks"] }),
      ]);
    },
  });
}

export function useSearchMutation() {
  return useMutation({
    mutationFn: ({ body, signal }: { body: SearchRequest; signal?: AbortSignal }) =>
      searchChunks(body, signal),
  });
}

export function useAskMutation() {
  return useMutation({
    mutationFn: ({ body, signal }: { body: AskRequest; signal?: AbortSignal }) =>
      askQuestion(body, signal),
  });
}

export function useEvalMutation() {
  return useMutation({
    mutationFn: ({ body, signal }: { body: EvalRequest; signal?: AbortSignal }) =>
      runEvaluation(body, signal),
  });
}

export function useStartGDriveAuthMutation() {
  return useMutation({
    mutationFn: () => startGDriveAuth(),
  });
}

export function useDisconnectGDriveMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => disconnectGDrive(),
    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: queryKeys.gdriveAuthStatus }),
        queryClient.invalidateQueries({ queryKey: ["gdriveFolders"] }),
      ]);
    },
  });
}

export function useIngestGDriveMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (body: IngestGoogleDriveRequest) => ingestGDriveFolder(body),
    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: queryKeys.corpora }),
        queryClient.invalidateQueries({ queryKey: ["documents"] }),
        queryClient.invalidateQueries({ queryKey: ["documentChunks"] }),
      ]);
    },
  });
}
