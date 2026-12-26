"use client";
// Three free times that are good for this kind of business. One click fills in the date and the time.
import { useEffect, useState } from "react";
import { Clock } from "lucide-react";
import { api } from "@/lib/api";

export function GoodTimes({ jobId = 0, day = "", onPick }: { jobId?: number; day?: string; onPick: (at: Date) => void }) {
  const [times, setTimes] = useState<string[]>([]);
  useEffect(() => {
    let on = true;
    const qs = new URLSearchParams({ job_id: String(jobId), ...(day ? { day } : {}) });
    api<{ times: string[] }>(`/good-times?${qs}`).then((r) => { if (on) setTimes(r.times); }).catch(() => {});
    return () => { on = false; };
  }, [jobId, day]);
  if (!times.length) return null;
  return (
    <div className="mt-3 flex flex-wrap items-center gap-2 text-xs">
      <span className="flex items-center gap-1 text-violet-200/80"><Clock className="h-3.5 w-3.5" /> Good free times:</span>
      {times.map((t) => (
        <button key={t} type="button" onClick={() => onPick(new Date(t))} className="rounded-lg border border-cyan-400/40 bg-cyan-400/10 px-2.5 py-1.5 text-cyan-200 hover:bg-cyan-400/20">
          {new Date(t).toLocaleString("en-GB", { weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })}
        </button>
      ))}
    </div>
  );
}
