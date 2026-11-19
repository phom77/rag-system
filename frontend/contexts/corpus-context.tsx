"use client";

import {
  createContext,
  type ReactNode,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
} from "react";
import { useCorporaQuery } from "@/lib/api/queries";
import type { CorpusItem } from "@/lib/api/types";

export interface CorpusContextValue {
  corpora: CorpusItem[];
  isLoading: boolean;
  isError: boolean;
  error: Error | null;
  selectedCorpusId: string | null;
  selectedCorpus: CorpusItem | null;
  corpusSwitchEpoch: number;
  setSelectedCorpusId: (corpusId: string | null) => void;
}

const CorpusContext = createContext<CorpusContextValue | null>(null);

export function CorpusProvider({ children }: { children: ReactNode }) {
  const { data: corpora = [], isLoading, isError, error } = useCorporaQuery();
  const [explicitCorpusId, setExplicitCorpusId] = useState<string | null>(null);
  const [corpusSwitchEpoch, setCorpusSwitchEpoch] = useState(0);

  const selectedCorpusId = useMemo(() => {
    if (corpora.length === 0) {
      return null;
    }
    if (
      explicitCorpusId &&
      corpora.some((c) => c.corpus_id === explicitCorpusId)
    ) {
      return explicitCorpusId;
    }
    return corpora[0].corpus_id;
  }, [corpora, explicitCorpusId]);

  useEffect(() => {
    if (
      explicitCorpusId &&
      corpora.length > 0 &&
      !corpora.some((c) => c.corpus_id === explicitCorpusId)
    ) {
      setExplicitCorpusId(corpora[0].corpus_id);
      setCorpusSwitchEpoch((epoch) => epoch + 1);
    }
  }, [corpora, explicitCorpusId]);

  const setSelectedCorpusId = useCallback(
    (nextId: string | null) => {
      if (nextId === selectedCorpusId) return;
      setExplicitCorpusId(nextId);
      setCorpusSwitchEpoch((epoch) => epoch + 1);
    },
    [selectedCorpusId],
  );

  const selectedCorpus = useMemo(
    () => corpora.find((c) => c.corpus_id === selectedCorpusId) ?? null,
    [corpora, selectedCorpusId],
  );

  const value = useMemo<CorpusContextValue>(
    () => ({
      corpora,
      isLoading,
      isError,
      error: error instanceof Error ? error : null,
      selectedCorpusId,
      selectedCorpus,
      corpusSwitchEpoch,
      setSelectedCorpusId,
    }),
    [
      corpora,
      isLoading,
      isError,
      error,
      selectedCorpusId,
      selectedCorpus,
      corpusSwitchEpoch,
      setSelectedCorpusId,
    ],
  );

  return (
    <CorpusContext.Provider value={value}>{children}</CorpusContext.Provider>
  );
}

export function useCorpus(): CorpusContextValue {
  const ctx = useContext(CorpusContext);
  if (!ctx) {
    throw new Error("useCorpus must be used within a CorpusProvider");
  }
  return ctx;
}
