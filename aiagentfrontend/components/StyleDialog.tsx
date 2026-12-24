"use client";
// "Make in this style": the agent watches ONE famous post, shows how it is made next to our own plan, and makes a new post in that way.
// Backend: aiagentbackend/viral_style.py and POST /api/viral/{job}/style, /restyle.
import { useEffect, useRef, useState } from "react";
import { Clapperboard, Eye, Loader2, Sparkles } from "lucide-react";
import { api } from "@/lib/api";
import { isPostType, type PostType } from "@/lib/postTypes";
import { VOICES } from "./ContentExtras";
import { Dialog } from "./Dialog";
import { PostTypePicker } from "./PostTypePicker";
import { ViralPlayer, playerUrl, type FamousPost } from "./ViralPlayer";

type Shot = { seconds: number; view: string; camera: string; job: string };
export type Style = {
  status?: "running" | "ready" | "failed"; error?: string; kind?: string; seconds?: number;
  recipe?: Record<string, string | number | boolean | Shot[]> & { shots: Shot[]; watched: boolean; cut_every: number; summary: string };
  ours?: { idea: string; opening: string; sound: string; words: string; shots: string[] };
};
const LENGTHS = [8, 10, 15, 20, 30];
const ROWS: [string, string][] = [["first_second", "First second"], ["camera", "Camera"], ["light", "Light"], ["colours", "Colours"], ["contrast", "Contrast"], ["energy", "Energy"], ["words_on_screen", "Words on screen"], ["music", "Music"], ["effects", "Sounds"], ["ending", "Ending"], ["why_shared", "Why people share it"], ["caption_style", "Caption"], ["search_words", "Search words"]];
const VIDEO: PostType[] = ["reel", "short", "video"];

export function StyleDialog({ jobId, idea, style, onStyles, onClose, onMade }: {
  jobId: number; idea: { id: string; title: string; posts: FamousPost[] }; style: Style;
  onStyles: (s: Record<string, Style>) => void; onClose: () => void; onMade: (id: number) => void;
}) {
  const [picked, setPicked] = useState<PostType | "">("");
  const [length, setLength] = useState(0);
  const [voice, setVoice] = useState("");
  const [words, setWords] = useState(true);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const asked = useRef(false);
  const ready = style.status === "ready";
  const type: PostType | "" = picked || (isPostType(style.kind) ? style.kind : "");
  const seconds = length || LENGTHS.reduce((a, b) => (Math.abs(b - (style.seconds || 10)) < Math.abs(a - (style.seconds || 10)) && b <= 15 ? b : a), 10);
  const isVideo = !!type && VIDEO.includes(type);
  const post = idea.posts.find((p) => playerUrl(p)) ?? idea.posts[0];

  async function watch() {
    setErr("");
    try {
      await api(`/viral/${jobId}/style`, { method: "POST", body: JSON.stringify({ id: idea.id }) });
      onStyles({ [idea.id]: { status: "running" } });
    } catch (e) { setErr((e as Error).message); }
  }
  // The agent starts to watch as soon as the window opens
  useEffect(() => {
    if (asked.current || style.status === "ready" || style.status === "running") return;
    asked.current = true;
    api(`/viral/${jobId}/style`, { method: "POST", body: JSON.stringify({ id: idea.id }) })
      .then(() => onStyles({ [idea.id]: { status: "running" } })).catch((e) => setErr((e as Error).message));
  }, [idea.id, jobId, onStyles, style.status]);
  useEffect(() => {
    if (style.status !== "running") return;
    const t = setInterval(() => {
      api<{ styles?: Record<string, Style> }>(`/viral/${jobId}`).then((r) => { if (r.styles?.[idea.id]?.status !== "running") onStyles(r.styles ?? {}); }).catch(() => {});
    }, 2000);
    return () => clearInterval(t);
  }, [idea.id, jobId, onStyles, style.status]);

  async function make() {
    if (!type) return;
    setBusy(true); setErr("");
    try {
      const { id } = await api<{ id: number }>(`/viral/${jobId}/restyle`, { method: "POST",
        body: JSON.stringify({ id: idea.id, post_format: type, seconds, voice_lang: isVideo && voice !== "none" ? voice : "", captions: words }) });
      onMade(id);
    } catch (e) { setErr((e as Error).message); setBusy(false); }
  }

  const r = style.recipe, o = style.ours;
  const missing = !type ? "Choose the type first" : isVideo && !voice ? "Choose the voice first" : "";
  return (
    <Dialog title="Make in this style" onClose={onClose} wide>
      <div className="grid gap-4 md:grid-cols-[15rem_1fr]">
        <div>
          {post && <ViralPlayer post={post} />}
          <p className="mt-1 text-xs text-violet-200/70">{idea.title}</p>
        </div>
        <div className="min-w-0 text-sm">
          {(style.status === "running" || (!style.status && !err)) && (
            <p className="flex items-center gap-3 py-6"><Loader2 className="h-5 w-5 shrink-0 animate-spin" /> The agent is watching this post to see how it is filmed. This takes about a minute. You can choose the settings below in the meantime.</p>
          )}
          {style.status === "failed" && <p className="py-3 text-red-300">{style.error} <button type="button" onClick={watch} className="underline">Try again</button></p>}
          {ready && r && o && (
            <div className="space-y-3">
              <p className="flex items-start gap-2"><Eye className="mt-0.5 h-4 w-4 shrink-0 text-cyan-200" /><span><b>Their way:</b> {r.summary}{!r.watched && <span className="block text-xs text-amber-200">This post could not be watched, so its style is a guess from the title and the numbers.</span>}</span></p>
              <p className="flex items-start gap-2"><Sparkles className="mt-0.5 h-4 w-4 shrink-0 text-emerald-200" /><span><b>Our post:</b> {o.idea}</span></p>
              <details className="rounded-lg bg-white/5 p-3 text-xs">
                <summary className="cursor-pointer font-semibold">See how it is made, shot by shot</summary>
                <div className="mt-2 grid gap-4 sm:grid-cols-2">
                  <div>
                    <b>What they do</b>{r.cut_every > 0 && <p className="mt-1">A new view about every {r.cut_every} seconds.</p>}
                    <ul className="mt-1 list-disc space-y-1 pl-4">{ROWS.filter(([k]) => r[k]).map(([k, l]) => <li key={k}><b>{l}:</b> {String(r[k])}</li>)}</ul>
                  </div>
                  <div>
                    <b>What we film</b>
                    <ol className="mt-1 list-decimal space-y-1 pl-4">{o.shots.map((x) => <li key={x}>{x}</li>)}</ol>
                    {o.sound && <p className="mt-2"><b>Sound:</b> {o.sound}</p>}
                  </div>
                </div>
              </details>
            </div>
          )}
        </div>
      </div>
      <div className="mt-4 space-y-3 border-t border-violet-400/20 pt-4 text-sm">
        <PostTypePicker value={type} onChange={setPicked} only={["reel", "short", "video", "image", "carousel"]} disabled={busy} />
        {isVideo && (
          <div className="flex flex-wrap items-end gap-3">
            <label className="text-xs text-violet-200/80">Length
              <select value={seconds} onChange={(e) => setLength(Number(e.target.value))} className="sf-input mt-1 block h-10 px-2">{LENGTHS.map((n) => <option key={n} value={n}>{n} seconds</option>)}</select>
            </label>
            <label className="text-xs text-violet-200/80">Voice language *
              <select value={voice} onChange={(e) => setVoice(e.target.value)} className="sf-input mt-1 block h-10 px-2">
                <option value="">Choose…</option>{Object.entries(VOICES).map(([l, k]) => <option key={k} value={k}>{l}</option>)}<option value="none">No voice, only music and sound</option>
              </select>
            </label>
            <label className="flex h-10 items-center gap-2"><input type="checkbox" checked={words} onChange={(e) => setWords(e.target.checked)} className="h-4 w-4 accent-cyan-400" /> Words on screen</label>
          </div>
        )}
        {err && <p role="alert" className="rounded-lg bg-red-500/15 px-3 py-2 text-red-300">{err}</p>}
        <button type="button" onClick={make} disabled={busy || !ready || !!missing} className="sf-btn flex items-center gap-2 px-5 py-2.5 text-sm">
          {busy || style.status === "running" ? <Loader2 className="h-4 w-4 animate-spin" /> : <Clapperboard className="h-4 w-4" />}
          {busy ? "Starting…" : missing || (style.status === "running" ? "Watching the post…" : "Make my post in this style")}
        </button>
        <p className="text-xs text-violet-200/60">The way of filming is used, with your own subject. Their video, words, music and people are never copied. It makes a new post and uses today&apos;s credits.</p>
      </div>
    </Dialog>
  );
}
