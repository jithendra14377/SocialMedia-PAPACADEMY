"use client";
import { useEffect, useState } from "react";
import { Check, Film, Image as ImageIcon, Lock, Sparkles } from "lucide-react";
import { api } from "@/lib/api";
 
export type MediaModel = { id: string; label: string; provider: string; note: string; ready: boolean; paid?: boolean; needs?: string };
type Catalog = { image: MediaModel[]; video: MediaModel[]; limits: { images: number; seconds: number }; auto: { image: string; video: string } };
 
const PROVIDER: Record<string, { letter: string; name: string; cls: string }> = {
  cloudflare: { letter: "CF", name: "Cloudflare", cls: "bg-orange-500/20 text-orange-300" },
  huggingface: { letter: "HF", name: "Hugging Face", cls: "bg-yellow-500/20 text-yellow-200" },
  ltx: { letter: "LTX", name: "LTX", cls: "bg-teal-500/20 text-teal-200" },
  agnes: { letter: "A", name: "Agnes AI", cls: "bg-sky-500/20 text-sky-300" },
  pexels: { letter: "P", name: "Pexels", cls: "bg-emerald-500/20 text-emerald-200" },
  google: { letter: "G", name: "Google", cls: "bg-blue-500/20 text-blue-200" },
  fal: { letter: "fal", name: "fal.ai", cls: "bg-fuchsia-500/20 text-fuchsia-200" },
  alibaba: { letter: "Ali", name: "Alibaba Cloud", cls: "bg-amber-500/20 text-amber-200" },
  zhipu: { letter: "Z", name: "Zhipu", cls: "bg-indigo-500/20 text-indigo-200" },
  slideshow: { letter: "▶", name: "On your PC", cls: "bg-slate-500/20 text-slate-200" },
};
 
function Card({ m, active, onPick, autoNote }: { m: MediaModel | null; active: boolean; onPick: () => void; autoNote?: string }) {
  const p = m ? PROVIDER[m.provider] ?? { letter: "?", name: m.provider, cls: "bg-white/10" } : null;
  const disabled = !!m && !m.ready;
  return (
    <button type="button" onClick={onPick} disabled={disabled}
      title={disabled ? (m?.needs ? `The owner switches this on with ${m.needs} in the backend .env file` : "The Super Admin switched this model off") : m?.note ?? autoNote}
      className={`relative flex items-center gap-2.5 rounded-xl border p-2.5 text-left transition
        ${active ? "border-fuchsia-400 bg-fuchsia-500/10 ring-1 ring-fuchsia-400" : "border-violet-400/30 bg-white/5 hover:border-violet-300/70"}
        ${disabled ? "cursor-not-allowed opacity-65" : ""}`}>
      <span className={`grid h-9 w-9 shrink-0 place-items-center rounded-lg text-xs font-bold ${p ? p.cls : "bg-purple-500/25 text-purple-200"}`}>
        {p ? p.letter : <Sparkles className="h-4 w-4" />}
      </span>
      <span className="min-w-0 flex-1">
        <span className="flex flex-wrap items-center gap-x-1.5 pr-3 text-sm font-semibold leading-tight"><span className="min-w-0">{m ? m.label : "Auto (recommended)"}</span>
          {m && m.provider !== "slideshow" && <span className={`shrink-0 rounded-full px-1.5 py-px text-[10px] font-normal ${m.paid ? "bg-amber-400/15 text-amber-200" : "bg-emerald-400/15 text-emerald-200"}`}>{m.paid ? "Paid" : "Free"}</span>}</span>
        <span className="line-clamp-3 text-[11px] text-violet-200/60">{m ? (disabled && m.needs ? `Needs ${m.needs} · ${m.note}` : m.note) : autoNote}</span>
      </span>
      {active && <Check className="absolute right-1.5 top-1.5 h-3.5 w-3.5 rounded-full bg-fuchsia-500 p-0.5 text-white" />}
      {disabled && <Lock className="absolute right-1.5 top-1.5 h-3.5 w-3.5 text-violet-200/60" />}
    </button>
  );
}
 
/** Advanced options > Image / Video: choose the image model and the video model separately. */
export function MediaModelPicker({ imageModel, videoModel, onImage, onVideo }: {
  imageModel: string; videoModel: string; onImage: (id: string) => void; onVideo: (id: string) => void;
}) {
  const [tab, setTab] = useState<"image" | "video">("image");
  const [cat, setCat] = useState<Catalog | null>(null);
  const [err, setErr] = useState("");
 
  useEffect(() => {
    api<Catalog>("/media-models").then(setCat).catch((e) => setErr((e as Error).message));
  }, []);
 
  const list = cat ? cat[tab] : [];
  const value = tab === "image" ? imageModel : videoModel;
  const pick = tab === "image" ? onImage : onVideo;
  const chosen = list.find((m) => m.id === value);
 
  return (
    <div className="mt-3">
      <div className="mb-2 flex gap-1 rounded-xl border border-violet-400/25 bg-white/5 p-1 text-xs">
        {([["image", "Image model", ImageIcon], ["video", "Video model", Film]] as const).map(([k, l, Icon]) => (
          <button key={k} type="button" onClick={() => setTab(k)}
            className={`flex flex-1 items-center justify-center gap-1.5 rounded-lg px-3 py-1.5 ${tab === k ? "sf-nav-active text-white" : "text-violet-200/80 hover:bg-white/5"}`}>
            <Icon className="h-3.5 w-3.5" /> {l}
          </button>
        ))}
      </div>
      {err && <p className="text-xs text-red-300">Could not load the models: {err}</p>}
      {!cat && !err && <p className="text-xs text-violet-200/60">Loading models…</p>}
      {cat && (
        <>
          <div className="grid max-h-72 grid-cols-1 gap-2 overflow-y-auto pr-1 sm:grid-cols-2">
            <Card m={null} active={value === "auto"} onPick={() => pick("auto")}
              autoNote={cat.auto[tab] ? `${cat.auto[tab]} first, the others as backup` : "The best model that is ready"} />
            {list.map((m) => <Card key={m.id} m={m} active={value === m.id} onPick={() => pick(m.id)} />)}
          </div>
          <p className="mt-1.5 text-[11px] text-violet-200/55">
            {value !== "auto" && `${chosen?.label ?? value} is tried first. If it fails, the next ready model takes over. `}Models with a lock need the key that is written on them in the backend .env.
            {tab === "video" && ` Videos are cut to the exact length you ask for (up to ${cat.limits.seconds} s).`}
            {tab === "image" && ` Up to ${cat.limits.images} images per post.`}
          </p>
        </>
      )}
    </div>
  );
}
 