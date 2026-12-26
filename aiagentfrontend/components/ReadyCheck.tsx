"use client";
// Looks at every connected account before a post is sent, approved or posted: what goes out there, or what stops it.
import { useEffect, useState } from "react";
import { CheckCircle2, TriangleAlert } from "lucide-react";
import { api } from "@/lib/api";

type Check = { platform: string; account: string; ok: boolean; text: string };
const NAMES: Record<string, string> = { instagram: "Instagram", facebook: "Facebook", youtube: "YouTube", linkedin: "LinkedIn", x: "X (Twitter)", tiktok: "TikTok" };

/** again: give it another value (for example the chosen pictures) to look once more. */
export function ReadyCheck({ jobId, again = "" }: { jobId: number; again?: string }) {
  const [list, setList] = useState<Check[] | null>(null);
  useEffect(() => {
    let on = true;
    const t = setTimeout(() => api<{ checks: Check[] }>(`/jobs/${jobId}/checks`).then((r) => { if (on) setList(r.checks); }).catch(() => { if (on) setList([]); }), 300);
    return () => { on = false; clearTimeout(t); };
  }, [jobId, again]);
  if (!list?.length) return null;
  const bad = list.filter((c) => !c.ok).length;
  return (
    <div className="mt-3 rounded-xl border border-violet-400/25 bg-white/5 p-3 text-sm">
      <h4 className="mb-2 font-semibold">{bad ? `Check before posting: ${bad} to fix` : "Everything is ready to post"}</h4>
      <ul className="space-y-1.5">
        {list.map((c, i) => (
          <li key={i} className="flex items-start gap-2">
            {c.ok ? <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-300" /> : <TriangleAlert className="mt-0.5 h-4 w-4 shrink-0 text-amber-300" />}
            <span>{c.platform && <b>{NAMES[c.platform] ?? c.platform} {c.account}: </b>}{c.text}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}
