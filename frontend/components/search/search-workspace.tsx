"use client";

import { AlertCircle, Search } from "lucide-react";
import Link from "next/link";
import { type FormEvent, useEffect, useState } from "react";
import { formatPageSpan } from "@/components/chunks/chunk-list";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { useCorpus } from "@/contexts/corpus-context";
import { searchChunks } from "@/lib/api/client";
import { useAbortableRunner } from "@/lib/api/mutations";
import type { SearchResponse } from "@/lib/api/types";

export function SearchWorkspace() {
  const { selectedCorpusId, selectedCorpus, corpusSwitchEpoch } = useCorpus();
  const [query, setQuery] = useState("");
  const [k, setK] = useState("5");
  const [minScore, setMinScore] = useState("");
  const [isPending, setIsPending] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [result, setResult] = useState<SearchResponse | null>(null);

  const { run, abort } = useAbortableRunner(searchChunks);

  useEffect(() => {
    abort();
    setResult(null);
    setErrorMessage(null);
    setIsPending(false);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedCorpusId, corpusSwitchEpoch]);

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    setErrorMessage(null);

    const trimmed = query.trim();
    if (!trimmed) {
      setErrorMessage("Enter a search query.");
      return;
    }

    const parsedK = Number.parseInt(k, 10);
    if (!Number.isFinite(parsedK) || parsedK < 1 || parsedK > 50) {
      setErrorMessage("Top-k must be an integer between 1 and 50.");
      return;
    }

    let parsedMinScore: number | null = null;
    if (minScore.trim().length > 0) {
      const val = Number(minScore);
      if (!Number.isFinite(val) || val < 0) {
        setErrorMessage("Min score must be a non-negative number.");
        return;
      }
      parsedMinScore = val;
    }

    setIsPending(true);
    setResult(null);
    try {
      const data = await run({
        query: trimmed,
        corpus_id: selectedCorpusId,
        k: parsedK,
        min_score: parsedMinScore,
      });
      setResult(data);
    } catch (error) {
      if (error instanceof DOMException && error.name === "AbortError") {
        return;
      }
      setErrorMessage(
        error instanceof Error ? error.message : "Semantic search failed",
      );
    } finally {
      setIsPending(false);
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="flex items-center gap-2 text-2xl font-bold tracking-tight text-slate-900">
          <Search className="h-6 w-6 text-blue-700" aria-hidden="true" />
          <span>Semantic Search</span>
        </h1>
        <p className="mt-1 text-sm text-slate-600">
          Inspect ranked passage retrieval in{" "}
          <span className="font-mono font-medium text-slate-800">
            {selectedCorpus?.root_path ?? "active corpus"}
          </span>{" "}
          directly without LLM generation.
        </p>
      </div>

      <Card>
        <CardContent>
          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label
                htmlFor="search-query-input"
                className="mb-1.5 block text-xs font-semibold uppercase tracking-wide text-slate-600"
              >
                Query
              </label>
              <Input
                id="search-query-input"
                placeholder="Search passages across documents…"
                value={query}
                onChange={(event) => setQuery(event.target.value)}
              />
            </div>

            <div className="flex flex-wrap items-end gap-4">
              <div className="w-28">
                <label
                  htmlFor="search-k-input"
                  className="mb-1 block text-xs font-medium text-slate-700"
                >
                  Top-k (1–50)
                </label>
                <Input
                  id="search-k-input"
                  type="number"
                  min={1}
                  max={50}
                  value={k}
                  onChange={(event) => setK(event.target.value)}
                />
              </div>

              <div className="w-36">
                <label
                  htmlFor="search-min-score-input"
                  className="mb-1 block text-xs font-medium text-slate-700"
                >
                  Min Score (optional)
                </label>
                <Input
                  id="search-min-score-input"
                  type="number"
                  step="0.01"
                  min={0}
                  placeholder="e.g. 0.45"
                  value={minScore}
                  onChange={(event) => setMinScore(event.target.value)}
                />
              </div>

              <Button type="submit" disabled={isPending} aria-busy={isPending}>
                <Search className="h-4 w-4" aria-hidden="true" />
                <span>{isPending ? "Searching…" : "Search"}</span>
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>

      {isPending ? (
        <Alert variant="info" role="status" aria-live="polite">
          Running vector retrieval…
        </Alert>
      ) : null}

      {errorMessage ? (
        <Alert variant="destructive" role="alert">
          <div className="flex items-start gap-2">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
            <span>{errorMessage}</span>
          </div>
        </Alert>
      ) : null}

      {result && result.hits.length === 0 ? (
        <Alert variant="warning" role="status" aria-live="polite">
          No matching chunks found for &ldquo;{result.query}&rdquo;.
        </Alert>
      ) : null}

      {result && result.hits.length > 0 ? (
        <div className="space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-slate-600">
            <span>
              Returned <strong>{result.hits.length}</strong> ranked chunk(s)
            </span>
            <span className="font-mono">
              Embedding: {result.embedding_model}
            </span>
          </div>

          <ol className="space-y-3" aria-label="Search results">
            {result.hits.map((hit, index) => {
              const pageSpan = formatPageSpan(hit.start_page, hit.end_page);
              return (
                <li key={hit.chunk_id}>
                  <Card>
                    <CardHeader className="flex flex-wrap items-center justify-between gap-2 py-3">
                      <CardTitle className="flex flex-wrap items-center gap-2 text-sm">
                        <Badge variant="info">#{index + 1}</Badge>
                        <span className="font-mono">{hit.source_path}</span>
                        <Badge variant="default">
                          Score: {hit.score.toFixed(4)}
                        </Badge>
                      </CardTitle>
                      <div className="flex flex-wrap items-center gap-2 text-xs text-slate-600">
                        <span>Chunk #{hit.ordinal}</span>
                        {pageSpan ? <Badge variant="default">{pageSpan}</Badge> : null}
                        <span className="font-mono">
                          lines {hit.start_line}–{hit.end_line}
                        </span>
                        <Link
                          href={`/chunks?doc_id=${encodeURIComponent(hit.doc_id)}`}
                          className="font-medium text-blue-700 hover:underline"
                        >
                          View doc chunks
                        </Link>
                      </div>
                    </CardHeader>
                    <CardContent className="space-y-2 pt-3">
                      {hit.heading_path.length > 0 ? (
                        <p className="text-xs font-medium text-slate-700">
                          Section: {hit.heading_path.join(" › ")}
                        </p>
                      ) : null}
                      <pre className="whitespace-pre-wrap break-words rounded-md bg-slate-50 p-3 font-sans text-sm leading-relaxed text-slate-900">
                        {hit.text}
                      </pre>
                    </CardContent>
                  </Card>
                </li>
              );
            })}
          </ol>
        </div>
      ) : null}
    </div>
  );
}
