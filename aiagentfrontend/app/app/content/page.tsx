"use client";
/* eslint-disable @next/next/no-img-element */
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  CheckCircle2, ChevronRight, Download, Film, Flame, FileText, FolderOpen, Globe, Image as ImageIcon,
  Layers, LayoutGrid, Lightbulb, Megaphone, Palette, Plus, RefreshCw, Search,
  SlidersHorizontal, Sparkles, Video, X,
} from "lucide-react";
import { BrandLogo, type Brand } from "@/components/BrandLogo";
import { api } from "@/lib/api";
import { ContentActions } from "@/components/ContentActions";
import { ApprovalPrompt } from "@/components/ApprovalPrompt";
import { ContentChoicePrompt } from "@/components/ContentChoicePrompt";
import { ContentFrozen, useMyBusiness } from "@/components/ContentFrozen";
import { BrandTab, BulkTab, IdeasTab, LANGS, TemplatesTab, TONES, kitLines, type Kit } from "@/components/ContentExtras";
import { Credits, useCredits } from "@/components/Credits";
import { MediaChooser, chosenAssets, type Asset } from "@/components/MediaChooser";
import { CancelPost, MakingBar, OtherPosts, Ticking, clock } from "@/components/MakingPost";
import { MediaPlan, needsVoiceLanguage, type Plan } from "@/components/MediaPlan";
import { PostTypePicker } from "@/components/PostTypePicker";
import { SendAs, readyType } from "@/components/SendAs";
import { isPostType, postTypeLabel, type PostType } from "@/lib/postTypes";
import { useRouter } from "next/navigation";
import { MediaModelPicker } from "@/components/MediaModelPicker";
import { VoiceButton } from "@/components/VoiceButton";

type Step = { id: number; step_no: number; tool_name: string; status: "running" | "done" | "failed"; seconds: number | null; output: { error?: string; summary?: string; understood?: Record<string, string> } | null };
type Job = {
  id: number; status: string; seo_title: string | null; description: string | null;
  hashtags: string[]; copy_by_platform: Record<string, string>;
  steps: Step[]; assets: Asset[]; post_code?: string; selected_asset_ids: number[]; needs_selection: boolean;
  gen_state?: string | null; waiting_before?: number; elapsed: number | null; usual_seconds?: number | null;
  keywords?: string[]; post_format?: string | null; from_viral?: boolean;
};
type JobItem = { id: number; status: string; seo_title: string | null; instruction: string; created_at: string; thumb: number | null; images: number; has_video: boolean; aspect: string; results: { platform: string; status: string }[]; scheduled_platform: string | null; post_format: string | null; gen_state: string | null; elapsed: number | null };
type CType = { key: string; label: string; hint: string };
type ModelOpt = { id: string; label: string };

type TabKey = "create" | "library" | "templates" | "brand" | "ideas" | "bulk";
type KindKey = "all" | "posts" | "images" | "videos" | "reels" | "carousels";

const TABS: { key: TabKey; label: string; Icon: typeof Sparkles }[] = [
  { key: "create", label: "Create Content", Icon: Sparkles },
  { key: "library", label: "Content Library", Icon: Layers },
  { key: "templates", label: "Templates", Icon: LayoutGrid },
  { key: "brand", label: "Brand Kit", Icon: Palette },
  { key: "ideas", label: "AI Ideas", Icon: Lightbulb },
  { key: "bulk", label: "Bulk Create", Icon: Layers },
];
const PLATFORM_OPTS = ["All Platforms", "Instagram", "Facebook", "YouTube", "LinkedIn", "X", "TikTok"];
const PLATFORM_BRAND: Record<string, Brand> = { Instagram: "instagram", Facebook: "facebook", YouTube: "youtube", LinkedIn: "linkedin", X: "x", TikTok: "tiktok" };
const BRANDS: Brand[] = ["instagram", "facebook", "youtube", "linkedin", "x", "tiktok"];
const KINDS: { key: KindKey; label: string }[] = [
  { key: "all", label: "All" }, { key: "posts", label: "Posts" }, { key: "images", label: "Images" },
  { key: "videos", label: "Videos" }, { key: "reels", label: "Reels" }, { key: "carousels", label: "Carousels" },
];

const STEP_LABEL: Record<string, string> = {
  read_inputs: "Reading your attachments and links",
  watch_viral: "Watching the viral post to learn its style",
  plan_content: "Understanding your request",
  write_copy: "Writing SEO title, description and hashtags",
  generate_image: "Creating an image",
  generate_video: "Making the video (can take a few minutes)",
  add_sound: "Adding music and sound",
  submit_for_approval: "Saving the draft",
  agent_error: "Agent error",
};
const STATUS_TEXT: Record<string, string> = {
  pending_approval: "Waiting for manager approval. Nothing has been posted.",
  draft: "Ready. Check it, then send it to the admin for approval. You can also do this later from the ⋯ menu.",
  approved: "Approved by the admin. The agent is posting it. Follow it in Pending Actions.",
  rejected: "The admin revoked this. Read the reason in Pending Actions, edit it, and send it again.",
  published: "Posted. See the details in Pending Actions.",
  partly_failed: "Posting failed on at least one account. The reason is in Pending Actions.",
  failed: "The agent could not finish. See the error above. The credits for what was not made came back.",
};
const BADGE: Record<string, { label: string; cls: string }> = {
  generating: { label: "Generating", cls: "bg-cyan-400/15 text-cyan-300" },
  pending_approval: { label: "Awaiting approval", cls: "bg-amber-400/15 text-amber-300" },
  approved: { label: "Approved", cls: "bg-emerald-400/15 text-emerald-300" },
  published: { label: "Published", cls: "bg-emerald-400/15 text-emerald-300" },
  rejected: { label: "Rejected", cls: "bg-red-400/15 text-red-300" },
  failed: { label: "Failed", cls: "bg-red-400/15 text-red-300" },
  partly_failed: { label: "Failed somewhere", cls: "bg-red-400/15 text-red-300" },
  draft: { label: "Draft", cls: "bg-slate-400/15 text-slate-300" },
};
const CANCELLED = { label: "Cancelled", cls: "bg-slate-400/15 text-slate-300" };
const badgeOf = (j: { status: string; gen_state?: string | null }) => (j.status === "failed" && j.gen_state === "cancelled" ? CANCELLED : BADGE[j.status] ?? BADGE.draft);
// Until the agent wrote a title: the user's own words, without the lines the screen adds
const titleOf = (j: { seo_title: string | null; instruction: string }) => j.seo_title || j.instruction.split(/\s*Post type chosen on screen/)[0];
function statusText(j: Job): string {
  if (j.gen_state === "cancelled" && j.status === "failed") return "You stopped this post. The credits came back. Change your idea if you like, then press Generate Content again.";
  if (j.gen_state === "cancelled" && j.status === "draft") return "You stopped this post. What was ready is kept here, and the credits for the rest came back.";
  return STATUS_TEXT[j.status] ?? BADGE[j.status]?.label ?? j.status;
}
const ICON = { running: "⏳", done: "✅", failed: "❌" } as const;

const OK_EXT = [".png", ".jpg", ".jpeg", ".webp", ".pdf", ".txt", ".md", ".csv"];
const MAX_FILES = 5;
const MAX_TOTAL = 9 * 1024 * 1024;
const MAX_PROMPT = 1500;

const sel = "h-10 w-full rounded-lg border border-violet-400/40 bg-[#0e1f3d] px-3 text-sm text-white outline-none focus:border-cyan-300 disabled:opacity-50";
const opt = "bg-[#0e1f3d] text-white";

export default function ContentStudio() {
  const [tab, setTab] = useState<TabKey>("create");
  const [format, setFormat] = useState<PostType | "">("");        // always picked by the user
  const [sendAs, setSendAs] = useState<PostType | "">("");
  const [ctype, setCtype] = useState("auto");
  const [model, setModel] = useState("auto");
  const [imageModel, setImageModel] = useState("auto");
  const [videoModel, setVideoModel] = useState("auto");
  const [dragging, setDragging] = useState(false);
  const voiceBase = useRef<string | null>(null);
  const [tone, setTone] = useState("Professional");
  const [platform, setPlatform] = useState("All Platforms");
  const [language, setLanguage] = useState("English");
  const [advanced, setAdvanced] = useState(false);
  const [prompt, setPrompt] = useState("");
  const [files, setFiles] = useState<File[]>([]);
  const [types, setTypes] = useState<CType[]>([{ key: "auto", label: "Auto detect", hint: "" }]);
  const [models, setModels] = useState<ModelOpt[]>([]);
  const [jobId, setJobId] = useState<number | null>(null);
  const [job, setJob] = useState<Job | null>(null);
  const [error, setError] = useState("");
  const [starting, setStarting] = useState(false);
  const [rtab, setRtab] = useState<"preview" | "caption" | "hashtags" | "variations">("preview");
  const [pplat, setPplat] = useState<Brand>("instagram");
  const [jobs, setJobs] = useState<JobItem[]>([]);
  const [search, setSearch] = useState("");
  const [kind, setKind] = useState<KindKey>("all");
  const [template, setTemplate] = useState<{ id: number; name: string } | null>(null);

  // Links from Home: /app/content?format=video  or  /app/content?template=3 (admin's Workflow Templates)
  useEffect(() => {
    const q = new URLSearchParams(window.location.search);
    const f = q.get("format");
    if (isPostType(f)) setFormat(f);
    const open = TABS.find((x) => x.key === q.get("tab")), what = KINDS.find((x) => x.key === q.get("kind"));   // the number cards on Home and Analytics
    if (open) setTab(open.key);
    if (what) setKind(what.key);
    if (q.get("status")) setStatusF(q.get("status")!);
    const idea = q.get("prompt");
    if (idea) setPrompt(idea.slice(0, MAX_PROMPT));
    const t = q.get("template");
    if (t && /^\d+$/.test(t)) loadTemplate(Number(t), false);
    api<Kit>("/me/brand-kit").then((k) => { setKit(k); setTone(k.tone || "Professional"); setLanguage(k.language || "English"); }).catch(() => {});
  }, []);

  function loadTemplate(t: number, replace: boolean) {
    api<{ id: number; name: string; content_type: string; post_format: string; prompt_template: string }>(`/templates/${t}`)
        .then((tp) => {
          setTemplate({ id: tp.id, name: tp.name });
          if (isPostType(tp.post_format) && tp.post_format !== "post") setFormat(tp.post_format);
          if (tp.content_type && tp.content_type !== "auto") setCtype(tp.content_type);
          if (tp.prompt_template) setPrompt((p) => (replace ? tp.prompt_template : p || tp.prompt_template));
        })
        .catch((e) => setError((e as Error).message));
  }
  const [statusF, setStatusF] = useState("all");
  const fileRef = useRef<HTMLInputElement>(null);
  const topRef = useRef<HTMLDivElement>(null);
  const ideaRef = useRef<HTMLTextAreaElement>(null);
  const startedRef = useRef<number | null>(null);
  const [plan, setPlan] = useState<Plan | null>(null);        // what the agent will make, confirmed on screen
  const [kit, setKit] = useState<Kit | null>(null);
  const [picking, setPicking] = useState(false);
  const { items: credits, reload: reloadCredits } = useCredits();
  const { mine, reload: reloadMine } = useMyBusiness();
  const [platF, setPlatF] = useState("all");
  const [ask, setAsk] = useState(false);
  const [asking, setAsking] = useState(false);
  const [choose, setChoose] = useState(false);   // Normal or Viral, asked when a new post is ready
  const router = useRouter();

  // Back from Viral Content: /app/content?job=12&ask=1 opens the post and asks to send it for approval
  useEffect(() => {
    const q = new URLSearchParams(window.location.search);
    const j = q.get("job");
    if (!j || !/^\d+$/.test(j)) return;
    setTab("create"); setJobId(Number(j)); setRtab("preview");
    if (q.get("ask") === "1") setAsk(true);      // shown once a picture or the video is chosen
    window.history.replaceState(null, "", "/app/content");
  }, []);

  // Thumbnails for pasted / attached pictures, shown as small tiles
  const [previews, setPreviews] = useState<string[]>([]);
  useEffect(() => {
    const urls = files.map((f) => (f.type.startsWith("image/") ? URL.createObjectURL(f) : ""));
    setPreviews(urls);
    return () => urls.forEach((u) => u && URL.revokeObjectURL(u));
  }, [files]);

  // Voice: the spoken words are added after what is already typed
  function onVoice(text: string, final: boolean) {
    if (voiceBase.current === null) voiceBase.current = prompt;
    if (!text) { voiceBase.current = null; return; }          // listening ended
    const base = voiceBase.current;
    const next = (base ? base.replace(/\s+$/, "") + " " : "") + text;
    setPrompt(next.slice(0, MAX_PROMPT));
    if (final) voiceBase.current = next;
  }

  function onDrop(e: React.DragEvent) {
    e.preventDefault(); setDragging(false);
    if (e.dataTransfer.files?.length) addFiles(Array.from(e.dataTransfer.files));
  }

  const loadJobs = useCallback(() => {
    api<JobItem[]>("/jobs").then(setJobs).catch(() => {});
  }, []);

    const afterChange = useCallback(() => {
    loadJobs();
    if (jobId) api<Job>(`/jobs/${jobId}`).then(setJob).catch(() => {});
  }, [jobId, loadJobs]);

  const afterDelete = useCallback((id: number) => {
    loadJobs();
    if (id === jobId) { setJob(null); setJobId(null); }
  }, [jobId, loadJobs]);

  useEffect(() => {
    api<CType[]>("/content-types").then(setTypes).catch(() => {});
    api<ModelOpt[]>("/models").then(setModels).catch(() => {});
    // After a refresh the post that is still being made opens again by itself
    const linked = new URLSearchParams(window.location.search).has("job");
    api<JobItem[]>("/jobs").then((list) => {
      setJobs(list);
      const now = list.find((j) => j.status === "generating" && j.gen_state === "running") ?? list.find((j) => j.status === "generating");
      if (now && !linked) { startedRef.current = now.id; setJobId((open) => open ?? now.id); }
    }).catch(() => {});
  }, []);

  // While other posts are being made (Bulk Create, or a second one), the list is read again every 5 seconds
  const others = jobs.filter((j) => j.status === "generating" && j.id !== jobId);
  const anyOther = others.length > 0;
  useEffect(() => {
    if (!anyOther) return;
    const t = setInterval(loadJobs, 5000);
    return () => clearInterval(t);
  }, [anyOther, loadJobs]);

  // Poll the job every 1.5 s while the agent is working
  useEffect(() => {
    if (!jobId) return;
    let stop = false;
    let timer: ReturnType<typeof setTimeout>;
    const tick = async () => {
      try {
        const j = await api<Job>(`/jobs/${jobId}`);
        if (stop) return;
        setJob(j);
        setSendAs((old) => old || (isPostType(j.post_format) ? j.post_format : ""));
        if (j.status === "draft" && startedRef.current === jobId) {
          startedRef.current = null;
          if (!j.from_viral && !j.needs_selection && j.gen_state !== "cancelled") setChoose(true);       // more than one result: the user picks first
        }
        if (j.status !== "generating") { loadJobs(); reloadCredits(); return; }
      } catch (e) {
        if (stop) return;
        setError("Could not load the post: " + (e as Error).message);
        if ((e as { status?: number }).status === 404) return;
        timer = setTimeout(tick, 5000);        // the server is away for a moment: go on by itself
        return;
      }
      setError((old) => (old.startsWith("Could not load the post") ? "" : old));
      timer = setTimeout(tick, 1500);
    };
    tick();
    return () => { stop = true; clearTimeout(timer); };
  }, [jobId, loadJobs, reloadCredits]);

  function addFiles(list: File[]) {
    setError("");
    const next = [...files];
    for (const f of list) {
      const ext = f.name.includes(".") ? "." + f.name.split(".").pop()!.toLowerCase() : "";
      if (!OK_EXT.includes(ext)) { setError(`${f.name || "That file"}: use images, PDF, TXT, MD or CSV.`); continue; }
      if (next.length >= MAX_FILES) { setError(`You can attach up to ${MAX_FILES} files.`); break; }
      next.push(f);
    }
    if (next.reduce((sum, f) => sum + f.size, 0) > MAX_TOTAL) { setError("Attachments are too large (9 MB in total)."); return; }
    setFiles(next);
  }

  function onPaste(e: React.ClipboardEvent) {
    const imgs = Array.from(e.clipboardData.files).filter((f) => f.type.startsWith("image/"));
    if (!imgs.length) return;
    e.preventDefault();
    const ext = (t: string) => (t === "image/jpeg" ? "jpg" : t === "image/webp" ? "webp" : "png");
    addFiles(imgs.map((f, i) => new File([f], `pasted-${Date.now()}-${i}.${ext(f.type)}`, { type: f.type })));
  }

  // The screen choices are sent as plain-language hints. The user's own words win.
  function buildInstruction() {
    const lines = [prompt.trim(), "", `Post type chosen on screen: ${postTypeLabel(format)}.`, `Tone: ${tone}.`];
    if (platform !== "All Platforms") lines.push(`Main platform: ${platform} (still write every platform's caption).`);
    if (language !== "English") lines.push(`Write all the text in ${language}.`);
    lines.push(...kitLines(kit));
    lines.push("If the request above names a language, that wins over the language chosen on screen.");
    lines.push("Use any link in the request as the main source of facts about what is being promoted.");
    return lines.join("\n");
  }

  async function start() {
    setError(""); setJob(null); setJobId(null); setSendAs(""); setStarting(true);
    try {
      const fd = new FormData();
      fd.append("instruction", buildInstruction());
      fd.append("content_type", ctype);
      fd.append("model", model);
      fd.append("prompt", prompt.trim());          // the user's own words: counts and length are read from these
      fd.append("post_format", format);
      fd.append("image_model", imageModel);
      fd.append("video_model", videoModel);
      if (plan) fd.append("options", JSON.stringify(plan));      // exactly what the box on screen shows
      if (template) fd.append("template_id", String(template.id));
      files.forEach((f) => fd.append("files", f));
      const { id } = await api<{ id: number }>("/jobs", { method: "POST", body: fd });
      startedRef.current = id;
      setJobId(id);
      setRtab("preview");
      loadJobs(); reloadCredits();
    } catch (e) {
      setError((e as Error).message);
      reloadMine();
    } finally {
      setStarting(false);
    }
  }

  // A post that was not finished: the same request once more, without typing it again
  async function again(fromPictures: boolean) {
    if (!job) return;
    setAsking(true); setError("");
    try {
      const { id } = await api<{ id: number }>(`/jobs/${job.id}/again`, { method: "POST", body: JSON.stringify({ from_pictures: fromPictures }) });
      startedRef.current = id;
      setJob(null); setJobId(id); loadJobs();
    } catch (e) { setError((e as Error).message); } finally { setAsking(false); }
  }

  async function choosePost(ids: number[]) {
    if (!job) return;
    const before = job.selected_asset_ids;
    setPicking(true); setError("");
    setJob({ ...job, selected_asset_ids: ids });
    try {
      await api(`/jobs/${job.id}/selection`, { method: "PUT", body: JSON.stringify({ asset_ids: ids }) });
      loadJobs();
    } catch (e) {
      setJob((j) => (j ? { ...j, selected_asset_ids: before } : j));
      setError((e as Error).message);
    } finally { setPicking(false); }
  }

  function clearAll() {
    voiceBase.current = null;
    setTab("create"); setFormat(""); setPlan(null); setPrompt(""); setFiles([]); setError(""); setJob(null); setJobId(null);
    topRef.current?.scrollIntoView({ behavior: "smooth" });
    setTimeout(() => ideaRef.current?.focus({ preventScroll: true }), 80);      // ready to write the next idea
  }

  function openJob(id: number) {
    setTab("create"); setError(""); setJob(null); setSendAs(""); setJobId(id); setRtab("preview");
    topRef.current?.scrollIntoView({ behavior: "smooth" });
  }

    async function sendForApproval() {
    if (!jobId) return;
    setAsking(true);
    try {
      await api(`/jobs/${jobId}/submit`, { method: "POST", body: JSON.stringify({ post_format: readyType(chosen, sendAs) }) });
      setAsk(false);
      setJob(await api<Job>(`/jobs/${jobId}`));
      loadJobs(); reloadCredits();
    } catch (e) {
      setAsk(false);
      setError((e as Error).message);
      reloadMine();
    } finally {
      setAsking(false);
    }
  }

  const working = starting || job?.status === "generating";
  const hint = types.find((t) => t.key === ctype)?.hint ?? "";
  const chosen = job ? chosenAssets(job.assets, job.selected_asset_ids) : [];
  const moving = ["instagram", "youtube", "tiktok"].includes(pplat);     // with a picture AND the video chosen, these get the video
  const shownVideo = chosen.find((a) => a.kind === "video");
  const shownImages = chosen.filter((a) => a.kind === "image");
  const sideVideo = shownVideo && (moving || !shownImages.length) ? shownVideo : null;
  const sideReel = !shownImages.length ? shownVideo : undefined;       // the video as it will be sent
  const canPick = !!job && ["draft", "rejected"].includes(job.status);
  const understood = job?.steps.find((x) => x.output?.understood && Object.keys(x.output.understood).length)?.output?.understood;
  const captionFor = job ? (job.copy_by_platform[pplat] ?? job.description ?? "") : "";

  const filtered = useMemo(() => jobs.filter((j) => {
    const text = `${j.seo_title ?? ""} ${j.instruction}`.toLowerCase();
    if (search && !text.includes(search.toLowerCase())) return false;
    if (statusF !== "all" && j.status !== statusF) return false;
    if (platF !== "all" && j.scheduled_platform !== platF && !j.results.some((r) => r.platform === platF)) return false;
    switch (kind) {
      case "posts": return !!j.seo_title;
      case "images": return j.images > 0 && !j.has_video;
      case "videos": return j.has_video;
      case "reels": return j.has_video && ["reel", "short"].includes(j.post_format ?? "");
      case "carousels": return j.post_format === "carousel";
      default: return true;
    }
  }), [jobs, search, statusF, platF, kind]);

  const libraryUI = (
    <section className="sf-panel mt-3 p-4">
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <h2 className="mr-2 flex items-center gap-2 text-lg font-bold">
          <FolderOpen className="h-5 w-5 text-purple-300" /> My Content Library <span className="font-normal text-violet-200/70">({jobs.length})</span>
        </h2>
        <div className="relative min-w-[190px] max-w-xs flex-1">
          <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-violet-200/60" />
          <input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search content…"
            className="h-9 w-full rounded-lg border border-violet-400/40 bg-white/5 pl-9 pr-3 text-sm outline-none focus:border-cyan-300" />
        </div>
        <div className="flex flex-wrap gap-1">
          {KINDS.map((k) => (
            <button key={k.key} type="button" onClick={() => setKind(k.key)}
              className={`rounded-full px-3 py-1 text-xs ${kind === k.key ? "sf-nav-active" : "border border-violet-400/30 text-violet-200/80 hover:bg-white/5"}`}>
              {k.label}
            </button>
          ))}
        </div>
        <div className="ml-auto flex gap-2">
          <select value={platF} onChange={(e) => setPlatF(e.target.value)} aria-label="Posted or planned on" className={`${sel} h-9 w-36`}>
            <option value="all" className={opt}>All Platforms</option>
            {Object.entries(PLATFORM_BRAND).map(([l, k]) => <option key={k} value={k} className={opt}>{l}</option>)}
          </select>
          <select value={statusF} onChange={(e) => setStatusF(e.target.value)} className={`${sel} h-9 w-40`}>
            <option value="all" className={opt}>All Status</option>
            {Object.entries(BADGE).map(([k, v]) => <option key={k} value={k} className={opt}>{v.label}</option>)}
          </select>
        </div>
      </div>

      {filtered.length === 0 ? (
        <p className="py-6 text-center text-sm text-violet-200/70">{jobs.length === 0 ? "No content yet. Create your first one above." : "Nothing matches these filters."}</p>
      ) : (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4 2xl:grid-cols-6">
                    {filtered.map((j) => {
            const b = badgeOf(j);
            return (
              <div key={j.id} className="relative rounded-xl border border-violet-400/30 bg-white/5 transition hover:border-fuchsia-400/70">
                <button type="button" onClick={() => openJob(j.id)} className="block w-full overflow-hidden rounded-xl text-left">
                  <div className="relative aspect-video bg-gradient-to-br from-purple-700/60 to-cyan-600/40">
                    {j.thumb && (
                      <img src={`/api/assets/${j.thumb}/file`} alt="" className="h-full w-full object-cover"
                        onError={(e) => { e.currentTarget.style.display = "none"; }} />
                    )}
                    {j.has_video && <Film className="absolute left-2 top-2 h-4 w-4 drop-shadow" />}
                    <div className="absolute inset-x-0 bottom-0 line-clamp-2 bg-gradient-to-t from-black/85 to-transparent p-2 text-xs font-semibold leading-tight">
                      {titleOf(j)}
                    </div>
                  </div>
                  <div className="flex items-center justify-between px-2 py-1.5">
                    <span className={`rounded-full px-2 py-0.5 text-[11px] ${b.cls}`}>{b.label}{j.status === "generating" && <> <Ticking base={j.elapsed} /></>}</span>
                    <span className="text-[10px] text-violet-200/50">
                      {new Date(j.created_at).toLocaleDateString("en-GB", { day: "numeric", month: "short" })}
                    </span>
                  </div>
                </button>
                <div className="absolute right-2 top-2 z-10">
                  <ContentActions variant="card" job={{ id: j.id, status: j.status, title: j.seo_title }}
                    onChanged={afterChange} onDeleted={afterDelete} />
                </div>
              </div>
            );
          })}
        </div>
      )}
    </section>
  );

  if (mine?.content_frozen) return <ContentFrozen mine={mine} onAsked={reloadMine} />;

  return (
    <div className="pb-4">
      <ApprovalPrompt open={ask && !!job && (!job.assets.length || chosen.length > 0)} busy={asking} ready={!!readyType(chosen, sendAs)}
        onOk={sendForApproval} onCancel={() => setAsk(false)}>
        {job && <SendAs jobId={job.id} chosen={chosen} value={sendAs} onChange={setSendAs} onReel={async () => setJob(await api<Job>(`/jobs/${job.id}`))} />}
        {sideReel && <video controls playsInline src={`/api/assets/${sideReel.id}/file`} className="mx-auto mt-3 max-h-64 rounded-xl bg-black" />}
      </ApprovalPrompt>
      <ContentChoicePrompt open={choose}
        onNormal={() => { setChoose(false); setRtab("preview"); setAsk(true); }}
        onViral={() => { setChoose(false); if (jobId) router.push(`/app/viral?job=${jobId}`); }}
        onClose={() => setChoose(false)} />
      <div ref={topRef} className="sf-panel mb-3 flex flex-wrap items-center justify-between gap-3 px-5 py-3">
        <div className="flex items-center gap-3">
          <span className="grid h-11 w-11 place-items-center rounded-xl border border-violet-400/40 bg-white/5">
            <FileText className="h-6 w-6 text-purple-300" />
          </span>
          <div>
            <h1 className="text-2xl font-bold leading-tight">Content Studio</h1>
            <p className="text-sm text-violet-200/70">Create, manage and approve AI-powered content for your social media platforms.</p>
          </div>
        </div>
        <button type="button" onClick={clearAll} className="sf-btn flex items-center gap-2 px-4 py-2.5 text-sm">
          <Plus className="h-4 w-4" /> New Content
        </button>
      </div>

      {(mine?.content_strikes ?? 0) > 0 && (
        <p role="alert" className="mb-3 rounded-xl border border-amber-400/40 bg-amber-400/10 px-4 py-2.5 text-sm text-amber-200">
          Warning {mine!.content_strikes} of {(mine!.content_limit ?? 3) - 1}: ask only for posts about your own business. After the next wrong request this tab is frozen.
        </p>
      )}
      <div className="mb-3"><Credits items={credits} /></div>

      <OtherPosts posts={others.map((j) => ({ id: j.id, title: titleOf(j), elapsed: j.elapsed, queued: j.gen_state === "queued" }))}
        onOpen={openJob} onDone={() => { loadJobs(); reloadCredits(); }} />

      <div className="sf-panel mb-3 flex flex-wrap gap-1 p-1.5">
        {TABS.map(({ key, label, Icon }) => (
          <button key={key} type="button" onClick={() => setTab(key)}
            className={`flex items-center gap-2 rounded-xl px-4 py-2 text-sm transition ${tab === key ? "sf-nav-active text-white" : "text-violet-200/80 hover:bg-white/5"}`}>
            <Icon className="h-4 w-4" /> {label}
          </button>
        ))}
      </div>

      {tab === "library" && libraryUI}

      {tab === "templates" && <TemplatesTab onUse={(id) => { loadTemplate(id, true); setTab("create"); }} />}
      {tab === "brand" && <BrandTab kit={kit} onSaved={(k) => { setKit(k); setTone(k.tone); setLanguage(k.language); }} />}
      {tab === "ideas" && <IdeasTab onUse={(i) => { setPrompt(i.prompt); setFormat(isPostType(i.format) ? i.format : ""); setTab("create"); }} />}
      {tab === "bulk" && <BulkTab kit={kit} onMade={() => { loadJobs(); reloadCredits(); reloadMine(); setKind("all"); }} />}
      {tab === "bulk" && libraryUI}

      {tab === "create" && (
        <>
          <div className="grid gap-3 lg:grid-cols-[minmax(340px,430px)_1fr]">
            {/* ---------- AI Content Creator ---------- */}
            <section className="sf-panel self-start p-4">
              <h2 className="mb-3 flex items-center gap-2 text-lg font-bold">
                <Sparkles className="h-5 w-5 text-purple-300" /> AI Content Creator
              </h2>

              <div className="mb-3"><PostTypePicker value={format} onChange={setFormat} /></div>
              <p className="mb-3 text-xs text-violet-200/80">
                Write one simple sentence in your own language. Example: “five images of our new villas” or “a 10 second video”. For a video you can also write your own script, one line for each scene. The box below shows what the agent will make.
              </p>

              <label className="mb-1 block text-xs text-violet-200/80">Content type</label>
              <select value={ctype} onChange={(e) => setCtype(e.target.value)} className={sel}>
                {types.map((t) => <option key={t.key} value={t.key} className={opt}>{t.label}</option>)}
              </select>

              <label className="mb-1 mt-3 block text-xs text-violet-200/80">Describe your content idea <span className="text-red-300">*</span></label>
              <div onDragOver={(e) => { e.preventDefault(); setDragging(true); }} onDragLeave={() => setDragging(false)} onDrop={onDrop}
                className={`rounded-xl border bg-white/5 focus-within:border-cyan-300 ${dragging ? "border-cyan-300 bg-cyan-400/10" : "border-violet-400/40"}`}>
                <textarea
                  ref={ideaRef}
                  value={prompt}
                  maxLength={MAX_PROMPT}
                  onChange={(e) => setPrompt(e.target.value)}
                  onPaste={onPaste}
                  placeholder={hint ? `Example: ${hint}` : "Describe what you want, in a sentence or two."}
                  className="h-32 w-full resize-none bg-transparent p-3 text-sm outline-none"
                />
                {files.length > 0 && (
                  <div className="flex flex-wrap items-end gap-2 px-3 pb-2">
                    {files.map((f, i) => previews[i] ? (
                      <div key={i} className="group relative h-16 w-16 overflow-hidden rounded-lg border border-violet-400/40 bg-black/30" title={f.name}>
                        <img src={previews[i]} alt={f.name} className="h-full w-full object-cover" />
                        <button type="button" aria-label="Remove picture" onClick={() => setFiles(files.filter((_, j) => j !== i))}
                          className="absolute right-0.5 top-0.5 grid h-5 w-5 place-items-center rounded-full bg-black/70 text-white hover:bg-red-500">
                          <X className="h-3 w-3" />
                        </button>
                      </div>
                    ) : (
                      <span key={i} className="flex h-9 items-center gap-1 rounded-lg bg-purple-600/30 py-1 pl-2 pr-1 text-xs" title={f.name}>
                        <FileText className="h-3.5 w-3.5" />
                        <span className="max-w-[9rem] truncate">{f.name}</span>
                        <button type="button" aria-label="Remove attachment" onClick={() => setFiles(files.filter((_, j) => j !== i))}
                          className="rounded-full p-0.5 hover:bg-white/20"><X className="h-3 w-3" /></button>
                      </span>
                    ))}
                  </div>
                )}
                <div className="flex items-center gap-3 border-t border-violet-400/20 px-3 py-2">
                  <button type="button" onClick={() => fileRef.current?.click()} aria-label="Add files or pictures"
                    className="grid h-8 w-8 shrink-0 place-items-center rounded-full border border-violet-400/50 hover:bg-white/10">
                    <Plus className="h-4 w-4" />
                  </button>
                  <VoiceButton language={language} disabled={working} onText={onVoice} onError={setError} />
                  <span className="flex-1 text-[11px] text-violet-200/60">Add or drop files, paste a picture (Ctrl+V), speak with the mic, or paste links.</span>
                  <span className="text-[11px] text-violet-200/60">{prompt.length}/{MAX_PROMPT}</span>
                </div>
              </div>
              <input ref={fileRef} type="file" multiple accept="image/*,.pdf,.txt,.md,.csv" className="hidden"
                onChange={(e) => { addFiles(Array.from(e.target.files ?? [])); e.target.value = ""; }} />

              <div className="mt-3 grid grid-cols-3 gap-2">
                <div>
                  <label className="mb-1 block text-xs text-violet-200/80">Content Tone</label>
                  <select value={tone} onChange={(e) => setTone(e.target.value)} className={sel}>
                    {TONES.map((t) => <option key={t} className={opt}>{t}</option>)}
                  </select>
                </div>
                <div>
                  <label className="mb-1 block text-xs text-violet-200/80">Target Platform</label>
                  <select value={platform} onChange={(e) => { setPlatform(e.target.value); if (PLATFORM_BRAND[e.target.value]) setPplat(PLATFORM_BRAND[e.target.value]); }} className={sel}>
                    {PLATFORM_OPTS.map((t) => <option key={t} className={opt}>{t}</option>)}
                  </select>
                </div>
                <div>
                  <label className="mb-1 block text-xs text-violet-200/80">Language</label>
                  <select value={language} onChange={(e) => setLanguage(e.target.value)} className={sel}>
                    {LANGS.map((t) => <option key={t} className={opt}>{t}</option>)}
                  </select>
                </div>
              </div>

              <button type="button" onClick={() => setAdvanced(!advanced)}
                className="mt-3 flex w-full items-center justify-between rounded-lg border border-violet-400/30 bg-white/5 px-3 py-2 text-sm hover:bg-white/10">
                <span className="flex items-center gap-2"><SlidersHorizontal className="h-4 w-4" /> Advanced Options</span>
                <ChevronRight className={`h-4 w-4 transition ${advanced ? "rotate-90" : ""}`} />
              </button>
              {advanced && (
                <div className="mt-2 rounded-lg border border-violet-400/20 bg-white/5 p-3">
                  <label className="mb-1 block text-xs text-violet-200/80">Text model (writes the SEO title, description, hashtags and captions)</label>
                  <select value={model} onChange={(e) => setModel(e.target.value)} className={sel}>
                    <option value="auto" className={opt}>Auto (recommended)</option>
                    {models.map((m) => <option key={m.id} value={m.id} className={opt}>{m.label}</option>)}
                  </select>
                  <MediaModelPicker imageModel={imageModel} videoModel={videoModel} onImage={setImageModel} onVideo={setVideoModel} />
                </div>
              )}

              {template && (
                <p className="mt-3 flex items-center justify-between gap-2 rounded-lg border border-purple-400/30 bg-purple-500/10 px-3 py-2 text-xs text-purple-200">
                  <span>Template: <b>{template.name}</b></span>
                  <button type="button" onClick={() => setTemplate(null)} className="underline">Remove</button>
                </p>
              )}
              <MediaPlan prompt={prompt} format={format} contentType={ctype} plan={plan} onPlan={setPlan} />
              {error && <p role="alert" className="mt-3 rounded-lg bg-red-500/15 px-3 py-2 text-sm text-red-300">{error}</p>}

              <div className="mt-3 grid grid-cols-[1fr_auto] gap-2">
                <button type="button" onClick={start} disabled={working || !format || prompt.trim().length < 5 || needsVoiceLanguage(plan)}
                  className="sf-btn flex h-11 items-center justify-center gap-2 text-sm">
                  <Sparkles className="h-4 w-4" /> {working ? <>Agent is working… <Ticking base={job?.elapsed} /></> : !format ? "Choose the type first" : needsVoiceLanguage(plan) ? "Choose the voice language" : "Generate Content"}
                </button>
                {job?.status === "generating" ? (
                  <span className="flex items-center"><CancelPost jobId={job.id} onDone={() => { afterChange(); reloadCredits(); }} /></span>
                ) : <button type="button" onClick={clearAll}
                  className="flex h-11 items-center gap-2 rounded-xl border border-violet-400/40 bg-white/5 px-5 text-sm hover:bg-white/10">
                  <RefreshCw className="h-4 w-4" /> Clear
                </button>}
              </div>
            </section>

            {/* ---------- Generated content + platform previews ---------- */}
            <div className="grid gap-3 xl:grid-cols-[1fr_290px]">
              <section className="sf-panel p-4">
                <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                  <h2 className="flex items-center gap-2 text-lg font-bold">
                    <Sparkles className="h-5 w-5 text-purple-300" /> AI Generated Content
                    {job?.status === "pending_approval" && <CheckCircle2 className="h-5 w-5 text-emerald-400" />}
                  </h2>
                  <div className="flex gap-2 text-xs">
                    {job?.seo_title && ["draft", "rejected", "pending_approval"].includes(job.status) && (
                      <button type="button" onClick={() => router.push(`/app/viral?job=${job.id}`)} title="Top 10 viral ideas for this post"
                        className="flex items-center gap-1.5 rounded-lg border border-orange-400/50 bg-orange-500/10 px-3 py-1.5 hover:bg-orange-500/20">
                        <Flame className="h-3.5 w-3.5 text-orange-300" /> Viral ideas
                      </button>
                    )}
                    <button type="button" onClick={start} disabled={working || !format || prompt.trim().length < 5 || needsVoiceLanguage(plan)} title="Runs the idea on the left again"
                      className="flex items-center gap-1.5 rounded-lg border border-violet-400/40 bg-white/5 px-3 py-1.5 hover:bg-white/10 disabled:opacity-50">
                      <RefreshCw className="h-3.5 w-3.5" /> Regenerate
                    </button>
                    <details className="relative">
                      <summary className={`flex list-none items-center gap-1.5 rounded-lg border border-violet-400/40 bg-white/5 px-3 py-1.5 ${job && job.assets.length ? "cursor-pointer hover:bg-white/10" : "pointer-events-none opacity-50"}`}>
                        <Download className="h-3.5 w-3.5" /> Download
                      </summary>
                      <div className="sf-panel absolute right-0 z-10 mt-1 w-40 p-1 text-sm">
                        {job?.assets.map((a, i) => (
                          <a key={a.id} href={`/api/assets/${a.id}/file?download=1`}
                            className="block rounded px-3 py-1.5 hover:bg-white/10">
                            {a.kind === "video" ? "Video" : `Image ${job.assets.filter((x) => x.kind === "image").findIndex((x) => x.id === a.id) + 1}`}
                          </a>
                        ))}
                      </div>
                    </details>
                    {job && (
                      <ContentActions job={{ id: job.id, status: job.status, title: job.seo_title }}
                        onChanged={afterChange} onDeleted={afterDelete} />
                    )}
                  </div>
                </div>

                {job?.status === "generating" && (
                  <MakingBar jobId={job.id} elapsed={job.elapsed} usual={job.usual_seconds} onDone={() => { afterChange(); reloadCredits(); }}
                    waiting={job.gen_state !== "queued" ? "" : job.waiting_before ? `Your post is in the queue, ${job.waiting_before} before it.` : "Your post is in the queue. It starts in a moment."} />
                )}

                {!job && <p className="py-10 text-center text-sm text-violet-200/70">Nothing yet. Describe your idea, then press Generate Content.</p>}

                {job && (
                  <>
                    <details open={job.status === "generating" || job.status === "failed"} className="mb-3 rounded-lg border border-violet-400/20 bg-white/5 p-3">
                      <summary className="cursor-pointer text-sm font-semibold">Agent progress{job.post_code ? ` · Posting ID: ${job.post_code}` : ""}{job.status !== "generating" && job.elapsed !== null ? ` · Took ${clock(job.elapsed)}` : ""}</summary>
                      <ul className="mt-2 space-y-2 text-sm">
                        {job.steps.map((s) => (
                          <li key={s.id}>
                            {ICON[s.status]} {STEP_LABEL[s.tool_name] ?? s.tool_name}
                            {s.seconds !== null && (s.status === "running" || s.seconds > 0) && <span className="ml-2 text-xs text-violet-200/70"><Ticking base={s.seconds} running={s.status === "running"} /></span>}
                            {s.output?.error && <div className="ml-6 text-xs text-red-300">{s.output.error}</div>}
                            {s.output?.summary && <div className="ml-6 text-xs text-cyan-200/80">{s.output.summary}</div>}
                          </li>
                        ))}
                      </ul>
                    </details>
                    {understood && (
                      <p className="mb-3 rounded-lg border border-violet-400/20 bg-white/5 px-3 py-2 text-xs text-violet-100/90">
                        <b>What the agent understood:</b> {Object.entries(understood).map(([k, v]) => `${k}: ${v}`).join(" · ")}
                      </p>
                    )}
                    {job.status !== "generating" && (
                      <p className={`mb-3 rounded-lg px-3 py-2 text-sm ${job.status === "failed" && job.gen_state !== "cancelled" ? "bg-red-500/15 text-red-300" : "bg-amber-400/10 text-amber-300"}`}>
                        {statusText(job)}
                      </p>
                    )}
                    {job.status === "failed" && (
                      <div className="mb-3 flex flex-wrap gap-2">
                        <button type="button" disabled={asking} onClick={() => again(false)} className="sf-btn px-4 py-2 text-sm">Try again</button>
                        {["reel", "short", "video"].includes(job.post_format ?? "") && (
                          <button type="button" disabled={asking} onClick={() => again(true)} title="Your pictures with movement, words and sound. It needs no video service."
                            className="rounded-xl border border-violet-400/50 bg-white/10 px-4 py-2 text-sm hover:bg-white/15 disabled:opacity-50">Make it from moving pictures</button>
                        )}
                      </div>
                    )}

                    <div className="mb-3 flex flex-wrap gap-1 rounded-xl border border-violet-400/25 bg-white/5 p-1 text-xs">
                      {([["preview", "Post Preview"], ["caption", "Caption"], ["hashtags", "Hashtags"], ["variations", "Platform Variations"]] as const).map(([k, l]) => (
                        <button key={k} type="button" onClick={() => setRtab(k)}
                          className={`rounded-lg px-3 py-1.5 ${rtab === k ? "sf-nav-active text-white" : "text-violet-200/80 hover:bg-white/5"}`}>{l}</button>
                      ))}
                    </div>

                    {!job.seo_title && <p className="text-sm text-violet-200/70">The content appears here as the agent finishes each step.</p>}

                    {job.seo_title && rtab === "preview" && (
                      <div className="space-y-3">
                        <MediaChooser assets={job.assets} selected={job.selected_asset_ids} locked={!canPick} busy={picking} onChange={choosePost} />
                        {canPick && job.assets.length > 0 && (
                          <button type="button" disabled={!chosen.length || picking} onClick={() => (job.status === "draft" && !job.from_viral ? setChoose(true) : setAsk(true))} className="sf-btn w-full py-2.5 text-sm">
                            {chosen.length ? "Continue with this" : "Select what to post first"}
                          </button>
                        )}
                        {job.from_viral && job.status === "draft" && (
                          <button type="button" onClick={() => router.push(`/app/viral?job=${job.id}`)} className="text-xs text-violet-200/70 underline hover:text-white">Viral ideas for this post (optional)</button>
                        )}
                        <div>
                          <div className="text-xs text-violet-200/70">SEO title</div>
                          <div className="text-lg font-bold">{job.seo_title}</div>
                        </div>
                        <div>
                          <div className="text-xs text-violet-200/70">Description</div>
                          <p className="whitespace-pre-wrap text-sm">{job.description}</p>
                        </div>
                        {(job.keywords?.length ?? 0) > 0 && (
                          <div>
                            <div className="text-xs text-violet-200/70">Keywords</div>
                            <div className="mt-1 flex flex-wrap gap-1.5">
                              {job.keywords!.map((k) => <span key={k} className="rounded-full bg-white/10 px-2.5 py-0.5 text-xs">{k}</span>)}
                            </div>
                          </div>
                        )}
                        {job.hashtags.length > 0 && (
                          <div>
                            <div className="text-xs text-violet-200/70">Hashtags</div>
                            <p className="mt-1 text-sm text-cyan-200">{job.hashtags.join(" ")}</p>
                          </div>
                        )}
                      </div>
                    )}
                    {job.seo_title && rtab === "caption" && (
                      <div>
                        <div className="mb-1 text-xs text-violet-200/70">Caption for {pplat === "x" ? "X" : pplat.charAt(0).toUpperCase() + pplat.slice(1)}</div>
                        <p className="whitespace-pre-wrap rounded-xl border border-violet-400/20 bg-white/5 p-3 text-sm">{captionFor}</p>
                      </div>
                    )}
                    {job.seo_title && rtab === "hashtags" && (
                      <div className="flex flex-wrap gap-2">
                        {job.hashtags.map((h) => <span key={h} className="rounded-full bg-purple-600/30 px-3 py-1 text-sm text-cyan-200">{h}</span>)}
                      </div>
                    )}
                    {job.seo_title && rtab === "variations" && (
                      <div className="space-y-3">
                        {BRANDS.map((b) => (
                          <div key={b} className="rounded-xl border border-violet-400/20 bg-white/5 p-3">
                            <div className="mb-1 flex items-center gap-2 text-sm font-semibold"><BrandLogo brand={b} size={22} /><span className="capitalize">{b === "x" ? "X" : b}</span></div>
                            <p className="whitespace-pre-wrap text-sm">{job.copy_by_platform[b]}</p>
                          </div>
                        ))}
                      </div>
                    )}
                  </>
                )}
              </section>

              <section className="sf-panel self-start p-4">
                <h3 className="mb-3 flex items-center gap-2 font-bold"><Megaphone className="h-4 w-4 text-purple-300" /> Platform Previews</h3>
                <div className="mb-3 flex flex-wrap gap-2">
                  {BRANDS.map((b) => (
                    <button key={b} type="button" aria-label={b} onClick={() => setPplat(b)}
                      className={`rounded-xl p-0.5 transition ${pplat === b ? "ring-2 ring-fuchsia-400" : "opacity-70 hover:opacity-100"}`}>
                      <BrandLogo brand={b} size={36} />
                    </button>
                  ))}
                </div>
                {job?.seo_title ? (
                  <div className="overflow-hidden rounded-xl bg-white text-slate-900">
                    <div className="flex items-center gap-2 px-3 py-2">
                      <BrandLogo brand={pplat} size={26} />
                      <div className="text-xs font-semibold">{mine?.active?.[0]?.name ?? "Your business"}{shownImages.length > 1 && !sideVideo ? ` · ${shownImages.length} pictures` : ""}</div>
                    </div>
                    {sideVideo ? (
                      <video controls key={sideVideo.id} src={`/api/assets/${sideVideo.id}/file`} className="w-full" />
                    ) : shownImages.length ? (
                      <div className="flex snap-x snap-mandatory overflow-x-auto">
                        {shownImages.map((a) => <img key={a.id} src={`/api/assets/${a.id}/file`} alt="Selected for posting" className="w-full shrink-0 snap-center" />)}
                      </div>
                    ) : (
                      <div className="grid aspect-square place-items-center bg-slate-200 p-4 text-center text-xs text-slate-600">{job.assets.length ? "Click a picture or the video to see it here." : "The media appears here when it is ready."}</div>
                    )}
                    <div className="space-y-1 px-3 py-2 text-xs">
                      <p className="line-clamp-6 whitespace-pre-wrap">{captionFor}</p>
                      <p className="text-blue-600">{job.hashtags.join(" ")}</p>
                    </div>
                  </div>
                ) : (
                  <p className="text-sm text-violet-200/70">The preview appears after the agent writes the copy.</p>
                )}
              </section>
            </div>
          </div>

          {libraryUI}
        </>
      )}
    </div>
  );
}

