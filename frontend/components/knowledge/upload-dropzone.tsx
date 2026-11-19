"use client";

import { UploadCloud } from "lucide-react";
import { type FormEvent, useState } from "react";
import { useDropzone } from "react-dropzone";
import { toast } from "sonner";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { useUploadFilesMutation } from "@/lib/api/mutations";
import type { IngestResponse } from "@/lib/api/types";
import { cn } from "@/lib/utils";
import { IngestOutcomeSummary } from "./ingest-outcome-summary";

export function UploadDropzone() {
  const [selectedFiles, setSelectedFiles] = useState<File[]>([]);
  const [corpusName, setCorpusName] = useState("default");
  const [noEmbed, setNoEmbed] = useState(false);
  const [doclingOcr, setDoclingOcr] = useState(false);
  const [validationError, setValidationError] = useState<string | null>(null);
  const [lastResult, setLastResult] = useState<IngestResponse | null>(null);

  const uploadMutation = useUploadFilesMutation();

  const { getRootProps, getInputProps, isDragActive, inputRef } = useDropzone({
    multiple: true,
    onDrop: (acceptedFiles) => {
      setValidationError(null);
      setSelectedFiles(acceptedFiles);
    },
  });

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    setValidationError(null);
    if (selectedFiles.length === 0) {
      setValidationError("Select at least one document file to upload.");
      return;
    }

    try {
      const result = await uploadMutation.mutateAsync({
        files: selectedFiles,
        corpus_name: corpusName.trim() || "default",
        no_embed: noEmbed,
        docling_ocr: doclingOcr ? true : null,
      });
      setLastResult(result);
      setSelectedFiles([]);
      if (inputRef.current) {
        inputRef.current.value = "";
      }
      toast.success(
        `Uploaded ${result.files.length} file(s), ${result.total_passages} passages`,
      );
    } catch {
      // Error surfaced via uploadMutation.error
    }
  };

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          <UploadCloud className="h-4 w-4 text-blue-700" aria-hidden="true" />
          <span>Upload Documents</span>
        </CardTitle>
      </CardHeader>
      <CardContent>
        <form onSubmit={handleSubmit} className="space-y-4">
          <div
            {...getRootProps()}
            className={cn(
              "cursor-pointer rounded-lg border-2 border-dashed p-5 text-center transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-600",
              isDragActive
                ? "border-blue-600 bg-blue-50"
                : "border-slate-300 bg-slate-50 hover:border-slate-400",
            )}
          >
            <input
              {...getInputProps({
                id: "upload-files-input",
                "aria-label": "Choose document files to upload",
              })}
            />
            <p className="text-sm font-medium text-slate-800">
              Drag & drop files here, or click to browse
            </p>
            <p className="mt-1 text-xs text-slate-500">
              Supports Markdown, TXT, PDF, DOCX, PPTX, XLSX, HTML, CSV, and
              more.
            </p>
          </div>

          {selectedFiles.length > 0 ? (
            <ul className="space-y-1 text-xs text-slate-700" aria-label="Selected upload files">
              {selectedFiles.map((file) => (
                <li
                  key={`${file.name}-${file.size}`}
                  className="flex items-center justify-between rounded border border-slate-200 bg-white px-2.5 py-1"
                >
                  <span className="font-mono">{file.name}</span>
                  <span className="text-slate-500">
                    {(file.size / 1024).toFixed(1)} KB
                  </span>
                </li>
              ))}
            </ul>
          ) : null}

          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <label
                htmlFor="upload-corpus-name"
                className="mb-1 block text-xs font-medium text-slate-700"
              >
                Corpus Name
              </label>
              <Input
                id="upload-corpus-name"
                value={corpusName}
                onChange={(event) => setCorpusName(event.target.value)}
                placeholder="default"
              />
            </div>

            <div className="flex flex-col justify-end gap-2 pb-1 text-xs text-slate-700">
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
          </div>

          {validationError ? (
            <Alert variant="warning" role="alert">
              {validationError}
            </Alert>
          ) : null}

          {uploadMutation.isError ? (
            <Alert variant="destructive" role="alert">
              {uploadMutation.error instanceof Error
                ? uploadMutation.error.message
                : "Upload failed"}
            </Alert>
          ) : null}

          {lastResult ? <IngestOutcomeSummary result={lastResult} /> : null}

          <Button
            type="submit"
            disabled={uploadMutation.isPending}
            aria-busy={uploadMutation.isPending}
          >
            {uploadMutation.isPending ? "Uploading & Ingesting…" : "Upload & Ingest"}
          </Button>
        </form>
      </CardContent>
    </Card>
  );
}
