"use client";

import { AlertCircle, BookCheck, MessageSquare, Send } from "lucide-react";
import { type FormEvent, useEffect, useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { formatPageSpan } from "@/components/chunks/chunk-list";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Dialog, DialogContent } from "@/components/ui/dialog";
import { Input, Textarea } from "@/components/ui/input";
import { useCorpus } from "@/contexts/corpus-context";
import { askQuestion } from "@/lib/api/client";
import { useAbortableRunner } from "@/lib/api/mutations";
import type { AskResponse, CitationItem } from "@/lib/api/types";

function safeUrlTransform(url: string): string {
  if (/^(https?:|mailto:)/i.test(url)) {
    return url;
  }
  return "";
}

export function ChatWorkspace() {
  const { selectedCorpusId, selectedCorpus, corpusSwitchEpoch } = useCorpus();
  const [question, setQuestion] = useState("");
  const [k, setK] = useState("5");
  const [minScore, setMinScore] = useState("");
  const [isPending, setIsPending] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [response, setResponse] = useState<AskResponse | null>(null);
  const [activeCitation, setActiveCitation] = useState<CitationItem | null>(
    null,
  );

  const { run, abort } = useAbortableRunner(askQuestion);

  // Cancel any in-flight Q&A request and discard stale response on corpus switch.
  useEffect(() => {
    abort();
    setResponse(null);
    setActiveCitation(null);
    setErrorMessage(null);
    setIsPending(false);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedCorpusId, corpusSwitchEpoch]);

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    setErrorMessage(null);

    const trimmed = question.trim();
    if (!trimmed) {
      setErrorMessage("Enter a question before submitting.");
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
    setResponse(null);
    setActiveCitation(null);
    try {
      const result = await run({
        question: trimmed,
        corpus_id: selectedCorpusId,
        k: parsedK,
        min_score: parsedMinScore,
      });
      setResponse(result);
    } catch (error) {
      if (error instanceof DOMException && error.name === "AbortError") {
        return;
      }
      setErrorMessage(
        error instanceof Error ? error.message : "Failed to answer question",
      );
    } finally {
      setIsPending(false);
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="flex items-center gap-2 text-2xl font-bold tracking-tight text-slate-900">
          <MessageSquare className="h-6 w-6 text-blue-700" aria-hidden="true" />
          <span>Grounded Q&A</span>
        </h1>
        <p className="mt-1 text-sm text-slate-600">
          Ask questions scoped to{" "}
          <span className="font-mono font-medium text-slate-800">
            {selectedCorpus?.root_path ?? "active corpus"}
          </span>{" "}
          with verified citations or explicit abstention when evidence is
          insufficient.
        </p>
      </div>

      <Card>
        <CardContent>
          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label
                htmlFor="chat-question-input"
                className="mb-1.5 block text-xs font-semibold uppercase tracking-wide text-slate-600"
              >
                Question
              </label>
              <Textarea
                id="chat-question-input"
                placeholder="Ask a question about the selected corpus…"
                value={question}
                onChange={(event) => setQuestion(event.target.value)}
                rows={3}
              />
            </div>

            <div className="flex flex-wrap items-end gap-4">
              <div className="w-28">
                <label
                  htmlFor="chat-k-input"
                  className="mb-1 block text-xs font-medium text-slate-700"
                >
                  Top-k (1–50)
                </label>
                <Input
                  id="chat-k-input"
                  type="number"
                  min={1}
                  max={50}
                  value={k}
                  onChange={(event) => setK(event.target.value)}
                />
              </div>

              <div className="w-36">
                <label
                  htmlFor="chat-min-score-input"
                  className="mb-1 block text-xs font-medium text-slate-700"
                >
                  Min Score (optional)
                </label>
                <Input
                  id="chat-min-score-input"
                  type="number"
                  step="0.01"
                  min={0}
                  placeholder="e.g. 0.45"
                  value={minScore}
                  onChange={(event) => setMinScore(event.target.value)}
                />
              </div>

              <Button type="submit" disabled={isPending} aria-busy={isPending}>
                <Send className="h-4 w-4" aria-hidden="true" />
                <span>{isPending ? "Generating Answer…" : "Ask Question"}</span>
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>

      {isPending ? (
        <Alert variant="info" role="status" aria-live="polite">
          Retrieving passages and generating grounded answer…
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

      {response && response.status === "no_answer" ? (
        <Alert variant="warning" role="status" aria-live="polite">
          <div className="space-y-1">
            <p className="font-semibold">
              Insufficient Evidence — Not Answered (`no_answer`)
            </p>
            <p>
              {response.reason ??
                "The retrieved passages did not provide enough support to answer reliably."}
            </p>
            <p className="text-xs opacity-80">
              Retrieved passages considered: {response.retrieved_count} · Model:{" "}
              {response.llm_model}
            </p>
          </div>
        </Alert>
      ) : null}

      {response && response.status !== "no_answer" ? (
        <Card>
          <CardHeader className="flex flex-wrap items-center justify-between gap-2">
            <CardTitle className="flex items-center gap-2">
              <BookCheck className="h-4 w-4 text-emerald-700" aria-hidden="true" />
              <span>Grounded Answer</span>
            </CardTitle>
            <div className="flex flex-wrap items-center gap-2 text-xs">
              <Badge variant="success">{response.status}</Badge>
              <Badge variant="default">
                {response.retrieved_count} retrieved
              </Badge>
              <Badge variant="default">{response.llm_model}</Badge>
            </div>
          </CardHeader>
          <CardContent className="space-y-5">
            <div className="prose prose-sm max-w-none text-slate-900">
              <ReactMarkdown
                remarkPlugins={[remarkGfm]}
                urlTransform={safeUrlTransform}
              >
                {response.answer}
              </ReactMarkdown>
            </div>

            <div className="border-t border-slate-100 pt-4">
              <h3 className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-600">
                Verified Citations ({response.citations.length})
              </h3>
              {response.citations.length === 0 ? (
                <p className="text-xs text-slate-500">
                  No citations attached.
                </p>
              ) : (
                <ul className="flex flex-wrap gap-2">
                  {response.citations.map((citation) => {
                    const pageSpan = formatPageSpan(
                      citation.start_page,
                      citation.end_page,
                    );
                    return (
                      <li key={`${citation.label}-${citation.chunk_id}`}>
                        <Button
                          variant="outline"
                          size="sm"
                          onClick={() => setActiveCitation(citation)}
                          className="h-auto py-1.5 text-left"
                        >
                          <span className="font-bold text-blue-700">
                            [{citation.label}]
                          </span>
                          <span className="font-mono text-xs">
                            {citation.source_path}
                          </span>
                          {pageSpan ? (
                            <span className="text-slate-500">{pageSpan}</span>
                          ) : null}
                          <span className="text-slate-400">
                            ({citation.score.toFixed(3)})
                          </span>
                        </Button>
                      </li>
                    );
                  })}
                </ul>
              )}
            </div>
          </CardContent>
        </Card>
      ) : null}

      <Dialog
        open={Boolean(activeCitation)}
        onOpenChange={(open) => {
          if (!open) setActiveCitation(null);
        }}
      >
        <DialogContent
          title={
            activeCitation
              ? `Citation [${activeCitation.label}] — ${activeCitation.source_path}`
              : "Citation Details"
          }
          description={
            activeCitation
              ? `Score: ${activeCitation.score.toFixed(4)} · Lines ${activeCitation.start_line}–${activeCitation.end_line}`
              : undefined
          }
        >
          {activeCitation ? (
            <div className="space-y-3 text-sm">
              <div className="flex flex-wrap gap-2">
                <Badge variant="info">[{activeCitation.label}]</Badge>
                {formatPageSpan(
                  activeCitation.start_page,
                  activeCitation.end_page,
                ) ? (
                  <Badge variant="default">
                    {formatPageSpan(
                      activeCitation.start_page,
                      activeCitation.end_page,
                    )}
                  </Badge>
                ) : null}
                {activeCitation.parser ? (
                  <Badge variant="default">Parser: {activeCitation.parser}</Badge>
                ) : null}
                <Badge variant="default">
                  lines {activeCitation.start_line}–{activeCitation.end_line}
                </Badge>
              </div>

              {activeCitation.heading_path.length > 0 ? (
                <p className="text-xs font-medium text-slate-700">
                  Section: {activeCitation.heading_path.join(" › ")}
                </p>
              ) : null}

              {activeCitation.text ? (
                <pre className="whitespace-pre-wrap break-words rounded-md border border-slate-200 bg-slate-50 p-3 font-sans text-sm leading-relaxed text-slate-900">
                  {activeCitation.text}
                </pre>
              ) : (
                <p className="text-xs text-slate-500">
                  Excerpt text was not included in this citation record.
                </p>
              )}
            </div>
          ) : null}
        </DialogContent>
      </Dialog>
    </div>
  );
}
