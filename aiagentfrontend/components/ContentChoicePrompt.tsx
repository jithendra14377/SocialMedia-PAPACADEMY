"use client";
// Shown when the Content tab has finished a post: keep it as normal content, or open Viral Content.
import { useEffect } from "react";
import { createPortal } from "react-dom";
import { FileText, Flame } from "lucide-react";

export function ContentChoicePrompt({ open, onNormal, onViral, onClose }: {
  open: boolean; onNormal: () => void; onViral: () => void; onClose: () => void;
}) {
  useEffect(() => {
    if (!open) return;
    const key = (e: KeyboardEvent) => { if (e.key === "Escape") onClose(); };
    document.addEventListener("keydown", key);
    return () => document.removeEventListener("keydown", key);
  }, [open, onClose]);

  if (!open) return null;
  return createPortal(
    <div className="sf-bg fixed inset-0 z-[100] grid place-items-center p-4" style={{ background: "rgba(0,0,0,0.70)" }}>
      <div role="dialog" aria-modal="true" aria-label="Choose normal or viral content"
        className="sf-panel w-full max-w-md p-6 text-center text-white">
        <h2 className="text-lg font-bold">Your content is ready</h2>
        <p className="mt-2 text-sm text-violet-200/80">Keep it as normal content, or let the viral agent improve it with the top 10 viral ideas for this subject.</p>
        <div className="mt-5 grid gap-3 sm:grid-cols-2">
          <button type="button" onClick={onNormal}
            className="flex flex-col items-center gap-1 rounded-xl border border-violet-400/40 bg-white/5 px-4 py-4 text-sm hover:bg-white/10">
            <FileText className="h-6 w-6 text-purple-300" />
            <span className="font-semibold">Normal content</span>
            <span className="text-[11px] text-violet-200/70">SEO title, description, keywords and hashtags</span>
          </button>
          <button type="button" onClick={onViral}
            className="flex flex-col items-center gap-1 rounded-xl border border-orange-400/50 bg-orange-500/10 px-4 py-4 text-sm hover:bg-orange-500/20">
            <Flame className="h-6 w-6 text-orange-300" />
            <span className="font-semibold">Viral content</span>
            <span className="text-[11px] text-violet-200/70">Top 10 viral ideas, keywords and hashtags</span>
          </button>
        </div>
      </div>
    </div>,
    document.body,
  );
}
