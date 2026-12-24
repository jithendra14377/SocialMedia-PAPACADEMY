"use client";
import { useEffect } from "react";
import { RefreshCw, TriangleAlert } from "lucide-react";

/** Shown in place of a page that could not be drawn. The rest of the portal keeps working. */
export function PageError({ error, reset }: { error: Error & { digest?: string }; reset: () => void }) {
  useEffect(() => { console.error(error); }, [error]);
  return (
    <div role="alert" className="sf-panel grid min-h-80 place-items-center p-8 text-center">
      <div>
        <TriangleAlert className="mx-auto h-12 w-12 text-amber-300" />
        <h1 className="mt-3 text-2xl font-bold">This page could not open</h1>
        <p className="mt-2 text-sm text-violet-200/70">Your work is saved. Try again, or open another tab from the menu.</p>
        <button type="button" onClick={reset} className="sf-btn mt-5 inline-flex items-center gap-2 px-5 py-2.5 text-sm"><RefreshCw className="h-4 w-4" /> Try again</button>
      </div>
    </div>
  );
}
