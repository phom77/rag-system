"use client";

import { FolderInput } from "lucide-react";
import { type FormEvent, useState } from "react";
import { toast } from "sonner";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { useIngestDirectoryMutation } from "@/lib/api/mutations";
import type { IngestResponse } from "@/lib/api/types";
import { IngestOutcomeSummary } from "./ingest-outcome-summary";

export function DirectoryIngestForm() {
  const [directory, setDirectory] = useState("");
  const [noEmbed, setNoEmbed] = useState(false);
  const [doclingOcr, setDoclingOcr] = useState(false);
  const [validationError, setValidationError] = useState<string | null>(null);
  const [lastResult, setLastResult] = useState<IngestResponse | null>(null);

  const ingestMutation = useIngestDirectoryMutation();

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    setValidationError(null);
    const trimmed = directory.trim();
    if (!trimmed) {
      setValidationError("Enter a server-side directory path to ingest.");
      return;
    }

    try {
      const result = await ingestMutation.mutateAsync({
        directory: trimmed,
        no_embed: noEmbed,
        docling_ocr: doclingOcr ? true : null,
      });
      setLastResult(result);
      toast.success(
        `Ingested ${result.total_passages} passages from ${result.root}`,
      );
    } catch {
      // Error surfaced via ingestMutation.error
    }
  };

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          <FolderInput className="h-4 w-4 text-blue-700" aria-hidden="true" />
          <span>Ingest Server Directory</span>
        </CardTitle>
      </CardHeader>
      <CardContent>
        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label
              htmlFor="ingest-directory-path"
              className="mb-1 block text-xs font-medium text-slate-700"
            >
              Directory Path
            </label>
            <Input
              id="ingest-directory-path"
              value={directory}
              onChange={(event) => setDirectory(event.target.value)}
              placeholder="/path/to/papers or benchmarks/papers"
            />
          </div>

          <div className="flex flex-wrap gap-4 text-xs text-slate-700">
            <label className="inline-flex items-center gap-2">
              <input
                type="checkbox"
                checked={noEmbed}
                onChange={(event) => setNoEmbed(event.target.checked)}
              />
              <span>Skip embeddings (--no-embed)</span>
            </label>
            <label className="inline-flex items-center gap-2">
              <input
                type="checkbox"
                checked={doclingOcr}
                onChange={(event) => setDoclingOcr(event.target.checked)}
              />
              <span>Force Docling OCR</span>
            </label>
          </div>

          {validationError ? (
            <Alert variant="warning" role="alert">
              {validationError}
            </Alert>
          ) : null}

          {ingestMutation.isError ? (
            <Alert variant="destructive" role="alert">
              {ingestMutation.error instanceof Error
                ? ingestMutation.error.message
                : "Directory ingest failed"}
            </Alert>
          ) : null}

          {lastResult ? <IngestOutcomeSummary result={lastResult} /> : null}

          <Button
            type="submit"
            variant="secondary"
            disabled={ingestMutation.isPending}
            aria-busy={ingestMutation.isPending}
          >
            {ingestMutation.isPending ? "Ingesting Directory…" : "Ingest Directory"}
          </Button>
        </form>
      </CardContent>
    </Card>
  );
}
