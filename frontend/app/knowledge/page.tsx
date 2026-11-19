import { DirectoryIngestForm } from "@/components/knowledge/directory-ingest-form";
import { DocumentInventory } from "@/components/knowledge/document-inventory";
import { UploadDropzone } from "@/components/knowledge/upload-dropzone";

export default function KnowledgePage() {
  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-slate-900">
          Knowledge & Documents
        </h1>
        <p className="mt-1 text-sm text-slate-600">
          Upload documents or ingest local directories, inspect stored chunks,
          and manage active corpus files.
        </p>
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <UploadDropzone />
        <DirectoryIngestForm />
      </div>

      <DocumentInventory />
    </div>
  );
}
