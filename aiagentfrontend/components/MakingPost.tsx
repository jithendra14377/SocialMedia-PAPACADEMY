"use client";
// The running time and the Cancel button while pictures, videos or anything else are being made.
// The time comes from the server, so it is still right after the page was refreshed.
import { useEffect, useState } from "react";
import { Loader2, Timer, X } from "lucide-react";
import { api } from "@/lib/api";

/** 75 -> "1:15", 3700 -> "1:01:40" */
export function clock(seconds: number): string {
  const s = Math.max(0, Math.round(seconds)), h = Math.floor(s / 3600), two = (n: number) => String(n).padStart(2, "0");
  return h ? `${h}:${two(Math.floor((s % 3600) / 60))}:${two(s % 60)}` : `${Math.floor(s / 60)}:${two(s % 60)}`;
}

/** Seconds that go on counting while `running`. base = the seconds the server gave last. */
export function useSeconds(base: number | null | undefined, running: boolean): number {
  const [shown, setShown] = useState(base ?? 0);
  useEffect(() => {
    const at = Date.now(), from = base ?? 0;
    const put = () => setShown(from + (running ? Math.floor((Date.now() - at) / 1000) : 0));
    put();
    if (!running) return;
    const t = setInterval(put, 1000);
    return () => clearInterval(t);
  }, [base, running]);
  return shown;
}

/** " 1:05" next to a word like "Thinking…". Counts from 0 when no base is given. */
export function Ticking({ base = 0, running = true }: { base?: number | null; running?: boolean }) {
  const s = useSeconds(base, running);
  return <span role="timer" className="tabular-nums">{clock(s)}</span>;
}

export function CancelPost({ jobId, onDone, small = false }: { jobId: number; onDone: () => void; small?: boolean }) {
  const [sure, setSure] = useState(false);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  async function cancel() {
    setBusy(true); setErr("");
    try { await api(`/jobs/${jobId}/cancel`, { method: "POST" }); setSure(false); onDone(); }
    catch (e) { if ((e as { status?: number }).status === 409) onDone(); else setErr((e as Error).message); }
    finally { setBusy(false); }
  }
  const size = small ? "px-2.5 py-1 text-xs" : "px-4 py-2 text-sm";
  if (!sure) return (
    <button type="button" onClick={() => setSure(true)} className={`inline-flex items-center gap-1.5 rounded-lg border border-red-400/60 bg-red-500/10 text-red-200 hover:bg-red-500/25 ${size}`}>
      <X className="h-4 w-4" /> Cancel
    </button>
  );
  return (
    <span className="inline-flex flex-wrap items-center gap-2 text-sm">
      Stop making this post?
      <button type="button" onClick={cancel} disabled={busy} className={`rounded-lg bg-red-600 font-semibold text-white hover:bg-red-500 disabled:opacity-60 ${size}`}>{busy ? "Stopping…" : "Yes, stop"}</button>
      <button type="button" onClick={() => setSure(false)} disabled={busy} className={`rounded-lg border border-violet-400/40 hover:bg-white/10 ${size}`}>No, go on</button>
      {err && <span role="alert" className="text-red-300">{err}</span>}
    </span>
  );
}

/** The bar above the progress list of the open post. */
export function MakingBar({ jobId, elapsed, usual, waiting, onDone }: { jobId: number; elapsed: number | null | undefined; usual?: number | null; waiting?: string; onDone: () => void }) {
  return (
    <div className="mb-3 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-cyan-300/40 bg-cyan-400/10 px-4 py-3">
      <div className="flex items-center gap-3">
        <Loader2 className="h-5 w-5 animate-spin text-cyan-300" />
        <div>
          <p className="text-sm">{waiting || "The agent is making your post."} <b className="ml-1 text-xl"><Ticking base={elapsed} /></b></p>
          <p className="text-xs text-violet-200/80">{usual ? `A post like this usually takes about ${clock(usual)}. ` : ""}It is ready or stopped in at most 7 minutes. You can refresh or leave this page, the agent goes on.</p>
        </div>
      </div>
      <CancelPost jobId={jobId} onDone={onDone} />
    </div>
  );
}

/** Other posts that are being made or wait in line, for example from Bulk Create. */
export function OtherPosts({ posts, onOpen, onDone }: { posts: { id: number; title: string; elapsed: number | null; queued: boolean }[]; onOpen: (id: number) => void; onDone: () => void }) {
  if (!posts.length) return null;
  return (
    <section aria-label="Posts being made" className="sf-panel mb-3 space-y-2 p-3 text-sm">
      {posts.map((p) => (
        <div key={p.id} className="flex flex-wrap items-center gap-3">
          <Timer className="h-4 w-4 shrink-0 text-cyan-300" />
          <button type="button" onClick={() => onOpen(p.id)} className="min-w-0 flex-1 truncate text-left underline-offset-2 hover:underline">{p.title}</button>
          <span className="text-cyan-200">{p.queued ? "Waiting" : "Making"} <Ticking base={p.elapsed} /></span>
          <CancelPost jobId={p.id} onDone={onDone} small />
        </div>
      ))}
    </section>
  );
}
