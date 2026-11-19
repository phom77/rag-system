import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";
import { EvalWorkspace } from "@/components/eval/eval-workspace";
import { renderWithProviders } from "@/test-utils/render";
import { server } from "@/test-utils/msw/server";
import { SearchWorkspace } from "./search-workspace";

describe("SearchWorkspace and EvalWorkspace", () => {
  it("runs semantic search, handles zero hits, and displays 503 errors", async () => {
    const user = userEvent.setup();
    renderWithProviders(<SearchWorkspace />);

    await user.type(screen.getByLabelText("Query"), "attention");
    await user.click(screen.getByRole("button", { name: /^search$/i }));

    expect(await screen.findByText(/Score: 0\.9123/i)).toBeInTheDocument();
    expect(
      screen.getByRole("link", { name: /view doc chunks/i }),
    ).toHaveAttribute("href", "/chunks?doc_id=doc-1");

    server.use(
      http.post("/api/v1/search", () =>
        HttpResponse.json({
          corpus_id: "corpus-alpha",
          root_path: "/data/papers",
          query: "missing",
          embedding_model: "text-embedding-3-small",
          hits: [],
        }),
      ),
    );
    await user.click(screen.getByRole("button", { name: /^search$/i }));
    expect(
      await screen.findByText(/No matching chunks found/i),
    ).toBeInTheDocument();

    server.use(
      http.post("/api/v1/search", () =>
        HttpResponse.json({ detail: "OpenSearch down" }, { status: 503 }),
      ),
    );
    await user.click(screen.getByRole("button", { name: /^search$/i }));
    expect(await screen.findByText("OpenSearch down")).toBeInTheDocument();
  });

  it("runs retrieval-only evaluation and shows NOT MEASURED indicators + query traces", async () => {
    const user = userEvent.setup();
    renderWithProviders(<EvalWorkspace />);

    await user.click(screen.getByRole("button", { name: /run evaluation/i }));

    expect(await screen.findByText("Evaluation Summary")).toBeInTheDocument();
    expect(screen.getAllByText(/NOT MEASURED/i).length).toBeGreaterThan(0);
    expect(screen.getAllByText("0.850")).toHaveLength(2);
    expect(screen.getAllByText("0.780")).toHaveLength(2);
    expect(screen.getByText(/\[q1\]/i)).toBeInTheDocument();
  });
});
