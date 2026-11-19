"use client";

import { Activity, AlertTriangle, CheckCircle2, XCircle } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { useHealthQuery } from "@/lib/api/queries";

export function HealthBadge() {
  const { data, isLoading, isError, error } = useHealthQuery();

  if (isLoading) {
    return (
      <Badge variant="default" role="status" aria-live="polite">
        <Activity className="h-3.5 w-3.5 animate-pulse" aria-hidden="true" />
        <span>Checking backend…</span>
      </Badge>
    );
  }

  if (isError || !data) {
    const message = error instanceof Error ? error.message : "unreachable";
    return (
      <Badge
        variant="destructive"
        role="status"
        aria-live="polite"
        title={message}
      >
        <XCircle className="h-3.5 w-3.5" aria-hidden="true" />
        <span>Backend unreachable</span>
      </Badge>
    );
  }

  const issues: string[] = [];
  if (data.status !== "ok") issues.push(`status: ${data.status}`);
  if (data.sqlite !== "ok") issues.push(`SQLite: ${data.sqlite}`);
  if (data.opensearch !== "ok") issues.push(`OpenSearch: ${data.opensearch}`);
  if (data.docling !== "ok") issues.push(`Docling: ${data.docling}`);
  if (!data.embedding_configured) issues.push("Embedding unconfigured");
  if (!data.llm_configured) issues.push("LLM unconfigured");

  if (issues.length === 0) {
    return (
      <Badge
        variant="success"
        role="status"
        aria-live="polite"
        title={`SQLite: ${data.sqlite} | OpenSearch: ${data.opensearch} | Docling: ${data.docling} | Embedding: ${data.embedding_model} | LLM: ${data.llm_model ?? "none"}`}
      >
        <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
        <span>System Ready</span>
      </Badge>
    );
  }

  return (
    <Badge
      variant={data.status === "degraded" || data.opensearch !== "ok" ? "destructive" : "warning"}
      role="status"
      aria-live="polite"
      title={issues.join(" · ")}
    >
      <AlertTriangle className="h-3.5 w-3.5" aria-hidden="true" />
      <span>Degraded: {issues.join(", ")}</span>
    </Badge>
  );
}
