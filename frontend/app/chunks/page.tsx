import { Suspense } from "react";
import { ChunksExplorer } from "@/components/chunks/chunks-explorer";

export default function ChunksPage() {
  return (
    <Suspense
      fallback={
        <div className="rounded-lg border border-slate-200 bg-white p-8 text-center text-sm text-slate-600">
          Loading Chunks Explorer…
        </div>
      }
    >
      <ChunksExplorer />
    </Suspense>
  );
}
