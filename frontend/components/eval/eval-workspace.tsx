"use client";

import { AlertCircle, BarChart3, Play } from "lucide-react";
import { type FormEvent, useEffect, useState } from "react";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { useCorpus } from "@/contexts/corpus-context";
import { runEvaluation } from "@/lib/api/client";
import { useAbortableRunner } from "@/lib/api/mutations";
import type { EvalReport, SliceMetrics } from "@/lib/api/types";

function formatMetric(value: number | null, unmeasured: boolean): string {
  if (unmeasured) return "NOT MEASURED";
  if (value === null || value === undefined) return "N/A";
  return value.toFixed(3);
}

export function EvalWorkspace() {
  const { selectedCorpusId, selectedCorpus, corpusSwitchEpoch } = useCorpus();
  const [datasetPath, setDatasetPath] = useState("benchmarks/dataset.jsonl");
  const [manifestPath, setManifestPath] = useState("");
  const [papersDir, setPapersDir] = useState("");
  const [verifyManifest, setVerifyManifest] = useState(false);
  const [retrievalOnly, setRetrievalOnly] = useState(true);
  const [judge, setJudge] = useState(false);
  const [k, setK] = useState("5");
  const [minScore, setMinScore] = useState("");
  const [isPending, setIsPending] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [report, setReport] = useState<EvalReport | null>(null);

  const { run, abort } = useAbortableRunner(runEvaluation);

  useEffect(() => {
    abort();
    setReport(null);
    setErrorMessage(null);
    setIsPending(false);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedCorpusId, corpusSwitchEpoch]);

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    setErrorMessage(null);

    const trimmedDataset = datasetPath.trim();
    if (!trimmedDataset) {
      setErrorMessage("Enter a dataset path.");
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
    setReport(null);
    try {
      const data = await run({
        dataset_path: trimmedDataset,
        manifest_path: manifestPath.trim() || null,
        papers_dir: papersDir.trim() || null,
        verify_manifest: verifyManifest,
        corpus_id: selectedCorpusId,
        k: parsedK,
        min_score: parsedMinScore,
        retrieval_only: retrievalOnly,
        judge: retrievalOnly ? false : judge,
      });
      setReport(data);
    } catch (error) {
      if (error instanceof DOMException && error.name === "AbortError") {
        return;
      }
      setErrorMessage(
        error instanceof Error ? error.message : "Evaluation failed",
      );
    } finally {
      setIsPending(false);
    }
  };

  const rows: SliceMetrics[] = report ? [report.overall, ...report.slices] : [];
  const qaUnmeasured = Boolean(
    report?.retrieval_only ||
      report?.unmeasured_metrics.includes("qa_metrics"),
  );
  const judgeUnmeasured = Boolean(
    qaUnmeasured ||
      !report?.judge_model ||
      report?.unmeasured_metrics.includes("judge_groundedness"),
  );

  return (
    <div className="space-y-6">
      <div>
        <h1 className="flex items-center gap-2 text-2xl font-bold tracking-tight text-slate-900">
          <BarChart3 className="h-6 w-6 text-blue-700" aria-hidden="true" />
          <span>Benchmark Evaluation</span>
        </h1>
        <p className="mt-1 text-sm text-slate-600">
          Run retrieval and grounded Q&A benchmark evaluations against{" "}
          <span className="font-mono font-medium text-slate-800">
            {selectedCorpus?.root_path ?? "active corpus"}
          </span>
          .
        </p>
      </div>

      <Card>
        <CardContent>
          <form onSubmit={handleSubmit} className="space-y-4">
            <div className="grid gap-4 sm:grid-cols-3">
              <div>
                <label
                  htmlFor="eval-dataset-path"
                  className="mb-1 block text-xs font-medium text-slate-700"
                >
                  Dataset Path
                </label>
                <Input
                  id="eval-dataset-path"
                  value={datasetPath}
                  onChange={(event) => setDatasetPath(event.target.value)}
                />
              </div>

              <div>
                <label
                  htmlFor="eval-manifest-path"
                  className="mb-1 block text-xs font-medium text-slate-700"
                >
                  Manifest Path (optional)
                </label>
                <Input
                  id="eval-manifest-path"
                  placeholder="benchmarks/manifest.json"
                  value={manifestPath}
                  onChange={(event) => setManifestPath(event.target.value)}
                />
              </div>

              <div>
                <label
                  htmlFor="eval-papers-dir"
                  className="mb-1 block text-xs font-medium text-slate-700"
                >
                  Papers Directory (optional)
                </label>
                <Input
                  id="eval-papers-dir"
                  placeholder="benchmarks/papers"
                  value={papersDir}
                  onChange={(event) => setPapersDir(event.target.value)}
                />
              </div>
            </div>

            <div className="flex flex-wrap items-end gap-5">
              <div className="w-28">
                <label
                  htmlFor="eval-k-input"
                  className="mb-1 block text-xs font-medium text-slate-700"
                >
                  Top-k (1–50)
                </label>
                <Input
                  id="eval-k-input"
                  type="number"
                  min={1}
                  max={50}
                  value={k}
                  onChange={(event) => setK(event.target.value)}
                />
              </div>

              <div className="w-36">
                <label
                  htmlFor="eval-min-score-input"
                  className="mb-1 block text-xs font-medium text-slate-700"
                >
                  Min Score (optional)
                </label>
                <Input
                  id="eval-min-score-input"
                  type="number"
                  step="0.01"
                  min={0}
                  value={minScore}
                  onChange={(event) => setMinScore(event.target.value)}
                />
              </div>

              <div className="flex flex-wrap gap-4 pb-1 text-xs text-slate-700">
                <label className="inline-flex items-center gap-2">
                  <input
                    type="checkbox"
                    checked={retrievalOnly}
                    onChange={(event) => setRetrievalOnly(event.target.checked)}
                  />
                  <span>Retrieval only</span>
                </label>
                <label className="inline-flex items-center gap-2">
                  <input
                    type="checkbox"
                    checked={judge}
                    disabled={retrievalOnly}
                    onChange={(event) => setJudge(event.target.checked)}
                  />
                  <span>Enable LLM judge</span>
                </label>
                <label className="inline-flex items-center gap-2">
                  <input
                    type="checkbox"
                    checked={verifyManifest}
                    onChange={(event) => setVerifyManifest(event.target.checked)}
                  />
                  <span>Verify manifest SHA-256</span>
                </label>
              </div>

              <Button type="submit" disabled={isPending} aria-busy={isPending}>
                <Play className="h-4 w-4" aria-hidden="true" />
                <span>{isPending ? "Running Evaluation…" : "Run Evaluation"}</span>
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>

      {isPending ? (
        <Alert variant="info" role="status" aria-live="polite">
          Running benchmark evaluation…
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

      {report ? (
        <div className="space-y-6">
          <Card>
            <CardHeader className="flex flex-wrap items-center justify-between gap-2">
              <CardTitle>Evaluation Summary</CardTitle>
              <div className="flex flex-wrap gap-2 text-xs">
                <Badge variant="info">k={report.k}</Badge>
                <Badge variant="default">
                  Embedding: {report.embedding_model}
                </Badge>
                <Badge variant={report.llm_model ? "default" : "warning"}>
                  LLM: {report.llm_model ?? "NOT MEASURED"}
                </Badge>
                <Badge variant={report.judge_model ? "default" : "warning"}>
                  Judge: {report.judge_model ?? "NOT MEASURED"}
                </Badge>
              </div>
            </CardHeader>
            <CardContent className="space-y-4">
              {report.unmeasured_metrics.length > 0 ? (
                <Alert variant="warning">
                  <span className="font-semibold">Unmeasured metrics: </span>
                  {report.unmeasured_metrics.map((metric) => (
                    <Badge key={metric} variant="warning" className="ml-1.5">
                      {metric}: NOT MEASURED
                    </Badge>
                  ))}
                </Alert>
              ) : null}

              <div className="overflow-x-auto">
                <table className="w-full border-collapse text-left text-xs">
                  <thead>
                    <tr className="border-b border-slate-200 font-semibold uppercase tracking-wide text-slate-500">
                      <th className="py-2 pr-3">Slice</th>
                      <th className="py-2 pr-3">Queries</th>
                      <th className="py-2 pr-3">Recall@k</th>
                      <th className="py-2 pr-3">nDCG@k</th>
                      <th className="py-2 pr-3">Coverage</th>
                      <th className="py-2 pr-3">Abstention</th>
                      <th className="py-2 pr-3">Verified Cit</th>
                      <th className="py-2 pr-3">Judge Supported</th>
                      <th className="py-2">Errors</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {rows.map((row) => (
                      <tr key={row.slice_name}>
                        <td className="py-2 pr-3 font-mono font-semibold text-slate-900">
                          {row.slice_name}
                        </td>
                        <td className="py-2 pr-3">{row.total_queries}</td>
                        <td className="py-2 pr-3 font-mono">
                          {formatMetric(row.mean_recall_at_k, false)}
                        </td>
                        <td className="py-2 pr-3 font-mono">
                          {formatMetric(row.mean_ndcg_at_k, false)}
                        </td>
                        <td className="py-2 pr-3 font-mono">
                          {formatMetric(row.answerable_coverage, qaUnmeasured)}
                        </td>
                        <td className="py-2 pr-3 font-mono">
                          {formatMetric(
                            row.unanswerable_abstention_rate,
                            qaUnmeasured,
                          )}
                        </td>
                        <td className="py-2 pr-3 font-mono">
                          {formatMetric(
                            row.verified_citation_rate,
                            qaUnmeasured,
                          )}
                        </td>
                        <td className="py-2 pr-3 font-mono">
                          {formatMetric(
                            row.judge_supported_rate,
                            judgeUnmeasured,
                          )}
                        </td>
                        <td className="py-2 font-mono">
                          {row.dependency_error_count}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Per-Query Traces ({report.queries.length})</CardTitle>
            </CardHeader>
            <CardContent className="space-y-3">
              {report.queries.map((q) => (
                <details
                  key={q.query_id}
                  className="rounded-lg border border-slate-200 bg-slate-50/50 p-3 text-sm"
                >
                  <summary className="flex cursor-pointer flex-wrap items-center justify-between gap-2 font-medium text-slate-900">
                    <span>
                      <span className="font-mono text-xs text-slate-500">
                        [{q.query_id}]
                      </span>{" "}
                      {q.query}
                    </span>
                    <span className="flex flex-wrap gap-1.5 text-xs">
                      <Badge variant="default">{q.slice_name}</Badge>
                      <Badge variant="info">{q.answerability}</Badge>
                      <Badge variant="default">
                        Recall: {formatMetric(q.recall_at_k, false)}
                      </Badge>
                      <Badge variant="default">
                        nDCG: {formatMetric(q.ndcg_at_k, false)}
                      </Badge>
                      {q.error ? (
                        <Badge variant="destructive">Error</Badge>
                      ) : null}
                    </span>
                  </summary>

                  <div className="mt-3 space-y-2 border-t border-slate-200 pt-3 text-xs text-slate-700">
                    <p>
                      <strong>Retrieved hits:</strong> {q.retrieved_count}
                    </p>
                    {q.retrieved_sources.length > 0 ? (
                      <ul className="list-disc pl-5 font-mono">
                        {q.retrieved_sources.map((src, idx) => (
                          <li key={idx}>
                            {String(src.source_path ?? "unknown")}
                            {src.start_page != null
                              ? ` p.${String(src.start_page)}`
                              : ""}
                            {src.score != null
                              ? ` (score ${Number(src.score).toFixed(3)})`
                              : ""}
                          </li>
                        ))}
                      </ul>
                    ) : null}
                    {q.qa_status ? (
                      <p>
                        <strong>Q&A status:</strong> {q.qa_status}
                      </p>
                    ) : null}
                    {q.answer ? (
                      <p>
                        <strong>Answer:</strong> {q.answer}
                      </p>
                    ) : null}
                    {q.citations_all_verified !== null ? (
                      <p>
                        <strong>Citations verified:</strong>{" "}
                        {String(q.citations_all_verified)}
                      </p>
                    ) : null}
                    {q.judge_groundedness ? (
                      <p>
                        <strong>Judge groundedness:</strong>{" "}
                        {q.judge_groundedness}
                        {q.judge_rationale ? ` — ${q.judge_rationale}` : ""}
                      </p>
                    ) : null}
                    {q.error ? (
                      <Alert variant="destructive" role="alert">
                        {q.error}
                      </Alert>
                    ) : null}
                  </div>
                </details>
              ))}
            </CardContent>
          </Card>
        </div>
      ) : null}
    </div>
  );
}
