"use client";
/* eslint-disable @next/next/no-img-element */
// Shows everything the agent made. The user clicks what should be posted; the app never picks for them.
import { CheckCircle2, Circle } from "lucide-react";

const WHITE = { color: "#fff" };       // stays white on the dark labels in the light theme too

export type Asset = { id: number; kind: "image" | "video"; missing?: boolean };

/** What will really go out: the user's choice, or the only file there is. */
export function chosenAssets(assets: Asset[], selected: number[]): Asset[] {
  if (assets.length === 1) return assets;
  return selected.map((id) => assets.find((a) => a.id === id)).filter((a): a is Asset => !!a);
}

export function MediaChooser({ assets, selected, locked, busy, onChange }: {
  assets: Asset[]; selected: number[]; locked: boolean; busy?: boolean; onChange: (ids: number[]) => void;
}) {
  const images = assets.filter((a) => a.kind === "image");
  const videos = assets.filter((a) => a.kind === "video");
  const picked = selected.filter((id) => assets.some((a) => a.id === id));
  const pickedImages = images.filter((a) => picked.includes(a.id));
  const pickedVideo = videos.some((a) => picked.includes(a.id));
  const toggle = (id: number) => onChange(picked.includes(id) ? picked.filter((x) => x !== id) : [...picked, id]);
  // A click on a picture picks that one. "Add" keeps the others too, for a carousel.
  const only = (id: number) => onChange([...videos.filter((v) => picked.includes(v.id)).map((v) => v.id), id]);
  const many = assets.length > 1;

  const mark = (on: boolean) => (on
    ? <span className="flex items-center gap-1 rounded-full bg-emerald-500 px-2 py-0.5 text-xs font-bold" style={WHITE}><CheckCircle2 className="h-3.5 w-3.5" /> Selected</span>
    : <span className="flex items-center gap-1 rounded-full bg-black/60 px-2 py-0.5 text-xs" style={WHITE}><Circle className="h-3.5 w-3.5" /> Click to select</span>);

  return (
    <div>
      {many && !locked && (
        <p className={`mb-2 rounded-lg px-3 py-2 text-sm ${picked.length ? "bg-emerald-400/10 text-emerald-300" : "bg-amber-400/10 text-amber-200"}`} role="status">
          {!picked.length ? "Click the picture or the video you want to post." :
            `You chose ${[pickedImages.length ? `${pickedImages.length} image${pickedImages.length === 1 ? "" : "s"}${pickedImages.length > 1 ? " (posted together as a carousel)" : ""}` : "", pickedVideo ? "the video" : ""].filter(Boolean).join(" and ")}.`}
          {pickedImages.length > 0 && pickedVideo && " The video goes to Instagram, YouTube and TikTok, the picture to Facebook, LinkedIn and X."}
        </p>
      )}
      {videos.map((a) => {
        const on = picked.includes(a.id);
        return (
          <div key={a.id} className={`relative mb-2 overflow-hidden rounded-xl ${many && on ? "ring-4 ring-emerald-400" : ""}`}>
            <video controls playsInline preload="metadata" src={`/api/assets/${a.id}/file#t=0.1`} className="max-h-[420px] w-full bg-black" />
            {many && (
              <button type="button" disabled={locked || busy} aria-pressed={on} aria-label="Post the video" onClick={() => toggle(a.id)} className="absolute right-2 top-2">{mark(on)}</button>
            )}
          </div>
        );
      })}
      {images.length > 0 && (
        <div className={`grid gap-2 ${images.length === 1 ? "grid-cols-1" : "grid-cols-2 lg:grid-cols-3"}`}>
          {images.map((a, i) => {
            const on = picked.includes(a.id);
            if (!many) return <img key={a.id} src={`/api/assets/${a.id}/file`} alt="Generated" className="mx-auto max-h-[480px] rounded-xl" />;
            return (
              <div key={a.id} className={`relative overflow-hidden rounded-xl ${on ? "ring-4 ring-emerald-400" : ""}`}>
                <button type="button" disabled={locked || busy} aria-pressed={on} aria-label={`Post image ${i + 1}`} onClick={() => (on ? toggle(a.id) : only(a.id))} className="block w-full">
                  <img src={`/api/assets/${a.id}/file`} alt={`Generated ${i + 1}`} className="w-full" />
                  <span className="absolute right-2 top-2">{mark(on)}</span>
                </button>
                {!locked && !on && pickedImages.length > 0 && (
                  <button type="button" disabled={busy} onClick={() => toggle(a.id)} className="absolute bottom-2 right-2 rounded-full bg-black/70 px-2.5 py-1 text-xs hover:bg-black" style={WHITE}>+ Add to carousel</button>
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
