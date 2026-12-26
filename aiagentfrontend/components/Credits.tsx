"use client";
// Credits: how many posts, images and videos are left today, this week and this month. A day starts at midnight, India time.
import { useCallback, useEffect, useState } from "react";
import { api } from "@/lib/api";

type Part = { used: number; limit: number };
export type Credit = Part & { kind: string; label: string; week: Part; month: Part };
const part = (p: Part) => (p.limit < 0 ? `${p.used}, no limit` : `${p.used} of ${p.limit}`);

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
        // the period that has the least left is shown, so nobody is surprised by a full week
        const parts = [["today", c], ["this week", c.week], ["this month", c.month]] as const;
        const left = (p: Part) => (p.limit < 0 ? Infinity : p.limit - p.used);
        const [when, now] = parts.reduce((a, b) => (left(b[1]) < left(a[1]) ? b : a));
        const none = left(now) <= 0;
        return (
          <span key={c.kind} title={`Today: ${part(c)}. This week: ${part(c.week)}. This month: ${part(c.month)}.`}
            className={`rounded-full border px-3 py-1 ${none ? "border-red-400/50 bg-red-500/10 text-red-300" : "border-violet-400/30 bg-white/5"}`}>
            {c.label} {when}: <b>{now.used}</b>{now.limit < 0 ? "" : ` of ${now.limit}`}
          </span>
        );
      })}
    </div>
  );
}
