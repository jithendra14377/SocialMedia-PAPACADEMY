"use client";
/* eslint-disable @next/next/no-img-element */
// Viral Content: after the Content tab has made a post, the viral agent finds the top 10 viral ideas for the
// same subject across the platforms (the same idea on several platforms is one viral id). The user ticks the
// ones to use, presses Submit, and goes back to the Content tab to send the improved post for approval.
import { useCallback, useEffect, useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import {
  CheckCircle2, ChevronDown, Clapperboard, ExternalLink, Eye, Flame, Heart, Loader2, Megaphone, MessageCircle, RefreshCw, Send, Sparkles,
} from "lucide-react";
import { BrandLogo, type Brand } from "@/components/BrandLogo";
import { chosenAssets } from "@/components/MediaChooser";
import { Ticking } from "@/components/MakingPost";
import { ViralPlayer, playerUrl } from "@/components/ViralPlayer";
import { ViralStudy, type Study } from "@/components/ViralStudy";
import { api } from "@/lib/api";
import { useQueryParam } from "@/lib/useQueryParam";

type Post = {
  platform: string; title: string; author: string; url: string; thumb: string;
  views: number | null; likes: number | null; comments: number | null; published: string; hashtags: string[]; seconds?: number; playable?: boolean;
};
type Idea = {
  id: string; rank: number; title: string; why: string; hook: string; keywords: string[]; hashtags: string[];
  advice: Record<string, string>; posts: Post[]; views: number; likes: number; comments: number;
  platforms: string[]; estimate: boolean;
};
type Research = {
  job_id: number; status: "none" | "running" | "ready" | "failed"; topic?: string | null; ideas: Idea[];
  notes: Record<string, string>; chosen: string[]; study?: Study; error?: string | null; elapsed?: number;
};
type Job = {
  id: number; status: string; instruction: string; seo_title: string | null; description: string | null;
  hashtags: string[]; keywords?: string[]; copy_by_platform: Record<string, string>;
  assets: { id: number; kind: "image" | "video" }[]; selected_asset_ids: number[];
};
type JobItem = { id: number; status: string; seo_title: string | null; instruction: string; created_at: string; thumb: number | null };

const PREVIEW: Brand[] = ["instagram", "facebook", "youtube", "linkedin", "x"];
const NAME: Record<string, string> = {
  instagram: "Instagram", facebook: "Facebook", youtube: "YouTube", linkedin: "LinkedIn", x: "X", tiktok: "TikTok",
};
const EDITABLE = ["draft", "rejected", "pending_approval"];
const fmt = new Intl.NumberFormat("en", { notation: "compact", maximumFractionDigits: 1 });
const num = (n: number | null | undefined) => (n ? fmt.format(n) : "");
const safeUrl = (u: string) => (u.startsWith("https://") ? u : "");
const userWords = (instruction: string) => instruction.split(/\n\n(?:Format|Post type) chosen on screen/)[0].trim();

export default function ViralContent() {
  const router = useRouter();
  const jobParam = useQueryParam("job");
  const [pickedJob, setPickedJob] = useState<number | null>(null);   // chosen from the list on this page
  const jobId = pickedJob ?? (jobParam && /^\d+$/.test(jobParam) ? Number(jobParam) : null);
  const [job, setJob] = useState<Job | null>(null);
  const [res, setRes] = useState<Research | null>(null);
  const [picked, setPicked] = useState<string[]>([]);
  const [open, setOpen] = useState<string | null>(null);
  const [pplat, setPplat] = useState<Brand>("instagram");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState<"" | "text" | "all" | "style">("");
  const [drafts, setDrafts] = useState<JobItem[] | null>(null);

  // No post chosen yet: show the user's posts that can still be changed
  useEffect(() => {
    if (jobId) return;
    api<JobItem[]>("/jobs")
      .then((list) => setDrafts(list.filter((j) => EDITABLE.includes(j.status) && j.seo_title)))
      .catch((e) => setError((e as Error).message));
  }, [jobId]);

  const start = useCallback(async (refresh = false) => {
    if (!jobId) return;
    setError("");
    try {
      await api(`/viral/${jobId}/start${refresh ? "?refresh=true" : ""}`, { method: "POST" });
      setRes((r) => (r ? { ...r, status: "running", error: null, elapsed: 0 } : r));
      if (refresh) setPicked([]);
    } catch (e) {
      setError((e as Error).message);
    }
  }, [jobId]);

  // Load the post, then the viral search. The agent starts by itself the first time.
  useEffect(() => {
    if (!jobId) return;
    let stop = false;
    api<Job>(`/jobs/${jobId}`)
      .then(async (j) => {
        if (stop) return;
        setJob(j);
        const r = await api<Research>(`/viral/${jobId}`);
        if (stop) return;
        setRes(r);
        setPicked(r.chosen ?? []);
        if (r.status === "none" && j.seo_title && j.status !== "generating") await start();
      })
      .catch((e) => !stop && setError((e as Error).message));
    return () => { stop = true; };
  }, [jobId, start]);

  // While the agent searches or studies the posts, check every 2 seconds
  const studying = res?.status === "ready" && res.study?.status === "running";
  useEffect(() => {
    if (!jobId || (res?.status !== "running" && !studying)) return;
    const t = setInterval(() => {
      api<Research>(`/viral/${jobId}`).then((r) => { if (studying ? r.study?.status !== "running" : r.status !== "running") setRes(r); }).catch(() => {});
    }, 2000);
    return () => clearInterval(t);
  }, [jobId, res?.status, studying]);

  async function study() {
    if (!jobId) return;
    setError("");
    try {
      await api(`/viral/${jobId}/study`, { method: "POST", body: JSON.stringify({ ids: picked.slice(0, 3) }) });
      setRes((r) => (r ? { ...r, study: { status: "running" } } : r));
    } catch (e) { setError((e as Error).message); }
  }

  // One click: a new post with its own posting ID starts at once, and the Content page shows how it is made
  async function makeInStyle(ids: string[]) {
    if (!jobId || busy) return;
    setBusy("style"); setError("");
    try {
      const { id } = await api<{ id: number }>(`/viral/${jobId}/restyle`, { method: "POST", body: JSON.stringify({ ids }) });
      router.push(`/app/content?job=${id}`);
    } catch (e) { setError((e as Error).message); setBusy(""); window.scrollTo({ top: 0, behavior: "smooth" }); }
  }

  const chosen = useMemo(() => (res?.ideas ?? []).filter((i) => picked.includes(i.id)), [res, picked]);
  const viralTags = useMemo(() => {
    const out: string[] = [];
    chosen.flatMap((i) => i.hashtags).forEach((t) => { if (!out.some((x) => x.toLowerCase() === t.toLowerCase())) out.push(t); });
    return out;
  }, [chosen]);
  const viralKeys = useMemo(() => Array.from(new Set(chosen.flatMap((i) => i.keywords))), [chosen]);
  const previewTags = useMemo(() => {
    const out = [...viralTags.slice(0, 6)];
    (job?.hashtags ?? []).forEach((t) => { if (!out.some((x) => x.toLowerCase() === t.toLowerCase())) out.push(t); });
    return out.slice(0, 12);
  }, [viralTags, job]);

  function toggle(id: string) {
    setPicked((p) => (p.includes(id) ? p.filter((x) => x !== id) : [...p, id]));
  }

  // all = the agent makes a new, better post (text, pictures, video, sound); else only the words of this post change
  async function submit(all: boolean) {
    if (!jobId || !picked.length) return;
    setBusy(all ? "all" : "text"); setError("");
    try {
      if (all) {
        const { id } = await api<{ id: number }>(`/viral/${jobId}/remake`, { method: "POST", body: JSON.stringify({ ids: picked }) });
        router.push(`/app/content?job=${id}`);
        return;
      }
      await api(`/viral/${jobId}/apply`, { method: "POST", body: JSON.stringify({ ids: picked }) });
      router.push(`/app/content?job=${jobId}&ask=1`);
    } catch (e) {
      setError((e as Error).message);
      setBusy("");
    }
  }

  const images = job?.assets.filter((a) => a.kind === "image") ?? [];
  const videos = job?.assets.filter((a) => a.kind === "video") ?? [];
  const picks = job ? chosenAssets(job.assets, job.selected_asset_ids ?? []) : [];
  const shownImage = picks.find((a) => a.kind === "image");
  const shownVideo = ["instagram", "youtube"].includes(pplat) || !shownImage ? picks.find((a) => a.kind === "video") : undefined;
  const caption = job ? (job.copy_by_platform[pplat] ?? job.description ?? "") : "";
  const locked = job ? !EDITABLE.includes(job.status) : false;

  return (
    <div className="pb-4">
      <div className="sf-panel mb-3 flex flex-wrap items-center justify-between gap-3 px-5 py-3">
        <div className="flex items-center gap-3">
          <span className="grid h-11 w-11 place-items-center rounded-xl border border-violet-400/40 bg-white/5">
            <Flame className="h-6 w-6 text-orange-300" />
          </span>
          <div>
            <h1 className="text-2xl font-bold leading-tight">Viral Content</h1>
            <p className="text-sm text-violet-200/70">The viral agent finds the top 10 viral ideas for your post. Watch them here, see why they are famous, then tick the ones to use.</p>
          </div>
        </div>
        {jobId && res && res.status !== "running" && (
          <button type="button" onClick={() => start(true)} className="flex items-center gap-2 rounded-xl border border-violet-400/40 bg-white/5 px-4 py-2.5 text-sm hover:bg-white/10">
            <RefreshCw className="h-4 w-4" /> Search again
          </button>
        )}
      </div>

      {error && <p role="alert" className="mb-3 rounded-lg bg-red-500/15 px-3 py-2 text-sm text-red-300">{error}</p>}

      {!jobId && (
        <section className="sf-panel p-4">
          <h2 className="mb-1 text-lg font-bold">Choose a post</h2>
          <p className="mb-3 text-sm text-violet-200/70">Create a post in the Content tab first, then pick it here. Only posts that are not approved yet can be changed.</p>
          {drafts === null ? (
            <p className="text-sm text-violet-200/70">Loading…</p>
          ) : drafts.length === 0 ? (
            <button type="button" onClick={() => router.push("/app/content")} className="sf-btn px-4 py-2 text-sm">Open Content</button>
          ) : (
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
              {drafts.map((d) => (
                <button key={d.id} type="button" onClick={() => { setPickedJob(d.id); window.history.replaceState(null, "", `/app/viral?job=${d.id}`); }}
                  className="overflow-hidden rounded-xl border border-violet-400/30 bg-white/5 text-left hover:border-fuchsia-400/70">
                  <div className="aspect-video bg-gradient-to-br from-purple-700/60 to-cyan-600/40">
                    {d.thumb && <img src={`/api/assets/${d.thumb}/file`} alt="" className="h-full w-full object-cover" />}
                  </div>
                  <div className="line-clamp-2 p-2 text-sm font-semibold">{d.seo_title}</div>
                </button>
              ))}
            </div>
          )}
        </section>
      )}

      {jobId && (
        <div className="grid gap-3 lg:grid-cols-[1fr_300px]">
          <div className="space-y-3">
            {/* ---------- About your content ---------- */}
            <section className="sf-panel flex gap-3 p-4">
              <div className="h-20 w-32 shrink-0 overflow-hidden rounded-lg bg-gradient-to-br from-purple-700/60 to-cyan-600/40">
                {images[0] && <img src={`/api/assets/${images[0].id}/file`} alt="" className="h-full w-full object-cover" />}
                {!images[0] && videos[0] && <video src={`/api/assets/${videos[0].id}/file`} muted className="h-full w-full object-cover" />}
              </div>
              <div className="min-w-0">
                <div className="text-xs text-violet-200/70">About your content</div>
                <div className="font-bold">{job?.seo_title ?? "Loading…"}</div>
                {job && <p className="line-clamp-2 text-sm text-violet-200/80">You typed: “{userWords(job.instruction)}”</p>}
                {res?.topic && <p className="text-xs text-cyan-200/80">Topic found by the agent: {res.topic}</p>}
              </div>
            </section>

            {res?.status === "ready" && res.ideas.length > 0 && <ViralStudy study={res.study ?? {}} ticked={picked.length} onStudy={study} />}

            {/* ---------- Top 10 ---------- */}
            <section className="sf-panel p-4">
              <h2 className="mb-3 flex items-center gap-2 text-lg font-bold"><Flame className="h-5 w-5 text-orange-300" /> Top 10 viral ideas</h2>

              {(!res || res.status === "running" || res.status === "none") && (
                <div className="flex items-center gap-3 py-8 text-sm text-violet-200/80">
                  <Loader2 className="h-5 w-5 animate-spin" />
                  The viral agent is checking the most viewed posts about your subject on YouTube, Instagram and X, and grouping the same idea across platforms. This takes about 20 to 60 seconds.
                  <b className="text-base text-cyan-200"><Ticking base={res?.elapsed} /></b>
                </div>
              )}

              {res?.status === "failed" && (
                <div className="py-6 text-sm text-red-300">
                  {res.error || "The search failed."}{" "}
                  <button type="button" onClick={() => start(true)} className="underline">Search again</button>
                </div>
              )}

              {res?.status === "ready" && res.ideas.length === 0 && (
                <p className="py-6 text-sm text-violet-200/70">No viral ideas were found for this subject. Try Search again later.</p>
              )}

              {res?.status === "ready" && res.ideas.length > 0 && (
                <ol className="grid gap-2 md:grid-cols-2">
                  {res.ideas.map((i) => {
                    const on = picked.includes(i.id);
                    return (
                      <li key={i.id} className={`rounded-xl border p-3 transition ${on ? "border-fuchsia-400 bg-fuchsia-500/10" : "border-violet-400/25 bg-white/5"}`}>
                        <div className="flex items-start gap-3">
                          <input type="checkbox" checked={on} disabled={locked} onChange={() => toggle(i.id)}
                            aria-label={`Use viral idea ${i.rank}`} className="mt-1 h-4 w-4 shrink-0 accent-fuchsia-500" />
                          <div className="min-w-0 flex-1">
                            <div className="flex items-center gap-2 text-xs text-violet-200/70">
                              <span className="font-bold text-white">{i.rank}.</span>
                              <span className="rounded bg-white/10 px-1.5 py-0.5 font-mono">ID {i.id}</span>
                              {i.estimate && <span className="rounded bg-amber-400/15 px-1.5 py-0.5 text-amber-300">AI advice, no live data</span>}
                            </div>
                            <button type="button" onClick={() => toggle(i.id)} disabled={locked} className="mt-1 block text-left text-sm font-semibold leading-snug">
                              {i.title}
                            </button>
                            {i.posts[0] && <div className="mt-2"><ViralPlayer key={i.posts[0].url} post={i.posts.find((p) => playerUrl(p)) ?? i.posts[0]} /></div>}
                            <div className="mt-2 flex flex-wrap items-center gap-2">
                              {i.platforms.map((p) => <span key={p} title={NAME[p] ?? p}><BrandLogo brand={p} size={20} /></span>)}
                              {i.views > 0 && <span className="flex items-center gap-1 text-xs text-cyan-200"><Eye className="h-3.5 w-3.5" />{num(i.views)} views</span>}
                              {i.likes > 0 && <span className="flex items-center gap-1 text-xs text-pink-500"><Heart className="h-3.5 w-3.5" />{num(i.likes)}</span>}
                              {i.comments > 0 && <span className="flex items-center gap-1 text-xs text-violet-200/80"><MessageCircle className="h-3.5 w-3.5" />{num(i.comments)}</span>}
                              <button type="button" onClick={() => makeInStyle([i.id])} disabled={!!busy} title="A new post about your subject, filmed the way this one is"
                                className="ml-auto flex items-center gap-1 rounded-lg border border-cyan-300/60 bg-white/10 px-2.5 py-1 text-xs font-semibold hover:bg-white/15 disabled:opacity-50">
                                <Clapperboard className="h-3.5 w-3.5" /> Make in this style
                              </button>
                              <button type="button" onClick={() => setOpen(open === i.id ? null : i.id)}
                                className="flex items-center gap-1 text-xs text-violet-200/80 hover:text-white">
                                Details <ChevronDown className={`h-3.5 w-3.5 transition ${open === i.id ? "rotate-180" : ""}`} />
                              </button>
                            </div>
                            {open === i.id && (
                              <div className="mt-2 space-y-2 border-t border-violet-400/20 pt-2 text-xs">
                                {i.why && <p><b>Why it goes viral:</b> {i.why}</p>}
                                {i.hook && <p><b>Hook:</b> “{i.hook}”</p>}
                                {i.keywords.length > 0 && <p><b>Keywords:</b> {i.keywords.join(", ")}</p>}
                                {i.hashtags.length > 0 && <p className="text-cyan-200">{i.hashtags.join(" ")}</p>}
                                {Object.entries(i.advice).map(([p, tip]) => <p key={p}><b>{NAME[p] ?? p} tip:</b> {tip}</p>)}
                                {i.posts.length > 0 && (
                                  <ul className="space-y-1">
                                    {i.posts.slice(0, 6).map((p, n) => (
                                      <li key={n} className="flex items-center gap-2">
                                        <BrandLogo brand={p.platform} size={16} />
                                        {safeUrl(p.url) ? (
                                          <a href={safeUrl(p.url)} target="_blank" rel="noopener noreferrer" className="flex min-w-0 items-center gap-1 hover:underline">
                                            <span className="truncate">{p.title || "Open post"}</span><ExternalLink className="h-3 w-3 shrink-0" />
                                          </a>
                                        ) : <span className="truncate">{p.title}</span>}
                                        <span className="ml-auto shrink-0 text-violet-200/60">{p.views ? `${num(p.views)} views` : p.likes ? `${num(p.likes)} likes` : ""}</span>
                                      </li>
                                    ))}
                                  </ul>
                                )}
                              </div>
                            )}
                          </div>
                        </div>
                      </li>
                    );
                  })}
                </ol>
              )}

              {/* ---------- Message and Submit, after a tick ---------- */}
              {picked.length > 0 && res?.status === "ready" && (
                <div className="mt-3 rounded-xl border border-fuchsia-400/40 bg-fuchsia-500/10 p-3">
                  <p className="flex items-start gap-2 text-sm">
                    <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-400" />
                    I&apos;m utilizing this content, keywords and hashtags according to my relevant content.
                  </p>
                  {viralKeys.length > 0 && <p className="mt-2 text-xs text-violet-200/80"><b>Keywords:</b> {viralKeys.slice(0, 10).join(", ")}</p>}
                  {viralTags.length > 0 && <p className="mt-1 text-xs text-cyan-200">{viralTags.slice(0, 12).join(" ")}</p>}
                  <div className="mt-3 flex flex-wrap gap-2">
                    <button type="button" onClick={() => submit(false)} disabled={!!busy || locked} className="flex items-center gap-2 rounded-xl border border-violet-400/50 bg-white/10 px-5 py-2 text-sm hover:bg-white/15 disabled:opacity-50">
                      {busy === "text" ? <Loader2 className="h-4 w-4 animate-spin" /> : <Send className="h-4 w-4" />}
                      {busy === "text" ? "Updating your post…" : "Use for the text"}
                    </button>
                    <button type="button" onClick={() => submit(true)} disabled={!!busy || studying} className="sf-btn flex items-center gap-2 px-5 py-2 text-sm">
                      {busy === "all" ? <Loader2 className="h-4 w-4 animate-spin" /> : <Sparkles className="h-4 w-4" />}
                      {busy === "all" ? "Starting…" : studying ? "Studying the posts…" : "Make a better version"}
                    </button>
                    <button type="button" onClick={() => makeInStyle(picked)} disabled={!!busy} className="sf-btn flex items-center gap-2 px-5 py-2 text-sm">
                      {busy === "style" ? <Loader2 className="h-4 w-4 animate-spin" /> : <Clapperboard className="h-4 w-4" />} {busy === "style" ? "Starting your new post…" : "Make in this style"}
                    </button>
                  </div>
                  <p className="mt-2 text-[11px] text-violet-200/60"><b>Make in this style</b> makes a new post with its own posting ID at once: your subject, filmed the way of the {picked.length > 1 ? "first ticked" : "ticked"} post, with the SEO words, keywords and hashtags of the ticked ideas. <b>Use for the text</b> rewrites the SEO title, description, keywords, hashtags and captions of this post. <b>Make a better version</b> makes a new post from what the agent learned. New posts use today&apos;s credits.</p>
                </div>
              )}
              {locked && <p className="mt-3 text-sm text-amber-300">This post is already approved or posted, so it can&apos;t be changed. Create a new post in Content.</p>}
            </section>

            {/* ---------- Where the data comes from ---------- */}
            {res?.status === "ready" && Object.keys(res.notes ?? {}).length > 0 && (
              <section className="sf-panel p-4 text-xs text-violet-200/80">
                <h3 className="mb-2 text-sm font-semibold text-white">Where these results come from</h3>
                <ul className="space-y-1">
                  {Object.entries(res.notes).map(([k, v]) => (
                    <li key={k} className="flex items-start gap-2">
                      {k in NAME ? <BrandLogo brand={k} size={16} /> : <Sparkles className="h-4 w-4 text-purple-300" />}
                      <span>{v}</span>
                    </li>
                  ))}
                </ul>
              </section>
            )}
          </div>

          {/* ---------- Platform preview ---------- */}
          <section className="sf-panel self-start p-4">
            <h3 className="mb-3 flex items-center gap-2 font-bold"><Megaphone className="h-4 w-4 text-purple-300" /> Platform Preview</h3>
            <div className="mb-3 flex flex-wrap gap-2">
              {PREVIEW.map((b) => (
                <button key={b} type="button" aria-label={NAME[b]} onClick={() => setPplat(b)}
                  className={`rounded-xl p-0.5 transition ${pplat === b ? "ring-2 ring-fuchsia-400" : "opacity-70 hover:opacity-100"}`}>
                  <BrandLogo brand={b} size={34} />
                </button>
              ))}
            </div>
            {job?.seo_title ? (
              <div className="overflow-hidden rounded-xl bg-white text-slate-900">
                <div className="flex items-center gap-2 px-3 py-2">
                  <BrandLogo brand={pplat} size={26} />
                  <div className="text-xs font-semibold">yourbrand</div>
                </div>
                {shownVideo ? (
                  <video controls src={`/api/assets/${shownVideo.id}/file`} className="w-full" />
                ) : shownImage ? (
                  <img src={`/api/assets/${shownImage.id}/file`} alt="" className="w-full" />
                ) : (
                  <div className="grid aspect-square place-items-center bg-slate-200 p-4 text-center text-xs text-slate-600">Choose the picture to post in the Content tab.</div>
                )}
                <div className="space-y-1 px-3 py-2 text-xs">
                  <p className="line-clamp-6 whitespace-pre-wrap">{caption}</p>
                  <p className="text-blue-600">{previewTags.join(" ")}</p>
                </div>
              </div>
            ) : (
              <p className="text-sm text-violet-200/70">The preview appears when the post is loaded.</p>
            )}
            {picked.length > 0 && <p className="mt-2 text-[11px] text-violet-200/60">The hashtags show the ticked viral ones first. Use for the text rewrites the caption too.</p>}
          </section>
        </div>
      )}
    </div>
  );
}
