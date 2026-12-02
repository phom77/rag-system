"use client";

import { useQueryClient } from "@tanstack/react-query";
import {
  ChevronRight,
  Cloud,
  Folder,
  FolderOpen,
  Link2Off,
  Search,
} from "lucide-react";
import { type FormEvent, useEffect, useState } from "react";
import { toast } from "sonner";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Dialog, DialogContent } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import {
  useDisconnectGDriveMutation,
  useIngestGDriveMutation,
  useStartGDriveAuthMutation,
} from "@/lib/api/mutations";
import {
  queryKeys,
  useGDriveAuthStatusQuery,
  useGDriveFoldersQuery,
} from "@/lib/api/queries";
import type { GoogleDriveFolderItem, IngestResponse } from "@/lib/api/types";
import { IngestOutcomeSummary } from "./ingest-outcome-summary";

interface FolderCrumb {
  id: string;
  name: string;
}

const ROOT_CRUMB: FolderCrumb = { id: "root", name: "My Drive" };

export function GoogleDriveIngestCard({
  onNavigate,
}: {
  onNavigate?: (url: string) => void;
}) {
  const queryClient = useQueryClient();
  const [folderInput, setFolderInput] = useState("");
  const [selectedFolderName, setSelectedFolderName] = useState<string | null>(
    null,
  );
  const [noEmbed, setNoEmbed] = useState(false);
  const [doclingOcr, setDoclingOcr] = useState(false);
  const [includeImages, setIncludeImages] = useState(false);
  const [validationError, setValidationError] = useState<string | null>(null);
  const [authBanner, setAuthBanner] = useState<{
    variant: "success" | "destructive";
    message: string;
  } | null>(null);
  const [lastResult, setLastResult] = useState<IngestResponse | null>(null);

  const [browserOpen, setBrowserOpen] = useState(false);
  const [browseStack, setBrowseStack] = useState<FolderCrumb[]>([ROOT_CRUMB]);
  const [searchDraft, setSearchDraft] = useState("");
  const [activeSearch, setActiveSearch] = useState("");
  const [pageToken, setPageToken] = useState<string | null>(null);

  const authStatusQuery = useGDriveAuthStatusQuery();
  const startAuthMutation = useStartGDriveAuthMutation();
  const disconnectMutation = useDisconnectGDriveMutation();
  const ingestMutation = useIngestGDriveMutation();

  const currentCrumb = browseStack[browseStack.length - 1] ?? ROOT_CRUMB;
  const foldersQuery = useGDriveFoldersQuery(
    {
      parent_id: activeSearch ? null : currentCrumb.id,
      query: activeSearch || null,
      page_token: pageToken,
    },
    { enabled: browserOpen && Boolean(authStatusQuery.data?.connected) },
  );

  useEffect(() => {
    if (typeof window === "undefined") return;
    const url = new URL(window.location.href);
    const authState = url.searchParams.get("gdrive_auth");
    if (!authState) return;

    if (authState === "connected") {
      setAuthBanner({
        variant: "success",
        message: "Google Drive connected successfully.",
      });
      toast.success("Google Drive connected");
      void queryClient.invalidateQueries({
        queryKey: queryKeys.gdriveAuthStatus,
      });
    } else if (authState === "error") {
      const reason = url.searchParams.get("reason") || "oauth_failed";
      setAuthBanner({
        variant: "destructive",
        message: `Google Drive authorization failed (${reason}).`,
      });
    }

    url.searchParams.delete("gdrive_auth");
    url.searchParams.delete("reason");
    const nextUrl = `${url.pathname}${url.search}${url.hash}`;
    window.history.replaceState({}, "", nextUrl);
  }, [queryClient]);

  const handleConnect = async () => {
    setAuthBanner(null);
    try {
      const res = await startAuthMutation.mutateAsync();
      if (onNavigate) {
        onNavigate(res.auth_url);
      } else {
        window.location.assign(res.auth_url);
      }
    } catch {
      // Error surfaced via startAuthMutation.error
    }
  };

  const handleDisconnect = async () => {
    setAuthBanner(null);
    try {
      await disconnectMutation.mutateAsync();
      setLastResult(null);
      toast.success("Disconnected Google Drive");
    } catch {
      // Error surfaced via disconnectMutation.error
    }
  };

  const handleSelectFolder = (folder: GoogleDriveFolderItem) => {
    setFolderInput(folder.id);
    setSelectedFolderName(folder.name);
    setValidationError(null);
    setBrowserOpen(false);
  };

  const handleOpenBrowser = () => {
    setBrowseStack([ROOT_CRUMB]);
    setSearchDraft("");
    setActiveSearch("");
    setPageToken(null);
    setBrowserOpen(true);
  };

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    setValidationError(null);
    const trimmed = folderInput.trim();
    if (!trimmed) {
      setValidationError("Enter a Google Drive folder ID or Drive folder URL.");
      return;
    }

    try {
      const result = await ingestMutation.mutateAsync({
        folder_id: trimmed,
        no_embed: noEmbed,
        docling_ocr: doclingOcr ? true : null,
        include_images: includeImages ? true : null,
      });
      setLastResult(result);
      toast.success(
        `Ingested ${result.total_passages} passages from ${result.root}`,
      );
    } catch {
      // Error surfaced via ingestMutation.error
    }
  };

  const status = authStatusQuery.data;
  const folders = foldersQuery.data?.items ?? [];

  return (
    <Card>
      <CardHeader className="flex flex-wrap items-center justify-between gap-2">
        <CardTitle className="flex items-center gap-2">
          <Cloud className="h-4 w-4 text-blue-700" aria-hidden="true" />
          <span>Ingest Google Drive Folder</span>
        </CardTitle>
        {status?.configured ? (
          <Badge variant={status.connected ? "success" : "default"}>
            {status.connected ? "Connected" : "Disconnected"}
          </Badge>
        ) : null}
      </CardHeader>

      <CardContent className="space-y-4">
        {authBanner ? (
          <Alert variant={authBanner.variant} role="alert">
            {authBanner.message}
          </Alert>
        ) : null}

        {authStatusQuery.isLoading ? (
          <p role="status" className="text-sm text-slate-600">
            Checking Google Drive connection…
          </p>
        ) : authStatusQuery.isError ? (
          <Alert variant="destructive" role="alert">
            Failed to check Google Drive status:{" "}
            {authStatusQuery.error instanceof Error
              ? authStatusQuery.error.message
              : "Unknown error"}
          </Alert>
        ) : !status?.configured ? (
          <Alert variant="info">
            Google Drive OAuth is not configured on the backend. Set{" "}
            <code className="font-mono text-xs">GOOGLE_OAUTH_CLIENT_ID</code>{" "}
            and{" "}
            <code className="font-mono text-xs">
              GOOGLE_OAUTH_CLIENT_SECRET
            </code>{" "}
            in <code className="font-mono text-xs">.env</code> and restart{" "}
            <code className="font-mono text-xs">rag serve</code>.
          </Alert>
        ) : !status.connected ? (
          <div className="space-y-3">
            <p className="text-sm text-slate-600">
              Authorize read-only access to recursively ingest files and Google
              Docs/Sheets/Slides from a Drive folder.
            </p>
            {startAuthMutation.isError ? (
              <Alert variant="destructive" role="alert">
                {startAuthMutation.error instanceof Error
                  ? startAuthMutation.error.message
                  : "Failed to start Google Drive OAuth"}
              </Alert>
            ) : null}
            <Button
              type="button"
              onClick={handleConnect}
              disabled={startAuthMutation.isPending}
              aria-busy={startAuthMutation.isPending}
            >
              {startAuthMutation.isPending
                ? "Starting Google OAuth…"
                : "Connect Google Drive"}
            </Button>
          </div>
        ) : (
          <div className="space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-xs">
              <div className="text-slate-700">
                Signed in as{" "}
                <span className="font-medium text-slate-900">
                  {status.account_email ??
                    status.account_name ??
                    "Google Drive User"}
                </span>
              </div>
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={handleDisconnect}
                disabled={disconnectMutation.isPending}
                aria-busy={disconnectMutation.isPending}
              >
                <Link2Off className="h-3.5 w-3.5" aria-hidden="true" />
                <span>
                  {disconnectMutation.isPending ? "Disconnecting…" : "Disconnect"}
                </span>
              </Button>
            </div>

            {disconnectMutation.isError ? (
              <Alert variant="destructive" role="alert">
                {disconnectMutation.error instanceof Error
                  ? disconnectMutation.error.message
                  : "Failed to disconnect Google Drive"}
              </Alert>
            ) : null}

            <form onSubmit={handleSubmit} className="space-y-4">
              <div>
                <label
                  htmlFor="gdrive-folder-input"
                  className="mb-1 block text-xs font-medium text-slate-700"
                >
                  Google Drive Folder ID or URL
                </label>
                <div className="flex gap-2">
                  <Input
                    id="gdrive-folder-input"
                    value={folderInput}
                    onChange={(event) => {
                      setFolderInput(event.target.value);
                      setSelectedFolderName(null);
                    }}
                    placeholder="1AbCdEf... or https://drive.google.com/drive/folders/..."
                  />
                  <Button
                    type="button"
                    variant="outline"
                    onClick={handleOpenBrowser}
                  >
                    <FolderOpen className="h-4 w-4" aria-hidden="true" />
                    <span>Browse Folders</span>
                  </Button>
                </div>
                {selectedFolderName ? (
                  <p className="mt-1 text-xs text-slate-600">
                    Selected folder:{" "}
                    <span className="font-medium text-slate-900">
                      {selectedFolderName}
                    </span>
                  </p>
                ) : null}
              </div>

              <div className="flex flex-wrap gap-4 text-xs text-slate-700">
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
                <label className="inline-flex items-center gap-2">
                  <input
                    type="checkbox"
                    checked={includeImages}
                    onChange={(event) => setIncludeImages(event.target.checked)}
                  />
                  <span>Include images</span>
                </label>
              </div>

              {validationError ? (
                <Alert variant="warning" role="alert">
                  {validationError}
                </Alert>
              ) : null}

              {ingestMutation.isError ? (
                <Alert variant="destructive" role="alert">
                  {ingestMutation.error instanceof Error
                    ? ingestMutation.error.message
                    : "Google Drive ingest failed"}
                </Alert>
              ) : null}

              {lastResult ? <IngestOutcomeSummary result={lastResult} /> : null}

              <Button
                type="submit"
                variant="secondary"
                disabled={ingestMutation.isPending}
                aria-busy={ingestMutation.isPending}
              >
                {ingestMutation.isPending
                  ? "Ingesting Drive Folder…"
                  : "Ingest Drive Folder"}
              </Button>
            </form>
          </div>
        )}
      </CardContent>

      <Dialog open={browserOpen} onOpenChange={setBrowserOpen}>
        <DialogContent
          title="Select Google Drive Folder"
          description="Open a folder to browse subfolders, or select a folder to ingest recursively."
        >
          <div className="space-y-4">
            <div className="flex gap-2">
              <Input
                aria-label="Search Drive folders"
                value={searchDraft}
                onChange={(event) => setSearchDraft(event.target.value)}
                placeholder="Filter folders by name…"
              />
              <Button
                type="button"
                variant="outline"
                onClick={() => {
                  setPageToken(null);
                  setActiveSearch(searchDraft.trim());
                }}
              >
                <Search className="h-4 w-4" aria-hidden="true" />
                <span>Search</span>
              </Button>
              {activeSearch ? (
                <Button
                  type="button"
                  variant="ghost"
                  onClick={() => {
                    setSearchDraft("");
                    setActiveSearch("");
                    setPageToken(null);
                  }}
                >
                  Clear
                </Button>
              ) : null}
            </div>

            {!activeSearch ? (
              <nav
                aria-label="Drive folder breadcrumbs"
                className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-slate-200 bg-slate-50 px-3 py-2 text-xs"
              >
                <div className="flex flex-wrap items-center gap-1">
                  {browseStack.map((crumb, idx) => (
                    <span
                      key={crumb.id}
                      className="inline-flex items-center gap-1"
                    >
                      {idx > 0 ? (
                        <ChevronRight
                          className="h-3.5 w-3.5 text-slate-400"
                          aria-hidden="true"
                        />
                      ) : null}
                      <button
                        type="button"
                        onClick={() => {
                          setPageToken(null);
                          setBrowseStack(browseStack.slice(0, idx + 1));
                        }}
                        className="font-medium text-blue-700 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-600"
                      >
                        {crumb.name}
                      </button>
                    </span>
                  ))}
                </div>
                {currentCrumb.id !== "root" ? (
                  <Button
                    type="button"
                    size="sm"
                    onClick={() =>
                      handleSelectFolder({
                        id: currentCrumb.id,
                        name: currentCrumb.name,
                      })
                    }
                  >
                    Use Current Folder
                  </Button>
                ) : null}
              </nav>
            ) : null}

            {foldersQuery.isLoading ? (
              <p role="status" className="text-sm text-slate-600">
                Loading Drive folders…
              </p>
            ) : foldersQuery.isError ? (
              <Alert variant="destructive" role="alert">
                {foldersQuery.error instanceof Error
                  ? foldersQuery.error.message
                  : "Failed to load Drive folders"}
              </Alert>
            ) : folders.length === 0 ? (
              <p className="text-sm text-slate-600">
                No subfolders found in this location.
              </p>
            ) : (
              <ul className="divide-y divide-slate-100 rounded-lg border border-slate-200">
                {folders.map((folder) => (
                  <li
                    key={folder.id}
                    className="flex items-center justify-between gap-3 px-3 py-2.5 hover:bg-slate-50"
                  >
                    <button
                      type="button"
                      onClick={() => {
                        setActiveSearch("");
                        setSearchDraft("");
                        setPageToken(null);
                        setBrowseStack((prev) => [
                          ...prev,
                          { id: folder.id, name: folder.name },
                        ]);
                      }}
                      className="flex min-w-0 flex-1 items-center gap-2 text-left text-sm font-medium text-slate-800 hover:text-blue-700 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-600"
                    >
                      <Folder
                        className="h-4 w-4 shrink-0 text-amber-600"
                        aria-hidden="true"
                      />
                      <span className="truncate">{folder.name}</span>
                    </button>
                    <Button
                      type="button"
                      size="sm"
                      variant="outline"
                      onClick={() => handleSelectFolder(folder)}
                    >
                      Select
                    </Button>
                  </li>
                ))}
              </ul>
            )}

            {foldersQuery.data?.next_page_token ? (
              <div className="flex justify-end">
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  onClick={() =>
                    setPageToken(foldersQuery.data?.next_page_token ?? null)
                  }
                >
                  Next Page
                </Button>
              </div>
            ) : null}
          </div>
        </DialogContent>
      </Dialog>
    </Card>
  );
}
