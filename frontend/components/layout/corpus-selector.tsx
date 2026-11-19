"use client";

import { Database } from "lucide-react";
import { useCorpus } from "@/contexts/corpus-context";

export function CorpusSelector() {
  const {
    corpora,
    isLoading,
    isError,
    selectedCorpusId,
    setSelectedCorpusId,
  } = useCorpus();

  return (
    <div className="flex items-center gap-2">
      <label
        htmlFor="global-corpus-selector"
        className="inline-flex items-center gap-1.5 text-xs font-medium text-slate-600"
      >
        <Database className="h-3.5 w-3.5 text-slate-500" aria-hidden="true" />
        <span>Corpus</span>
      </label>
      <select
        id="global-corpus-selector"
        aria-label="Active corpus"
        disabled={isLoading || isError || corpora.length === 0}
        value={selectedCorpusId ?? ""}
        onChange={(event) => {
          const next = event.target.value;
          setSelectedCorpusId(next || null);
        }}
        className="h-8 max-w-64 rounded-md border border-slate-300 bg-white px-2.5 text-xs font-medium text-slate-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-600 disabled:bg-slate-100 disabled:text-slate-500"
      >
        {isLoading ? (
          <option value="">Loading corpora…</option>
        ) : isError ? (
          <option value="">Unavailable</option>
        ) : corpora.length === 0 ? (
          <option value="">No corpora ingested</option>
        ) : (
          corpora.map((corpus) => (
            <option key={corpus.corpus_id} value={corpus.corpus_id}>
              {corpus.root_path} ({corpus.active_documents} docs)
            </option>
          ))
        )}
      </select>
    </div>
  );
}
