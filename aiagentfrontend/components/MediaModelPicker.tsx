// "use client";
// import { useEffect, useState } from "react";
// import { Check, Film, Image as ImageIcon, Lock, Sparkles } from "lucide-react";
// import { api } from "@/lib/api";
 
// export type MediaModel = { id: string; label: string; provider: string; note: string; ready: boolean };
// type Catalog = { image: MediaModel[]; video: MediaModel[]; limits: { images: number; seconds: number } };
 
// const PROVIDER: Record<string, { letter: string; name: string; cls: string }> = {
//   cloudflare: { letter: "CF", name: "Cloudflare", cls: "bg-orange-500/20 text-orange-300" },
//   huggingface: { letter: "🤗", name: "Hugging Face", cls: "bg-yellow-400/20 text-yellow-200" },
//   pollinations: { letter: "P", name: "Pollinations", cls: "bg-emerald-500/20 text-emerald-300" },
//   zhipu: { letter: "Z", name: "Zhipu AI", cls: "bg-sky-500/20 text-sky-300" },
//   slideshow: { letter: "▶", name: "On your PC", cls: "bg-slate-500/20 text-slate-200" },
// };
 
// function Card({ m, active, onPick }: { m: MediaModel | null; active: boolean; onPick: () => void }) {
//   const p = m ? PROVIDER[m.provider] ?? { letter: "?", name: m.provider, cls: "bg-white/10" } : null;
//   const disabled = !!m && !m.ready;
//   return (
//     <button type="button" onClick={onPick} disabled={disabled}
//       title={disabled ? "Add this provider's key to the backend .env file to use it" : m?.note ?? "Picks the best model you have keys for"}
//       className={`relative flex items-center gap-2.5 rounded-xl border p-2.5 text-left transition
//         ${active ? "border-fuchsia-400 bg-fuchsia-500/10 ring-1 ring-fuchsia-400" : "border-violet-400/30 bg-white/5 hover:border-violet-300/70"}
//         ${disabled ? "cursor-not-allowed opacity-45" : ""}`}>
//       <span className={`grid h-9 w-9 shrink-0 place-items-center rounded-lg text-xs font-bold ${p ? p.cls : "bg-purple-500/25 text-purple-200"}`}>
//         {p ? p.letter : <Sparkles className="h-4 w-4" />}
//       </span>
//       <span className="min-w-0 flex-1">
//         <span className="block truncate text-sm font-semibold">{m ? m.label : "Auto (recommended)"}</span>
//         <span className="block truncate text-[11px] text-violet-200/60">{m ? m.note : "Best available, others take over if one fails"}</span>
//       </span>
//       {active && <Check className="absolute right-1.5 top-1.5 h-3.5 w-3.5 rounded-full bg-fuchsia-500 p-0.5 text-white" />}
//       {disabled && <Lock className="absolute right-1.5 top-1.5 h-3.5 w-3.5 text-violet-200/60" />}
//     </button>
//   );
// }
 
// /** Advanced options > Image / Video: choose the image model and the video model separately. */
// export function MediaModelPicker({ imageModel, videoModel, onImage, onVideo }: {
//   imageModel: string; videoModel: string; onImage: (id: string) => void; onVideo: (id: string) => void;
// }) {
//   const [tab, setTab] = useState<"image" | "video">("image");
//   const [cat, setCat] = useState<Catalog | null>(null);
//   const [err, setErr] = useState("");
 
//   useEffect(() => {
//     api<Catalog>("/media-models").then(setCat).catch((e) => setErr((e as Error).message));
//   }, []);
 
//   const list = cat ? cat[tab] : [];
//   const value = tab === "image" ? imageModel : videoModel;
//   const pick = tab === "image" ? onImage : onVideo;
//   const chosen = list.find((m) => m.id === value);
 
//   return (
//     <div className="mt-3">
//       <div className="mb-2 flex gap-1 rounded-xl border border-violet-400/25 bg-white/5 p-1 text-xs">
//         {([["image", "Image model", ImageIcon], ["video", "Video model", Film]] as const).map(([k, l, Icon]) => (
//           <button key={k} type="button" onClick={() => setTab(k)}
//             className={`flex flex-1 items-center justify-center gap-1.5 rounded-lg px-3 py-1.5 ${tab === k ? "sf-nav-active text-white" : "text-violet-200/80 hover:bg-white/5"}`}>
//             <Icon className="h-3.5 w-3.5" /> {l}
//           </button>
//         ))}
//       </div>
//       {err && <p className="text-xs text-red-300">Could not load the models: {err}</p>}
//       {!cat && !err && <p className="text-xs text-violet-200/60">Loading models…</p>}
//       {cat && (
//         <>
//           <div className="grid max-h-72 grid-cols-1 gap-2 overflow-y-auto pr-1 sm:grid-cols-2">
//             <Card m={null} active={value === "auto"} onPick={() => pick("auto")} />
//             {list.map((m) => <Card key={m.id} m={m} active={value === m.id} onPick={() => pick(m.id)} />)}
//           </div>
//           <p className="mt-1.5 text-[11px] text-violet-200/55">
//             {value === "auto" ? "Auto" : chosen?.label ?? value} is tried first. If it fails or its free limit is used up, another
//             ready model takes over. Locked models need their key in the backend .env.
//             {tab === "video" && ` Videos are made from AI clips joined to the exact length you ask for (up to ${cat.limits.seconds} s).`}
//             {tab === "image" && ` Up to ${cat.limits.images} images per post.`}
//           </p>
//         </>
//       )}
//     </div>
//   );
// }
 


"use client";
import { useEffect, useState } from "react";
import { Check, Film, Image as ImageIcon, Lock, Sparkles } from "lucide-react";
import { api } from "@/lib/api";
 
export type MediaModel = { id: string; label: string; provider: string; note: string; ready: boolean };
type Catalog = { image: MediaModel[]; video: MediaModel[]; limits: { images: number; seconds: number } };
 
const PROVIDER: Record<string, { letter: string; name: string; cls: string }> = {
  cloudflare: { letter: "CF", name: "Cloudflare", cls: "bg-orange-500/20 text-orange-300" },
  huggingface: { letter: "🤗", name: "Hugging Face", cls: "bg-yellow-400/20 text-yellow-200" },
  pollinations: { letter: "P", name: "Pollinations", cls: "bg-emerald-500/20 text-emerald-300" },
  zhipu: { letter: "Z", name: "Zhipu AI", cls: "bg-sky-500/20 text-sky-300" },
  slideshow: { letter: "▶", name: "On your PC", cls: "bg-slate-500/20 text-slate-200" },
};
 
function Card({ m, active, onPick, autoNote }: { m: MediaModel | null; active: boolean; onPick: () => void; autoNote?: string }) {
  const p = m ? PROVIDER[m.provider] ?? { letter: "?", name: m.provider, cls: "bg-white/10" } : null;
  const disabled = !!m && !m.ready;
  return (
    <button type="button" onClick={onPick} disabled={disabled}
      title={disabled ? "Add this provider's key to the backend .env file to use it" : m?.note ?? autoNote}
      className={`relative flex items-center gap-2.5 rounded-xl border p-2.5 text-left transition
        ${active ? "border-fuchsia-400 bg-fuchsia-500/10 ring-1 ring-fuchsia-400" : "border-violet-400/30 bg-white/5 hover:border-violet-300/70"}
        ${disabled ? "cursor-not-allowed opacity-45" : ""}`}>
      <span className={`grid h-9 w-9 shrink-0 place-items-center rounded-lg text-xs font-bold ${p ? p.cls : "bg-purple-500/25 text-purple-200"}`}>
        {p ? p.letter : <Sparkles className="h-4 w-4" />}
      </span>
      <span className="min-w-0 flex-1">
        <span className="block truncate text-sm font-semibold">{m ? m.label : "Auto (recommended)"}</span>
        <span className="block truncate text-[11px] text-violet-200/60">{m ? m.note : autoNote}</span>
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
              autoNote={tab === "image" ? "Cloudflare only · FLUX.2 klein, FLUX.1 schnell as backup" : "Cloudflare only · video from Cloudflare pictures"} />
            {list.map((m) => <Card key={m.id} m={m} active={value === m.id} onPick={() => pick(m.id)} />)}
          </div>
          <p className="mt-1.5 text-[11px] text-violet-200/55">
            {value === "auto" ? "Auto uses Cloudflare only." : `${chosen?.label ?? value} is tried first; if it fails, Cloudflare takes over.`}{" "}
            Locked models need their key in the backend .env.
            {tab === "video" && ` Videos are cut to the exact length you ask for (up to ${cat.limits.seconds} s).`}
            {tab === "image" && ` Up to ${cat.limits.images} images per post.`}
          </p>
        </>
      )}
    </div>
  );
}
 