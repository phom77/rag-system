import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";
import { useCorpus } from "@/contexts/corpus-context";
import { degradedHealthResponse } from "@/test-utils/fixtures";
import { renderWithProviders } from "@/test-utils/render";
import { AppShell } from "./app-shell";

function CorpusProbe() {
  const { selectedCorpusId, corpusSwitchEpoch } = useCorpus();
  return (
    <div>
      <span data-testid="selected-corpus">{selectedCorpusId ?? "none"}</span>
      <span data-testid="switch-epoch">{corpusSwitchEpoch}</span>
    </div>
  );
}

describe("AppShell", () => {
  it("shows System Ready and all workspace navigation links when dependencies are healthy", async () => {
    renderWithProviders(
      <AppShell>
        <CorpusProbe />
      </AppShell>,
    );

    expect(await screen.findByText("System Ready")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /chat/i })).toHaveAttribute("href", "/chat");
    expect(screen.getByRole("link", { name: /knowledge/i })).toHaveAttribute("href", "/knowledge");
    expect(screen.getByRole("link", { name: /chunks/i })).toHaveAttribute("href", "/chunks");
    expect(screen.getByRole("link", { name: /search/i })).toHaveAttribute("href", "/search");
    expect(screen.getByRole("link", { name: /evaluation/i })).toHaveAttribute("href", "/eval");

    await waitFor(() => {
      expect(screen.getByTestId("selected-corpus")).toHaveTextContent("corpus-alpha");
    });
  });

  it("displays Degraded status badge when OpenSearch or LLM is unavailable", async () => {
    renderWithProviders(
      <AppShell>
        <div>Body</div>
      </AppShell>,
      {
        handlers: [
          http.get("/api/v1/health", () => HttpResponse.json(degradedHealthResponse)),
        ],
      },
    );

    expect(await screen.findByText(/Degraded:/i)).toBeInTheDocument();
    expect(screen.getByText(/OpenSearch: unreachable/i)).toBeInTheDocument();
  });

  it("displays Backend unreachable badge when health request errors", async () => {
    renderWithProviders(
      <AppShell>
        <div>Body</div>
      </AppShell>,
      {
        handlers: [http.get("/api/v1/health", () => HttpResponse.error())],
      },
    );

    expect(await screen.findByText("Backend unreachable")).toBeInTheDocument();
  });

  it("shows empty-corpus guidance banner linking to Knowledge when no corpora exist", async () => {
    renderWithProviders(
      <AppShell>
        <CorpusProbe />
      </AppShell>,
      {
        handlers: [http.get("/api/v1/corpora", () => HttpResponse.json([]))],
      },
    );

    expect(
      await screen.findByText(/No corpora have been ingested yet/i),
    ).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /go to knowledge/i })).toHaveAttribute(
      "href",
      "/knowledge",
    );
    expect(screen.getByTestId("selected-corpus")).toHaveTextContent("none");
  });

  it("updates active corpus and increments corpusSwitchEpoch on corpus switch", async () => {
    const user = userEvent.setup();
    renderWithProviders(
      <AppShell>
        <CorpusProbe />
      </AppShell>,
    );

    const select = await screen.findByLabelText("Active corpus");
    await waitFor(() => {
      expect(screen.getByTestId("selected-corpus")).toHaveTextContent("corpus-alpha");
    });

    await user.selectOptions(select, "corpus-beta");

    expect(screen.getByTestId("selected-corpus")).toHaveTextContent("corpus-beta");
    expect(screen.getByTestId("switch-epoch")).toHaveTextContent("1");
  });
});
