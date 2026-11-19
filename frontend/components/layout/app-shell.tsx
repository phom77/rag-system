"use client";

import {
  BarChart3,
  BookOpen,
  Layers,
  MessageSquare,
  Search,
} from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import type { ReactNode } from "react";
import { Alert } from "@/components/ui/alert";
import { useCorpus } from "@/contexts/corpus-context";
import { cn } from "@/lib/utils";
import { CorpusSelector } from "./corpus-selector";
import { HealthBadge } from "./health-badge";

const NAV_ITEMS = [
  { href: "/chat", label: "Chat", icon: MessageSquare },
  { href: "/knowledge", label: "Knowledge", icon: BookOpen },
  { href: "/chunks", label: "Chunks", icon: Layers },
  { href: "/search", label: "Search", icon: Search },
  { href: "/eval", label: "Evaluation", icon: BarChart3 },
] as const;

export function AppShell({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const { corpora, isLoading, isError, error } = useCorpus();

  return (
    <div className="flex min-h-screen flex-col bg-slate-50 text-slate-900">
      <header className="sticky top-0 z-30 border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-4 px-4 py-3 sm:px-6">
          <div className="flex items-center gap-6">
            <Link
              href="/chat"
              className="text-base font-bold tracking-tight text-slate-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-600 rounded-sm"
            >
              RAG Workspace
            </Link>
            <nav aria-label="Workspace navigation" className="flex items-center gap-1">
              {NAV_ITEMS.map(({ href, label, icon: Icon }) => {
                const active =
                  pathname === href || pathname?.startsWith(`${href}/`);
                return (
                  <Link
                    key={href}
                    href={href}
                    aria-current={active ? "page" : undefined}
                    className={cn(
                      "inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-sm font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-600",
                      active
                        ? "bg-blue-50 text-blue-800"
                        : "text-slate-600 hover:bg-slate-100 hover:text-slate-900",
                    )}
                  >
                    <Icon className="h-4 w-4" aria-hidden="true" />
                    <span>{label}</span>
                  </Link>
                );
              })}
            </nav>
          </div>

          <div className="flex flex-wrap items-center gap-3">
            <CorpusSelector />
            <HealthBadge />
          </div>
        </div>
      </header>

      <main className="mx-auto w-full max-w-7xl flex-1 px-4 py-6 sm:px-6">
        {!isLoading && isError ? (
          <Alert variant="destructive" role="alert" className="mb-5">
            Failed to load corpora from backend:{" "}
            {error?.message ?? "Unknown error"}
          </Alert>
        ) : null}

        {!isLoading && !isError && corpora.length === 0 ? (
          <Alert variant="info" className="mb-5 flex flex-wrap items-center justify-between gap-3">
            <span>
              No corpora have been ingested yet. Upload files or ingest a local
              directory in Knowledge to begin searching and asking questions.
            </span>
            <Link
              href="/knowledge"
              className="font-semibold text-blue-800 underline underline-offset-4 hover:text-blue-950"
            >
              Go to Knowledge
            </Link>
          </Alert>
        ) : null}

        {children}
      </main>
    </div>
  );
}
