"use client";
import { useEffect, type ReactNode } from "react";
import { createPortal } from "react-dom";

export function ApprovalPrompt({ open, busy, ready, children, onOk, onCancel }: {
  open: boolean; busy: boolean; ready: boolean; children?: ReactNode; onOk: () => void; onCancel: () => void;
}) {
  useEffect(() => {
    if (!open) return;
    const key = (e: KeyboardEvent) => { if (e.key === "Escape" && !busy) onCancel(); };
    document.addEventListener("keydown", key);
    return () => document.removeEventListener("keydown", key);
  }, [open, busy, onCancel]);

  if (!open) return null;
  return createPortal(
    <div className="sf-bg fixed inset-0 z-[100] grid place-items-center p-4" style={{ background: "rgba(0,0,0,0.70)" }}>
      <div role="alertdialog" aria-modal="true" aria-label="Send for approval"
        className="sf-panel max-h-[92vh] w-full max-w-lg overflow-y-auto p-6 text-center text-white">
        <h2 className="text-lg font-bold">It&apos;s going to approval for admin</h2>
        <p className="mt-2 text-sm text-violet-200/80">The admin will review it. Nothing is posted until they approve.</p>
        <div className="mt-4">{children}</div>
        <div className="mt-5 flex justify-center gap-3">
          <button type="button" onClick={onOk} disabled={busy || !ready} className="sf-btn px-8 py-2 text-sm">{busy ? "Sending…" : ready ? "OK" : "Choose the type first"}</button>
          <button type="button" onClick={onCancel} disabled={busy}
            className="rounded-xl border border-violet-400/40 px-6 py-2 text-sm hover:bg-white/10 disabled:opacity-50">Cancel</button>
        </div>
      </div>
    </div>,
    document.body,
  );
}