"use client";

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { type ReactNode, useState } from "react";
import { Toaster } from "sonner";
import { AppShell } from "@/components/layout/app-shell";
import { CorpusProvider } from "@/contexts/corpus-context";

export function Providers({ children }: { children: ReactNode }) {
  const [queryClient] = useState(
    () =>
      new QueryClient({
        defaultOptions: {
          queries: {
            staleTime: 10_000,
            retry: 1,
            refetchOnWindowFocus: false,
          },
        },
      }),
  );

  return (
    <QueryClientProvider client={queryClient}>
      <CorpusProvider>
        <AppShell>{children}</AppShell>
        <Toaster position="bottom-right" richColors />
      </CorpusProvider>
    </QueryClientProvider>
  );
}
