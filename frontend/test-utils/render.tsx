import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, type RenderOptions } from "@testing-library/react";
import type { RequestHandler } from "msw";
import type { ReactElement, ReactNode } from "react";
import { CorpusProvider } from "@/contexts/corpus-context";
import { server } from "./msw/server";
import { setMockLocation } from "./setup";

export interface RenderWithProvidersOptions
  extends Omit<RenderOptions, "wrapper"> {
  handlers?: RequestHandler[];
  pathname?: string;
  search?: string;
  withCorpusProvider?: boolean;
}

export function renderWithProviders(
  ui: ReactElement,
  {
    handlers,
    pathname = "/chat",
    search = "",
    withCorpusProvider = true,
    ...options
  }: RenderWithProvidersOptions = {},
) {
  setMockLocation(pathname, search);
  if (handlers && handlers.length > 0) {
    server.use(...handlers);
  }

  const queryClient = new QueryClient({
    defaultOptions: {
      queries: {
        retry: false,
      },
      mutations: {
        retry: false,
      },
    },
  });

  function Wrapper({ children }: { children: ReactNode }) {
    const inner = withCorpusProvider ? (
      <CorpusProvider>{children}</CorpusProvider>
    ) : (
      children
    );
    return (
      <QueryClientProvider client={queryClient}>{inner}</QueryClientProvider>
    );
  }

  return {
    queryClient,
    ...render(ui, { wrapper: Wrapper, ...options }),
  };
}
