"use client";
/* eslint-disable @next/next/no-img-element */
// (White is set directly on the dark labels, because the light theme turns text-white into dark text.)
// Plays a famous reel, video or post inside the page with the official player of the platform. Nothing is copied or downloaded.
import { useState } from "react";
import { ExternalLink, Play } from "lucide-react";
import { BrandLogo } from "@/components/BrandLogo";

export type FamousPost = { platform: string; title: string; url: string; thumb?: string; seconds?: number; playable?: boolean };

/** The address of the official player, or "" when the link is not one we know. */
export function playerUrl(p: FamousPost): string {
  if (p.playable === false) return "";
  const yt = /^https:\/\/www\.youtube\.com\/watch\?v=([\w-]{6,20})$/.exec(p.url);
  if (yt) return `https://www.youtube-nocookie.com/embed/${yt[1]}?autoplay=1&rel=0&playsinline=1`;
  const ig = /^https:\/\/www\.instagram\.com\/(p|reel|tv)\/([\w-]+)\/?$/.exec(p.url);
  if (ig) return `https://www.instagram.com/${ig[1]}/${ig[2]}/embed`;
  const x = /^https:\/\/x\.com\/i\/web\/status\/(\d+)$/.exec(p.url);
  if (x) return `https://platform.twitter.com/embed/Tweet.html?id=${x[1]}`;
  return "";
}

const NAME: Record<string, string> = { youtube: "YouTube", instagram: "Instagram", x: "X" };

export function ViralPlayer({ post }: { post: FamousPost }) {
  const [open, setOpen] = useState(false);
  const src = playerUrl(post);
  const link = post.url.startsWith("https://") ? post.url : "";
  if (!src && !link) return null;
  const tall = post.platform !== "youtube";
  const outside = link && (
    <a href={link} target="_blank" rel="noopener noreferrer" className="mt-1 inline-flex items-center gap-1 text-xs text-violet-200/80 hover:text-white hover:underline">
      Open on {NAME[post.platform] ?? post.platform} <ExternalLink className="h-3 w-3" />
    </a>
  );
  if (open && src) return (
    <div>
      <iframe src={src} title={`Famous post: ${post.title}`} allow="autoplay; encrypted-media; picture-in-picture; fullscreen" allowFullScreen loading="lazy" referrerPolicy="strict-origin-when-cross-origin"
        sandbox="allow-scripts allow-same-origin allow-popups allow-presentation" className={`w-full rounded-lg border-0 bg-black ${tall ? "h-[30rem]" : "aspect-video"}`} />
      {outside}
    </div>
  );
  return (
    <div>
      <button type="button" onClick={() => { if (src) setOpen(true); else window.open(link, "_blank", "noopener,noreferrer"); }} aria-label={`Watch: ${post.title}`}
        className="group relative block aspect-video w-full overflow-hidden rounded-lg bg-gradient-to-br from-purple-700/60 to-cyan-600/40">
        {post.thumb?.startsWith("https://") && <img src={post.thumb} alt="" loading="lazy" referrerPolicy="no-referrer" className="h-full w-full object-cover" />}
        <span className="absolute inset-0 grid place-items-center bg-black/25 transition group-hover:bg-black/10">
          <span className="flex items-center gap-2 rounded-full bg-black/70 px-3 py-1.5 text-xs font-semibold" style={{ color: "#fff" }}><Play className="h-4 w-4 fill-white" /> {src ? "Watch" : "Watch on " + (NAME[post.platform] ?? post.platform)}</span>
        </span>
        <span className="absolute left-2 top-2"><BrandLogo brand={post.platform} size={20} /></span>
        {!!post.seconds && <span className="absolute bottom-2 right-2 rounded bg-black/70 px-1.5 py-0.5 text-[11px]" style={{ color: "#fff" }}>{Math.floor(post.seconds / 60)}:{String(post.seconds % 60).padStart(2, "0")}</span>}
      </button>
      {outside}
    </div>
  );
}
