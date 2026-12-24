"use client";
// "Send it as": the user picks how the selected pictures or video go out. Pictures become a Reel or a Short here, before sending.
import { useState } from "react";
import { Film } from "lucide-react";
import { api } from "@/lib/api";
import { typesFor, type PostType } from "@/lib/postTypes";
import { Ticking } from "./MakingPost";
import type { Asset } from "./MediaChooser";
import { PostTypePicker } from "./PostTypePicker";

/** The type shown as picked. One picture is a Single image and more are a Carousel, until the user picks something else. */
function shownType(images: number, video: boolean, value: PostType | ""): PostType | "" {
  const fits = typesFor(images, video);
  return value && fits.includes(value) ? value : video && !images ? "" : fits[0];
}

/** The type to send, or "" while the user still has to choose (or still has to make the reel). */
export function readyType(chosen: Asset[], picked: PostType | ""): PostType | "" {
  const video = chosen.some((a) => a.kind === "video");
  if (!chosen.length) return "post";                        // a post with words only
  const value = shownType(chosen.filter((a) => a.kind === "image").length, video, picked);
  return !video && (value === "reel" || value === "short") ? "" : value;
}

export function SendAs({ jobId, chosen, value: picked, onChange, onReel }: {
  jobId: number; chosen: Asset[]; value: PostType | ""; onChange: (k: PostType) => void; onReel: () => Promise<void> | void;
}) {
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const images = chosen.filter((a) => a.kind === "image").length;
  const video = chosen.some((a) => a.kind === "video");
  if (!chosen.length) return null;
  const fits = typesFor(images, video), value = shownType(images, video, picked);
  const toVideo = !video && (value === "reel" || value === "short");
  async function make() {
    setBusy(true); setErr("");
    try { await api(`/jobs/${jobId}/reel`, { method: "POST" }); await onReel(); }
    catch (e) { setErr((e as Error).message); }
    finally { setBusy(false); }
  }
  return (
    <div className="text-left">
      <PostTypePicker label="Send it as" value={value} onChange={onChange} only={fits} disabled={busy} />
      {toVideo && (
        <div className="mt-3 rounded-lg border border-cyan-300/40 bg-cyan-400/5 p-3 text-sm">
          <p>The app makes a vertical video from your {images} picture{images === 1 ? "" : "s"}, with movement and music. You see it before you send it.</p>
          <button type="button" onClick={make} disabled={busy} className="sf-btn mt-2 inline-flex items-center gap-2 px-4 py-2 text-sm">
            <Film className="h-4 w-4" /> {busy ? <>Making the video… <Ticking /></> : "Make the video from my pictures"}
          </button>
        </div>
      )}
      {err && <p role="alert" className="mt-2 text-sm text-red-300">{err}</p>}
    </div>
  );
}
