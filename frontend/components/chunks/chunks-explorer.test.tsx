import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";
import { sampleChunksDoc1, sampleDocumentsAlpha } from "@/test-utils/fixtures";
import { renderWithProviders } from "@/test-utils/render";
import { server } from "@/test-utils/msw/server";
import { ChunksExplorer } from "./chunks-explorer";

describe("ChunksExplorer", () => {
  it("loads chunks for a document via ?doc_id= and filters locally by text, heading, or page", async () => {
    const user = userEvent.setup();
    renderWithProviders(<ChunksExplorer />, {
      pathname: "/chunks",
      search: "doc_id=doc-1",
    });

    expect(
      await screen.findByText(/Scaled dot-product attention computes compatibility/i),
    ).toBeInTheDocument();
    expect(
      screen.getByText(/Multi-head attention allows attending/i),
    ).toBeInTheDocument();
    expect(screen.getByText("Showing 2 of 2 chunks")).toBeInTheDocument();

    const filterInput = screen.getByLabelText("Filter Chunks");
    await user.type(filterInput, "Multi-head");

    expect(screen.getByText("Showing 1 of 2 chunks")).toBeInTheDocument();
    expect(
      screen.queryByText(/Scaled dot-product attention computes compatibility/i),
    ).not.toBeInTheDocument();

    // Filter by exact page number
    await user.clear(filterInput);
    await user.type(filterInput, "4");
    expect(screen.getByText("Showing 1 of 2 chunks")).toBeInTheDocument();
    expect(
      screen.getByText(/Scaled dot-product attention computes compatibility/i),
    ).toBeInTheDocument();
  });

  it("switches selected document via dropdown and safely escapes HTML markup", async () => {
    const user = userEvent.setup();
    server.use(
      http.get("/api/v1/documents/doc-2/chunks", () =>
        HttpResponse.json({
          document: sampleDocumentsAlpha[1],
          chunks: [
            {
              ...sampleChunksDoc1[0],
              chunk_id: "chunk-doc2",
              ordinal: 0,
              text: '<img src=x onerror="alert(1)"> Safe markdown notes chunk',
              start_page: null,
              end_page: null,
              heading_path: ["Notes"],
            },
          ],
        }),
      ),
    );

    renderWithProviders(<ChunksExplorer />, { pathname: "/chunks" });

    const select = await screen.findByLabelText(
      "Select document to inspect chunks",
    );
    await waitFor(() => {
      expect(select).not.toBeDisabled();
    });

    await user.selectOptions(select, "doc-2");

    expect(
      await screen.findByText(/Safe markdown notes chunk/i),
    ).toBeInTheDocument();
    expect(
      screen.getByText(/<img src=x onerror="alert\(1\)">/i),
    ).toBeInTheDocument();
    expect(document.querySelector("img")).toBeNull();
  });
});
