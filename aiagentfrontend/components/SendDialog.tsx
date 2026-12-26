"use client";
// Send a finished post to the admin: the user sees everything that was made, clicks what to post, then sends.
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { isPostType, type PostType } from "@/lib/postTypes";
import { Dialog } from "./Dialog";
import { MediaChooser, chosenAssets, type Asset } from "./MediaChooser";
import { ReadyCheck } from "./ReadyCheck";
import { SendAs, readyType } from "./SendAs";

export function SendDialog({ jobId, onClose, onSent }: { jobId: number; onClose: () => void; onSent: () => void }) {
  const [job, setJob] = useState<{ seo_title: string | null; description: string | null; assets: Asset[]; selected_asset_ids: number[]; post_format: string | null } | null>(null);
  const [ids, setIds] = useState<number[]>([]);
  const [type, setType] = useState<PostType | "">("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  useEffect(() => {
    api<NonNullable<typeof job>>(`/jobs/${jobId}`).then((j) => { setJob(j); setIds(j.selected_asset_ids); if (isPostType(j.post_format)) setType(j.post_format); }).catch((e) => setErr((e as Error).message));
  }, [jobId]);
  const chosen = job ? chosenAssets(job.assets, ids) : [];
  const picked = !!job && (!job.assets.length || chosen.length > 0);
  const as = readyType(chosen, type);
  async function choose(next: number[]) {
    const before = ids;
    setIds(next); setErr("");
    try { await api(`/jobs/${jobId}/selection`, { method: "PUT", body: JSON.stringify({ asset_ids: next }) }); }
    catch (e) { setIds(before); setErr((e as Error).message); }
  }
  async function reload() {
    const j = await api<NonNullable<typeof job>>(`/jobs/${jobId}`);
    setJob(j); setIds(j.selected_asset_ids);
  }
  async function send() {
    if (!job) return;
    setBusy(true); setErr("");
    try {
      await api(`/jobs/${jobId}/submit`, { method: "POST", body: JSON.stringify({ post_format: as }) });
      onSent();
    } catch (e) { setErr((e as Error).message); }
    finally { setBusy(false); }
  }
  return (
    <Dialog title="Send for approval" wide onClose={onClose}>
      {!job && !err && <p className="py-8 text-center text-sm text-violet-200/70">Loading…</p>}
      {job && (
        <>
          <h3 className="mb-2 font-semibold">{job.seo_title ?? "Untitled"}</h3>
          <MediaChooser assets={job.assets} selected={ids} locked={false} busy={busy} onChange={choose} />
          <div className="mt-3"><SendAs jobId={jobId} chosen={chosen} value={type} onChange={setType} onReel={reload} /></div>
          <ReadyCheck jobId={jobId} again={`${ids.join()}|${busy}`} />
          <p className="mt-3 whitespace-pre-wrap text-sm text-violet-100/85">{job.description}</p>
        </>
      )}
      {err && <p role="alert" className="mt-3 rounded-lg bg-red-500/15 px-3 py-2 text-sm text-red-300">{err}</p>}
      <p className="mt-3 text-xs text-violet-200/70">The admin sees exactly what you selected. Nothing is posted until the admin approves.</p>
      <div className="mt-4 flex justify-end gap-2">
        <button type="button" onClick={onClose} className="rounded-xl border border-violet-400/40 px-4 py-2 text-sm hover:bg-white/10">Cancel</button>
        <button type="button" onClick={send} disabled={busy || !picked || !as} className="sf-btn px-5 py-2 text-sm">{busy ? "Sending…" : job && !picked ? "Select what to post first" : job && !as ? "Choose the type first" : "Send for approval"}</button>
      </div>
    </Dialog>
  );
}
