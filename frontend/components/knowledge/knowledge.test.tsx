import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";
import {
  sampleChunksDoc1,
  sampleDocumentsAlpha,
  sampleGDriveStatusDisconnected,
  sampleGDriveStatusUnconfigured,
} from "@/test-utils/fixtures";
import { renderWithProviders } from "@/test-utils/render";
import { server } from "@/test-utils/msw/server";
import { DirectoryIngestForm } from "./directory-ingest-form";
import { DocumentInventory } from "./document-inventory";
import { GoogleDriveIngestCard } from "./google-drive-ingest-card";
import { UploadDropzone } from "./upload-dropzone";

describe("Knowledge workspace", () => {
  it("validates empty upload selection, uploads files, and surfaces 400 errors cleanly", async () => {
    const user = userEvent.setup();
    renderWithProviders(<UploadDropzone />);

    await user.click(screen.getByRole("button", { name: /upload & ingest/i }));
    expect(
      await screen.findByText(/Select at least one document file/i),
    ).toBeInTheDocument();

    const fileInput = screen.getByLabelText("Choose document files to upload");
    const file = new File(["# Doc"], "paper.pdf", { type: "application/pdf" });
    await user.upload(fileInput, file);

    await user.clear(screen.getByLabelText("Corpus Name"));
    await user.type(screen.getByLabelText("Corpus Name"), "research");
    await user.click(screen.getByRole("button", { name: /upload & ingest/i }));

    expect(await screen.findByText(/Run #7 completed/i)).toBeInTheDocument();
    expect(screen.getByText(/paper\.pdf/i)).toBeInTheDocument();

    // Error preserves corpus input on 400
    server.use(
      http.post("/api/v1/ingest/upload", () =>
        HttpResponse.json({ detail: "Unsupported media type" }, { status: 400 }),
      ),
    );
    await user.upload(fileInput, file);
    await user.click(screen.getByRole("button", { name: /upload & ingest/i }));

    expect(await screen.findByText("Unsupported media type")).toBeInTheDocument();
    expect(screen.getByLabelText("Corpus Name")).toHaveValue("research");
  });

  it("submits server directory ingest and displays 503 error without clearing path", async () => {
    const user = userEvent.setup();
    renderWithProviders(<DirectoryIngestForm />);

    const pathInput = screen.getByLabelText("Directory Path");
    await user.type(pathInput, "/data/papers");
    await user.click(screen.getByRole("button", { name: /ingest directory/i }));

    expect(await screen.findByText(/Run #7 completed/i)).toBeInTheDocument();

    server.use(
      http.post("/api/v1/ingest/directory", () =>
        HttpResponse.json({ detail: "Docling unavailable" }, { status: 503 }),
      ),
    );
    await user.click(screen.getByRole("button", { name: /ingest directory/i }));
    expect(await screen.findByText("Docling unavailable")).toBeInTheDocument();
    expect(pathInput).toHaveValue("/data/papers");
  });

  it("paginates documents, safely inspects chunks in modal, links to /chunks, and confirms deletion", async () => {
    const user = userEvent.setup();
    let deletedDocId = "";
    server.use(
      http.get("/api/v1/documents/doc-1/chunks", () =>
        HttpResponse.json({
          document: sampleDocumentsAlpha[0],
          chunks: [
            {
              ...sampleChunksDoc1[0],
              text: "Untrusted text <script>window.__xss=1</script> end.",
            },
          ],
        }),
      ),
      http.delete("/api/v1/documents/:docId", ({ params }) => {
        deletedDocId = String(params.docId);
        return HttpResponse.json({
          doc_id: deletedDocId,
          source_path: "attention.pdf",
          status: "removed",
        });
      }),
    );

    renderWithProviders(<DocumentInventory limit={1} />);

    expect(await screen.findByText("attention.pdf")).toBeInTheDocument();
    expect(screen.getByText("Showing 1–1 of 2")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /chunks page/i })).toHaveAttribute(
      "href",
      "/chunks?doc_id=doc-1",
    );

    // Pagination Next
    await user.click(screen.getByRole("button", { name: "Next" }));
    expect(await screen.findByText("notes.md")).toBeInTheDocument();
    expect(screen.getByText("Showing 2–2 of 2")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Previous" }));
    expect(await screen.findByText("attention.pdf")).toBeInTheDocument();

    // Inspect Chunks modal + XSS safety check
    await user.click(screen.getByRole("button", { name: /inspect chunks/i }));
    const chunkText = await screen.findByText(/<script>window\.__xss=1<\/script>/);
    expect(chunkText).toBeInTheDocument();
    expect(document.querySelector("script")).toBeNull();
    await user.click(screen.getByRole("button", { name: /close dialog/i }));

    // Delete confirmation flow
    await user.click(screen.getByRole("button", { name: /^delete$/i }));
    expect(screen.getByText(/Confirm Document Deletion/i)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /confirm delete/i }));

    await waitFor(() => {
      expect(deletedDocId).toBe("doc-1");
    });
  });

  it("renders unconfigured and disconnected Google Drive OAuth states and starts auth", async () => {
    const user = userEvent.setup();
    server.use(
      http.get("/api/v1/connectors/gdrive/auth/status", () =>
        HttpResponse.json(sampleGDriveStatusUnconfigured),
      ),
    );

    const { unmount } = renderWithProviders(<GoogleDriveIngestCard />);
    expect(
      await screen.findByText(/Google Drive OAuth is not configured/i),
    ).toBeInTheDocument();
    unmount();

    server.use(
      http.get("/api/v1/connectors/gdrive/auth/status", () =>
        HttpResponse.json(sampleGDriveStatusDisconnected),
      ),
    );
    const navigatedUrls: string[] = [];
    renderWithProviders(
      <GoogleDriveIngestCard
        onNavigate={(url) => {
          navigatedUrls.push(url);
        }}
      />,
    );

    const connectBtn = await screen.findByRole("button", {
      name: /connect google drive/i,
    });
    await user.click(connectBtn);

    await waitFor(() => {
      expect(navigatedUrls).toEqual([
        "https://accounts.google.com/o/oauth2/v2/auth?state=test-state",
      ]);
    });
  });

  it("browses Google Drive folders, ingests selected folder, preserves input on 503, and disconnects", async () => {
    const user = userEvent.setup();
    let disconnected = false;
    server.use(
      http.get("/api/v1/connectors/gdrive/auth/status", () =>
        HttpResponse.json(
          disconnected
            ? sampleGDriveStatusDisconnected
            : {
                configured: true,
                connected: true,
                account_email: "operator@example.com",
                account_name: "Operator",
                redirect_uri:
                  "http://localhost:3000/api/v1/connectors/gdrive/auth/callback",
                scopes: ["https://www.googleapis.com/auth/drive.readonly"],
              },
        ),
      ),
      http.post("/api/v1/connectors/gdrive/auth/disconnect", () => {
        disconnected = true;
        return HttpResponse.json({ disconnected: true });
      }),
    );

    renderWithProviders(<GoogleDriveIngestCard />);

    expect(await screen.findByText("operator@example.com")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /browse folders/i }));
    expect(await screen.findByText("Research Papers")).toBeInTheDocument();

    const selectButtons = screen.getAllByRole("button", { name: /^select$/i });
    await user.click(selectButtons[0]);

    const folderInput = screen.getByLabelText(
      /Google Drive Folder ID or URL/i,
    );
    expect(folderInput).toHaveValue("gdrive_folder_12345");

    await user.click(
      screen.getByRole("button", { name: /ingest drive folder/i }),
    );
    expect(await screen.findByText(/Run #9 completed/i)).toBeInTheDocument();
    expect(screen.getByText(/Design Spec\.docx/i)).toBeInTheDocument();

    server.use(
      http.post("/api/v1/ingest/gdrive", () =>
        HttpResponse.json({ detail: "Drive API unavailable" }, { status: 503 }),
      ),
    );
    await user.click(
      screen.getByRole("button", { name: /ingest drive folder/i }),
    );
    expect(
      await screen.findByText("Drive API unavailable"),
    ).toBeInTheDocument();
    expect(folderInput).toHaveValue("gdrive_folder_12345");

    await user.click(screen.getByRole("button", { name: /disconnect/i }));
    expect(
      await screen.findByRole("button", { name: /connect google drive/i }),
    ).toBeInTheDocument();
  });
});
