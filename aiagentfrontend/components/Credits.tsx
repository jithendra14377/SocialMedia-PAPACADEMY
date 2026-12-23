"use client";
// Today's credits: how many posts, images and videos are left. They start again at midnight, India time.
import { useCallback, useEffect, useState } from "react";
import { api } from "@/lib/api";

export type Credit = { kind: string; label: string; used: number; limit: number };

export function useCredits() {
  const [items, setItems] = useState<Credit[]>([]);
  const reload = useCallback(() => { api<{ items: Credit[] }>("/me/credits").then((r) => setItems(r.items)).catch(() => {}); }, []);
  useEffect(() => { reload(); }, [reload]);
  return { items, reload };
}

export function Credits({ items }: { items: Credit[] }) {
  if (!items.length) return null;
  return (
    <div className="flex flex-wrap gap-2 text-xs" aria-label="Today's credits">
      {items.map((c) => {
        const none = c.limit >= 0 && c.used >= c.limit;
        return (
          <span key={c.kind} title="Used today. Starts again at midnight (India time)."
            className={`rounded-full border px-3 py-1 ${none ? "border-red-400/50 bg-red-500/10 text-red-300" : "border-violet-400/30 bg-white/5"}`}>
            {c.label}: <b>{c.used}</b>{c.limit < 0 ? "" : ` of ${c.limit}`}
          </span>
        );
      })}
    </div>
  );
}
