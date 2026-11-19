import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";
import { AppShell } from "@/components/layout/app-shell";
import { sampleAskAnswered, sampleAskNoAnswer } from "@/test-utils/fixtures";
import { renderWithProviders } from "@/test-utils/render";
import { server } from "@/test-utils/msw/server";
import { ChatWorkspace } from "./chat-workspace";

describe("ChatWorkspace", () => {
  it("submits question, renders grounded answer, and opens Citation Inspector dialog", async () => {
    const user = userEvent.setup();
    renderWithProviders(<ChatWorkspace />);

    await user.type(
      screen.getByLabelText("Question"),
      "What does scaled dot-product attention do?",
    );
    await user.click(screen.getByRole("button", { name: /ask question/i }));

    expect(await screen.findByText(/Grounded Answer/i)).toBeInTheDocument();
    expect(
      screen.getByText(/Scaled dot-product attention computes weights/i),
    ).toBeInTheDocument();

    const citationBtn = screen.getByRole("button", { name: /\[C1\]/i });
    await user.click(citationBtn);

    expect(
      await screen.findByText(/Citation \[C1\] — attention\.pdf/i),
    ).toBeInTheDocument();
    expect(
      screen.getByText(/Section: 3 Model Architecture › 3\.2 Attention/i),
    ).toBeInTheDocument();
    expect(
      screen.getByText(
        "Scaled dot-product attention computes compatibility using queries and keys.",
      ),
    ).toBeInTheDocument();
  });

  it("handles optional missing citation metadata and no_answer abstention cleanly", async () => {
    const user = userEvent.setup();
    server.use(
      http.post("/api/v1/ask", () => HttpResponse.json(sampleAskNoAnswer)),
    );

    renderWithProviders(<ChatWorkspace />);

    await user.type(screen.getByLabelText("Question"), "Price of coffee?");
    await user.click(screen.getByRole("button", { name: /ask question/i }));

    expect(
      await screen.findByText(/Insufficient Evidence — Not Answered/i),
    ).toBeInTheDocument();
    expect(
      screen.getByText(/No supporting passages met score threshold/i),
    ).toBeInTheDocument();

    // Missing citation optional fields still open safely
    server.use(
      http.post("/api/v1/ask", () =>
        HttpResponse.json({
          ...sampleAskAnswered,
          citations: [
            {
              label: "C1",
              chunk_id: "c-min",
              source_path: "notes.md",
              revision_id: "r1",
              start_line: 10,
              end_line: 12,
              start_page: null,
              end_page: null,
              parser: null,
              heading_path: [],
              score: 0.71,
              text: null,
            },
          ],
        }),
      ),
    );
    await user.click(screen.getByRole("button", { name: /ask question/i }));
    await user.click(await screen.findByRole("button", { name: /\[C1\]/i }));
    expect(
      await screen.findByText(/Excerpt text was not included/i),
    ).toBeInTheDocument();
  });

  it("preserves question input on 503 failure and sanitizes untrusted HTML/links", async () => {
    const user = userEvent.setup();
    server.use(
      http.post("/api/v1/ask", () =>
        HttpResponse.json({ detail: "LLM endpoint unavailable" }, { status: 503 }),
      ),
    );

    renderWithProviders(<ChatWorkspace />);
    const input = screen.getByLabelText("Question");
    await user.type(input, "Check dependency failure");
    await user.click(screen.getByRole("button", { name: /ask question/i }));

    expect(
      await screen.findByText("LLM endpoint unavailable"),
    ).toBeInTheDocument();
    expect(input).toHaveValue("Check dependency failure");

    // Untrusted script & javascript: link
    server.use(
      http.post("/api/v1/ask", () =>
        HttpResponse.json({
          ...sampleAskAnswered,
          answer:
            'Answer <script>alert(1)</script> [bad](javascript:alert(1)) safe text',
        }),
      ),
    );
    await user.click(screen.getByRole("button", { name: /ask question/i }));
    expect(await screen.findByText(/safe text/i)).toBeInTheDocument();
    expect(document.querySelector("script")).toBeNull();
    const badLink = screen.queryByRole("link", { name: "bad" });
    if (badLink) {
      expect(badLink.getAttribute("href") ?? "").not.toContain("javascript:");
    }
  });

  it("cancels or clears previous corpus Q&A results when switching corpus", async () => {
    const user = userEvent.setup();
    renderWithProviders(
      <AppShell>
        <ChatWorkspace />
      </AppShell>,
    );

    const corpusSelect = await screen.findByLabelText("Active corpus");
    await waitFor(() => expect(corpusSelect).not.toBeDisabled());

    await user.type(screen.getByLabelText("Question"), "What is attention?");
    await user.click(screen.getByRole("button", { name: /ask question/i }));
    expect(await screen.findByText(/Grounded Answer/i)).toBeInTheDocument();

    await user.selectOptions(corpusSelect, "corpus-beta");

    await waitFor(() => {
      expect(screen.queryByText(/Grounded Answer/i)).not.toBeInTheDocument();
    });
  });
});
