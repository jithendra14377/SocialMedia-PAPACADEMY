"use client";
// "What the agent will make": read from the user's words before anything is made. The user can change every number here,
// and the agent makes exactly what this box shows.
import { useEffect, useRef, useState } from "react";
import { Image as ImageIcon, Minus, Plus, Video } from "lucide-react";
import { api } from "@/lib/api";
import { MusicPicker } from "@/components/MusicPicker";
import type { PostType } from "@/lib/postTypes";

export type Plan = { images: number; video: boolean; seconds: number; aspect: string; sound: boolean; track: string; voice: boolean; voice_lang: string; captions: boolean; style: "scenes" | "single"; edited: boolean };
type Reply = Omit<Plan, "edited" | "track" | "voice_lang"> & { notes: string[]; video_ready: boolean; image_ready: boolean; voice_ready: boolean; voice_langs: { key: string; label: string }[]; max_images: number; max_seconds: number; min_seconds: number };

const SHAPES = [["1:1", "Square"], ["4:5", "Portrait 4:5"], ["9:16", "Vertical 9:16"], ["16:9", "Wide 16:9"]] as const;

export function planText(p: { images: number; video: boolean; seconds: number }) {
  const parts = [];
  if (p.images) parts.push(`${p.images} image${p.images === 1 ? "" : "s"}`);
  if (p.video) parts.push(`one ${p.seconds} second video`);
  return parts.join(" and ") || "nothing yet";
}

/** The voice language is the user's own choice: a video with a voice cannot start without it. */
export const needsVoiceLanguage = (p: Plan | null) => !!p && p.video && p.sound && p.voice && !p.voice_lang;

export function MediaPlan({ prompt, format, contentType, plan, onPlan }: { prompt: string; format: PostType | ""; contentType: string; plan: Plan | null; onPlan: (p: Plan | null) => void }) {
  const [info, setInfo] = useState<Reply | null>(null);
  const track = useRef("");       // the picked music stays when the words change
  const spoken = useRef("");      // and so does the voice language
  const set = useRef(onPlan);
  useEffect(() => { set.current = onPlan; }, [onPlan]);

  // Read the words again a moment after the user stops typing. New words or another format replace hand-made changes.
  useEffect(() => {
    if (!format) return;          // the user has to pick the post type first
    let live = true;
    const t = setTimeout(() => {
      api<Reply>("/media-plan", { method: "POST", body: JSON.stringify({ prompt, post_format: format }) })
        .then((r) => {
          if (!live) return;
          setInfo(r);
          set.current({ images: r.images, video: r.video, seconds: r.seconds || 10, aspect: r.aspect, sound: r.sound, track: track.current,
            voice: r.voice && r.voice_ready, voice_lang: spoken.current, captions: r.captions, style: r.style, edited: false });
        })
        .catch(() => {});
    }, 350);
    return () => { live = false; clearTimeout(t); };
  }, [prompt, format]);

  if (!format || !plan || !info) return null;
  const pictures = !["reel", "short", "video"].includes(format);
  const movie = !["image", "carousel"].includes(format);
  const change = (p: Partial<Plan>) => onPlan({ ...plan, ...p, edited: true });
  const round = "grid h-7 w-7 place-items-center rounded-full border border-violet-400/50 hover:bg-white/10 disabled:opacity-40";
  return (
    <section aria-label="What the agent will make" className="mt-3 rounded-xl border border-cyan-300/40 bg-cyan-400/5 p-3 text-sm">
      <p className="mb-2"><span className="text-violet-200/80">The agent will make:</span> <b>{planText(plan)}</b></p>
      <div className="flex flex-wrap items-center gap-x-5 gap-y-2">
        {pictures && <div className="flex items-center gap-2">
          <ImageIcon className="h-4 w-4 text-purple-300" /> Images
          <button type="button" aria-label="One image less" disabled={plan.images <= (format === "carousel" ? 2 : 1)} onClick={() => change({ images: plan.images - 1 })} className={round}><Minus className="h-3.5 w-3.5" /></button>
          <b className="w-4 text-center">{plan.images}</b>
          <button type="button" aria-label="One image more" disabled={plan.images >= info.max_images} onClick={() => change({ images: plan.images + 1 })} className={round}><Plus className="h-3.5 w-3.5" /></button>
        </div>}
        {movie && (
          <>
            <label className="flex items-center gap-2"><Video className="h-4 w-4 text-purple-300" /> Video seconds
              <input type="number" min={info.min_seconds} max={info.max_seconds} value={plan.seconds}
                onChange={(e) => change({ seconds: Number(e.target.value) })}
                onBlur={() => change({ seconds: Math.max(info.min_seconds, Math.min(info.max_seconds, Math.round(plan.seconds) || 10)) })}
                className="sf-input h-8 w-16 px-2 text-center" />
            </label>
            <label className="flex items-center gap-2">Style
              <select value={plan.style} onChange={(e) => change({ style: e.target.value as Plan["style"] })} className="sf-input h-8 w-auto px-2">
                <option value="scenes">Edited scenes</option><option value="single">One shot (faster)</option>
              </select>
            </label>
            <label className="flex cursor-pointer items-center gap-2">Words on screen
              <input type="checkbox" checked={plan.captions} onChange={(e) => change({ captions: e.target.checked })} className="h-4 w-4 accent-cyan-400" />
            </label>
            <label className="flex cursor-pointer items-center gap-2">Sound
              <input type="checkbox" checked={plan.sound} onChange={(e) => change({ sound: e.target.checked })} className="h-4 w-4 accent-cyan-400" />
            </label>
            {plan.sound && info.voice_ready && (
              <label className="flex cursor-pointer items-center gap-2">Voice-over
                <input type="checkbox" checked={plan.voice} onChange={(e) => change({ voice: e.target.checked })} className="h-4 w-4 accent-cyan-400" />
              </label>
            )}
            {plan.sound && info.voice_ready && plan.voice && (
              <div role="radiogroup" aria-label="Voice language" className="flex w-full flex-wrap items-center gap-2">
                <span>Voice language <span className="text-red-300">*</span></span>
                {info.voice_langs.map((l) => (
                  <button key={l.key} type="button" role="radio" aria-checked={plan.voice_lang === l.key} onClick={() => { spoken.current = l.key; onPlan({ ...plan, voice_lang: l.key }); }}
                    className={`rounded-full border px-3 py-1 text-xs ${plan.voice_lang === l.key ? "border-fuchsia-400 bg-fuchsia-500/25 font-semibold" : "border-violet-400/40 bg-white/5 hover:bg-white/10"}`}>{l.label}</button>
                ))}
                {!plan.voice_lang && <span className="text-xs text-amber-200">Choose the language the voice speaks.</span>}
              </div>
            )}
            {plan.sound && <MusicPicker value={plan.track} contentType={contentType} prompt={prompt} onChange={(id) => { track.current = id; onPlan({ ...plan, track: id }); }} />}
          </>
        )}
        {format !== "reel" && format !== "short" && <label className="flex items-center gap-2">Shape
          <select value={plan.aspect} onChange={(e) => change({ aspect: e.target.value })} className="sf-input h-8 w-auto px-2">
            {SHAPES.map(([k, l]) => <option key={k} value={k}>{l}</option>)}
          </select>
        </label>}
      </div>
      {format === "image" && plan.images > 1 && <p className="mt-2 text-xs text-violet-200/80">You get {plan.images} pictures to choose from. One goes out.</p>}
      {movie && <p className="mt-2 text-xs text-violet-200/80">The post is ready in at most 7 minutes. The voice, the pictures and the video are made at the same time.</p>}
      {movie && plan.style === "scenes" && <p className="mt-2 text-xs text-violet-200/80">The agent writes a script, films each scene, then edits them together. For your own script, write one line for each scene.</p>}
      {info.notes.map((n) => <p key={n} className="mt-2 text-xs text-amber-200">{n}</p>)}
      {plan.video && !info.video_ready && <p className="mt-2 text-xs text-amber-200">Real AI videos are not switched on yet. The owner has to add a video key first.</p>}
      {plan.images > 0 && !info.image_ready && <p className="mt-2 text-xs text-amber-200">No image service is ready. The owner has to add an image key first.</p>}
    </section>
  );
}
