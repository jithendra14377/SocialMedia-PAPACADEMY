/* eslint-disable @next/next/no-img-element */
"use client";
// Super Admin > Admins: the client's own logo. The same file goes into the top right corner of every picture and video (backend: post_logo.py).
import { useEffect, useRef, useState } from "react";
import { ImagePlus, Trash2 } from "lucide-react";
import { api } from "@/lib/api";

const TYPES = ["image/png", "image/jpeg", "image/webp"];

/** Why this file cannot be a logo, or "". */
export function logoProblem(f: File): string {
  if (!TYPES.includes(f.type)) return "Use a PNG, JPG or WEBP picture. PNG with a transparent background looks best.";
  return f.size > 5 * 1024 * 1024 ? "The logo is larger than 5 MB." : "";
}

export async function uploadLogo(owner: "admins" | "businesses", id: number, file: File) {
  const form = new FormData();
  form.append("file", file);
  return api<{ logo: string }>(`/super/${owner}/${id}/logo`, { method: "POST", body: form });
}

/** The box with the logo and its buttons. src: the present logo, "" = none. */
function Box({ src, onPick, onRemove, busy, small, error, name }: { src: string; onPick: (f: File) => void; onRemove: () => void; busy: boolean; small?: boolean; error: string; name: string }) {
  const input = useRef<HTMLInputElement>(null);
  return (
    <div className="min-w-0">
      <div className="flex flex-wrap items-center gap-2">
        {src && <img src={src} alt={`Logo of ${name}`} className={`${small ? "h-9 max-w-24" : "h-14 max-w-40"} rounded-lg border border-violet-400/30 bg-[repeating-conic-gradient(#fff_0_25%,#d7dde6_0_50%)] bg-[length:12px_12px] object-contain p-1`} />}
        <button type="button" disabled={busy} onClick={() => input.current?.click()} className={`flex items-center gap-1.5 rounded-xl border border-dashed border-violet-400/50 hover:bg-white/10 disabled:opacity-50 ${small ? "px-2.5 py-1 text-xs" : "px-3 py-2 text-sm"}`}>
          <ImagePlus className="h-4 w-4" /> {busy ? "Saving…" : src ? "Change logo" : "+ Add logo"}
        </button>
        {src && <button type="button" disabled={busy} aria-label={`Remove the logo of ${name}`} title="Remove the logo" onClick={onRemove} className="rounded p-1.5 text-red-300 hover:bg-red-500/15"><Trash2 className="h-4 w-4" /></button>}
        <input ref={input} type="file" accept={TYPES.join(",")} className="hidden" aria-label={`Logo file for ${name}`}
          onChange={(e) => { const f = e.target.files?.[0]; e.target.value = ""; if (f) onPick(f); }} />
      </div>
      {error && <p role="alert" className="mt-1 text-xs text-red-300">{error}</p>}
    </div>
  );
}

/** In the form for a new admin: the file waits here until the admin exists. */
export function NewLogo({ file, onChange }: { file: File | null; onChange: (f: File | null) => void }) {
  const [src, setSrc] = useState("");
  const [error, setError] = useState("");
  useEffect(() => {
    if (!file) return;
    const url = URL.createObjectURL(file);
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setSrc(url);
    return () => { URL.revokeObjectURL(url); setSrc(""); };
  }, [file]);
  return <Box src={src} name="the new admin" busy={false} error={error} onRemove={() => onChange(null)}
    onPick={(f) => { const p = logoProblem(f); setError(p); if (!p) onChange(f); }} />;
}

/** For an admin or a business that exists: saved at once. logo: its file name from the server, "" = none. */
export function SavedLogo({ owner, id, logo, name, small, onSaved }: { owner: "admins" | "businesses"; id: number; logo: string; name: string; small?: boolean; onSaved: () => void }) {
  const [now, setNow] = useState(logo);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function run(fn: () => Promise<string>) {
    setBusy(true); setError("");
    try { setNow(await fn()); onSaved(); } catch (e) { setError((e as Error).message); } finally { setBusy(false); }
  }
  return <Box src={now ? `/api/super/${owner}/${id}/logo?v=${encodeURIComponent(now)}` : ""} name={name} busy={busy} small={small} error={error}
    onRemove={() => run(async () => { await api(`/super/${owner}/${id}/logo`, { method: "DELETE" }); return ""; })}
    onPick={(f) => { const p = logoProblem(f); if (p) setError(p); else run(async () => (await uploadLogo(owner, id, f)).logo); }} />;
}

export const LOGO_NOTE = "This exact file is placed in the top right corner of every picture, reel, short, video and carousel of this client. Only its size changes, never its colours. "
  + "A user who does not want it in one post writes \"no logo\" in the prompt.";
