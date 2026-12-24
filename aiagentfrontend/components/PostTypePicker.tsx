"use client";
// The post type buttons: Single image, Carousel, Reel, YouTube Short, Video, Images and video.
import { Clapperboard, Film, GalleryHorizontal, Image as ImageIcon, Layers, Video } from "lucide-react";
import { POST_TYPES, type PostType } from "@/lib/postTypes";

const ICONS = { image: ImageIcon, carousel: GalleryHorizontal, reel: Film, short: Clapperboard, video: Video, post: Layers };

export function PostTypePicker({ value, onChange, only, label = "What do you want to make?", disabled }: {
  value: PostType | ""; onChange: (k: PostType) => void; only?: PostType[]; label?: string; disabled?: boolean;
}) {
  return (
    <div role="radiogroup" aria-label={label}>
      <p className="mb-1.5 text-xs text-violet-200/80">{label} <span className="text-red-300">*</span></p>
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
        {POST_TYPES.filter((t) => !only || only.includes(t.key)).map(({ key, label: l, note }) => {
          const Icon = ICONS[key];
          return (
            <button key={key} type="button" role="radio" aria-checked={value === key} disabled={disabled} onClick={() => onChange(key)}
              className={`flex items-center gap-2 rounded-xl border px-2.5 py-2 text-left text-xs disabled:opacity-50 ${value === key ? "sf-nav-active border-cyan-300 text-white" : "border-violet-400/40 bg-white/5 hover:bg-white/10"}`}>
              <Icon className="h-4 w-4 shrink-0" />
              <span><b className="block">{l}</b><span className="opacity-75">{note}</span></span>
            </button>
          );
        })}
      </div>
    </div>
  );
}
