"use client";
// Run one post from idea to approval on a canvas. The boxes are switches: turn pictures, video, a date and platforms on or off.
import "@xyflow/react/dist/style.css";
import Link from "next/link";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ReactFlow, Background, Controls, Handle, Position, useNodesState, type Edge, type Node, type NodeProps } from "@xyflow/react";
import { CalendarClock, CheckCircle2, Clock, Cpu, Film, FileText, Hash, Image as ImageIcon, Loader2, MinusCircle, Play, Save, Send, UserCheck, XCircle } from "lucide-react";
import { BrandLogo, type Brand } from "@/components/BrandLogo";
import { VOICES, newPostForm, type Kit } from "@/components/ContentExtras";
import { ContentFrozen, useMyBusiness } from "@/components/ContentFrozen";
import { Credits, useCredits } from "@/components/Credits";
import { MakingBar, Ticking } from "@/components/MakingPost";
import { MediaChooser, type Asset } from "@/components/MediaChooser";
import { PostTypePicker } from "@/components/PostTypePicker";
import { SendDialog } from "@/components/SendDialog";
import { api } from "@/lib/api";
import type { PostType } from "@/lib/postTypes";

type Status = "idle" | "running" | "done" | "failed" | "waiting" | "off";
type Step = { id: number; tool_name: string; status: "running" | "done" | "failed"; seconds: number | null; output: { error?: string; summary?: string } | null };
type Job = {
  id: number; status: string; seo_title: string | null; description: string | null; hashtags: string[]; steps: Step[]; assets: Asset[];
  selected_asset_ids: number[]; gen_state: string | null; waiting_before: number; elapsed: number | null; usual_seconds?: number | null; scheduled_at: string | null;
};
type Setup = { topic: string; images: number; video: boolean; seconds: number; date: string; place: string; model: string; kind: PostType | ""; voice: string };
const FIRST: Setup = { topic: "", images: 1, video: false, seconds: 10, date: "", place: "all", model: "auto", kind: "", voice: "" };

const ICONS = { input: FileText, content: Cpu, images: ImageIcon, video: Film, caption: Hash, approval: UserCheck, date: CalendarClock, publish: Send };
type Id = keyof typeof ICONS;
const BOXES: [Id, string, number, number, string][] = [
  ["input", "Your idea", 0, 130, "Write what the post is about."], ["content", "AI writer", 190, 130, "Understands the idea and plans the post."],
  ["images", "Pictures", 380, 0, "How many pictures to make."], ["video", "Video", 380, 130, "One real AI video."], ["caption", "Captions", 380, 260, "Title, description, hashtags and a caption for each platform."],
  ["approval", "Admin approval", 570, 130, "Nothing is posted before your admin approves."], ["date", "Date and time", 760, 130, "Leave it empty to post right after approval."],
  ["publish", "Posting", 950, 130, "The agent posts to your connected accounts."],
];
const PLACES: [string, Brand][] = [["Instagram", "instagram"], ["Facebook", "facebook"], ["YouTube", "youtube"], ["LinkedIn", "linkedin"], ["X (Twitter)", "x"], ["TikTok", "tiktok"]];
const START: Node[] = [
  ...BOXES.map(([id, label, x, y]): Node => ({ id, type: "step", position: { x, y }, data: { label } })),
  ...PLACES.map(([label, brand], i): Node => ({ id: `p-${brand}`, type: "platform", position: { x: 1140, y: -55 + i * 70 }, data: { label, brand } })),
];
const edge = (s: string, t: string): Edge => ({ id: `${s}-${t}`, source: s, target: t });
const EDGES: Edge[] = [edge("input", "content"), edge("content", "images"), edge("content", "video"), edge("content", "caption"), edge("images", "approval"),
  edge("video", "approval"), edge("caption", "approval"), edge("approval", "date"), edge("date", "publish"), ...PLACES.map(([, b]) => edge("publish", `p-${b}`))];
const MARK: Record<Status, [typeof Clock | null, string, string]> = {
  idle: [null, "", "Ready"], running: [Loader2, "animate-spin text-cyan-300", "Working"], done: [CheckCircle2, "text-emerald-400", "Done"],
  failed: [XCircle, "text-red-400", "Failed"], waiting: [Clock, "text-amber-300", "Waiting"], off: [MinusCircle, "text-slate-400", "Off"],
};
const SAY: Record<string, string> = { read_inputs: "Read your idea", watch_viral: "Watched the viral post", plan_content: "Understood the request", write_copy: "Wrote the text", generate_image: "Made a picture", generate_video: "Made the video", add_sound: "Added sound", submit_for_approval: "Saved the draft", agent_error: "The agent had a problem" };

function StepNode({ id, data, selected }: NodeProps) {
  const d = data as unknown as { label: string; status?: Status; note?: string };
  const Icon = ICONS[id as Id];
  const [Mark, cls] = MARK[d.status ?? "idle"];
  return (
    <div className={`relative w-36 cursor-pointer rounded-xl border bg-[#0e1f3d] px-2 py-3 text-center text-xs text-white ${d.status === "off" ? "border-dashed border-slate-400/60 opacity-60" : d.status === "failed" ? "border-red-400" : "border-violet-400/60"} ${selected ? "outline outline-2 outline-cyan-300" : ""}`}>
      <Handle type="target" position={Position.Left} className="!border-0 !bg-cyan-300" />
      <Icon className="mx-auto mb-1 h-6 w-6 text-cyan-200" /><b>{d.label}</b><div>{d.note}</div>
      {Mark && <Mark className={`absolute -right-2 -top-2 h-5 w-5 rounded-full bg-[#0e1f3d] ${cls}`} />}
      <Handle type="source" position={Position.Right} className="!border-0 !bg-cyan-300" />
    </div>
  );
}
function PlatformNode({ data }: NodeProps) {
  const d = data as unknown as { label: string; brand: Brand; on?: boolean; picked?: boolean };
  return (
    <div className={`flex w-48 cursor-pointer items-center gap-2 rounded-xl border bg-[#0e1f3d] px-2 py-2 text-xs text-white ${d.picked ? "border-emerald-400" : "border-slate-500/60 opacity-75"}`}>
      <Handle type="target" position={Position.Left} className="!border-0 !bg-cyan-300" /><BrandLogo brand={d.brand} size={26} />
      <span>{d.label}<br /><span style={{ color: d.on ? "#6ee7b7" : "#fde68a" }}>{d.on ? (d.picked ? "Will post here" : "Connected, off") : "Not connected"}</span></span>
    </div>
  );
}
const nodeTypes = { step: StepNode, platform: PlatformNode };

export default function WorkflowPage() {
  const [nodes, setNodes, onNodesChange] = useNodesState<Node>(START);
  const [selected, setSelected] = useState("input");
  const [set, setSet] = useState<Setup>(FIRST);
  const [kit, setKit] = useState<Kit | null>(null);
  const [models, setModels] = useState<{ id: string; label: string }[]>([]);
  const [have, setHave] = useState<Record<string, boolean>>({});
  const [videoNote, setVideoNote] = useState("");
  const [jobId, setJobId] = useState<number | null>(null);
  const [job, setJob] = useState<Job | null>(null);
  const [busy, setBusy] = useState(false);
  const [send, setSend] = useState(false);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const { items: credits, reload } = useCredits();
  const { mine, reload: reloadMine } = useMyBusiness();
  const loaded = useRef(false);
  const change = (p: Partial<Setup>) => setSet((s) => ({ ...s, ...p }));

  useEffect(() => {
    if (loaded.current) return;
    loaded.current = true;
    api<Kit>("/me/brand-kit").then(setKit).catch(() => {});
    api<{ id: number; status: string }[]>("/jobs").then((l) => { const now = l.find((j) => j.status === "generating"); if (now) setJobId((open) => open ?? now.id); }).catch(() => {});   // still running after a refresh
    api<{ id: string; label: string }[]>("/models").then(setModels).catch(() => {});
    api<{ platforms: Record<string, boolean>; video: { ready: boolean; detail: string } }>("/agents/status").then((r) => { setHave(r.platforms); setVideoNote(r.video.ready ? "" : r.video.detail); }).catch(() => {});
    api<{ nodes: Node[] }>("/workflows/default").then((w) => {
      const pos = new Map(w.nodes.map((n) => [n.id, n.position]));
      setNodes((all) => all.map((n) => ({ ...n, position: pos.get(n.id) ?? n.position })));
      const saved = w.nodes.find((n) => n.id === "input")?.data as { setup?: Setup } | undefined;
      if (saved?.setup) setSet({ ...FIRST, ...saved.setup, date: "" });
    }).catch(() => {});
  }, [setNodes]);

  const loadJob = useCallback(async () => {
    if (!jobId) return null;
    const j = await api<Job>(`/jobs/${jobId}`);
    setJob(j);
    return j;
  }, [jobId]);
  useEffect(() => {
    if (!jobId) return;
    let stop = false, t: ReturnType<typeof setTimeout>;
    const tick = async () => {
      try { const j = await loadJob(); if (!stop && j && !["published", "failed", "partly_failed", "rejected"].includes(j.status)) t = setTimeout(tick, j.status === "generating" ? 1500 : 8000); if (j && j.status !== "generating") reload(); }
      catch (e) { if (!stop) { setMsg({ ok: false, text: (e as Error).message }); t = setTimeout(tick, 5000); } }
    };
    tick();
    return () => { stop = true; clearTimeout(t); };
  }, [jobId, loadJob, reload]);

  async function run() {
    if (set.topic.trim().length < 5) { setSelected("input"); setMsg({ ok: false, text: "Write your idea first." }); return; }
    if (!set.images && !set.video) { setSelected("images"); setMsg({ ok: false, text: "Switch on pictures or the video." }); return; }
    const kind = set.video ? (set.images ? "post" : set.kind) : set.images > 1 ? "carousel" : "image";
    if (!kind) { setSelected("video"); setMsg({ ok: false, text: "Choose Reel, YouTube Short or Video." }); return; }
    if (set.video && !set.voice) { setSelected("video"); setMsg({ ok: false, text: "Choose the voice language." }); return; }
    const when = set.date ? new Date(set.date) : null;
    if (when && when.getTime() < Date.now() + 60_000) { setSelected("date"); setMsg({ ok: false, text: "Choose a time in the future." }); return; }
    setBusy(true); setMsg(null); setJob(null); setJobId(null);
    try {
      const fd = newPostForm(set.topic, kind, kit, when?.toISOString(), set.voice);
      fd.append("model", set.model);
      fd.append("options", JSON.stringify({ images: set.images, video: set.video, seconds: set.seconds, aspect: "", sound: true, voice_lang: set.voice, edited: true }));
      const { id } = await api<{ id: number }>("/jobs", { method: "POST", body: fd });
      if (when && set.place !== "all") await api(`/jobs/${id}/schedule`, { method: "PUT", body: JSON.stringify({ scheduled_at: when.toISOString(), platform: set.place }) }).catch(() => {});
      setJobId(id); reload();
    } catch (e) { setMsg({ ok: false, text: (e as Error).message }); reloadMine(); }
    finally { setBusy(false); }
  }
  async function save() {
    try {
      await api("/workflows/default", { method: "PUT", body: JSON.stringify({ nodes: nodes.map((n) => (n.id === "input" ? { ...n, data: { ...n.data, setup: set } } : n)), edges: EDGES }) });
      setMsg({ ok: true, text: "Workflow saved." });
    } catch (e) { setMsg({ ok: false, text: (e as Error).message }); }
  }

  const working = busy || job?.status === "generating";
  const status = useMemo<Record<Id, Status>>(() => {
    const of = (tool: string): Status => {
      const list = job?.steps.filter((s) => s.tool_name === tool) ?? [];
      if (list.some((s) => s.status === "running")) return "running";
      if (list.some((s) => s.status === "done")) return "done";
      return list.length ? "failed" : job && job.status !== "generating" ? "off" : "idle";
    };
    const s = job?.status ?? "";
    const out = ["published", "partly_failed"].includes(s);
    return {
      input: job ? "done" : "idle", content: !job ? "idle" : job.steps.length ? (s === "failed" ? "failed" : "done") : "running",
      images: set.images || job?.assets.some((a) => a.kind === "image") ? of("generate_image") : "off", video: set.video || job?.assets.some((a) => a.kind === "video") ? of("generate_video") : "off", caption: job ? of("write_copy") : "idle",
      approval: ["approved", "publishing"].includes(s) || out ? "done" : s === "pending_approval" || s === "draft" ? "waiting" : s === "rejected" ? "failed" : "idle",
      date: !set.date ? "off" : out ? "done" : s === "approved" ? "waiting" : "idle", publish: s === "published" ? "done" : s === "partly_failed" ? "failed" : s === "publishing" ? "running" : "idle",
    };
  }, [job, set]);
  const note: Partial<Record<Id, string>> = { images: set.images ? `${set.images} to make` : "Off", video: set.video ? `${set.seconds} seconds` : "Off", date: set.date ? new Date(set.date).toLocaleString("en-GB", { dateStyle: "medium", timeStyle: "short" }) : "Right after approval" };
  const shown = nodes.map((n) => {
    if (n.type === "step") return { ...n, selected: n.id === selected, data: { ...n.data, status: status[n.id as Id], note: note[n.id as Id] } };
    const b = (n.data as { brand: string }).brand;
    return { ...n, data: { ...n.data, on: !!have[b], picked: !!have[b] && (set.place === "all" || set.place === b) } };
  });

  if (mine?.content_frozen) return <ContentFrozen mine={mine} onAsked={reloadMine} />;
  const box = BOXES.find(([id]) => id === selected) ?? BOXES[7];
  const places = (
    <label className="block text-xs text-violet-200/80">Post on
      <select value={set.place} onChange={(e) => change({ place: e.target.value })} disabled={!set.date} className="sf-input mt-1 h-10 w-full">
        <option value="all">All my accounts</option>{PLACES.map(([l, b]) => <option key={b} value={b}>{l}</option>)}
      </select>
      {!set.date && <span className="mt-1 block">Without a date the post goes to all connected accounts of the business. Set a date to choose one platform.</span>}
    </label>
  );
  return (
    <div className="pb-4">
      <div className="sf-panel mb-3 flex flex-wrap items-center justify-between gap-3 px-5 py-3">
        <div><h1 className="text-2xl font-bold leading-tight">Workflow</h1><p className="text-sm text-violet-200/70">Click a box to set it, then press Run.</p></div>
        <div className="flex flex-wrap items-center gap-2">
          {msg && <span role="status" className={`max-w-md text-sm ${msg.ok ? "text-emerald-300" : "text-red-300"}`}>{msg.text}</span>}
          <button type="button" onClick={save} className="flex h-10 items-center gap-2 rounded-xl border border-violet-400/40 bg-white/5 px-4 text-sm hover:bg-white/10"><Save className="h-4 w-4" /> Save</button>
          <button type="button" onClick={run} disabled={working} className="sf-btn flex h-10 items-center gap-2 px-5 text-sm"><Play className="h-4 w-4" /> {working ? <>Running… <Ticking base={job?.elapsed} /></> : "Run"}</button>
        </div>
      </div>
      <div className="mb-3"><Credits items={credits} /></div>
      <div className="grid gap-3 xl:grid-cols-[1fr_330px]">
        <div className="sf-panel h-[480px] overflow-hidden p-0">
          <ReactFlow nodes={shown} edges={EDGES} nodeTypes={nodeTypes} fitView fitViewOptions={{ padding: 0.08 }} onNodesChange={onNodesChange} nodesConnectable={false} minZoom={0.3} proOptions={{ hideAttribution: true }}
            onNodeClick={(_, n) => { if (n.type === "step") setSelected(n.id); else { setSelected("publish"); if (set.date) change({ place: (n.data as unknown as { brand: string }).brand }); } }}>
            <Background gap={24} /><Controls showInteractive={false} />
          </ReactFlow>
        </div>
        <aside className="sf-panel space-y-3 self-start p-4">
          <div><h2 className="text-lg font-bold">{box[1]}</h2><p className="text-sm text-violet-200/70">{box[4]} {status[box[0]] !== "idle" && <b>{MARK[status[box[0]]][2]}.</b>}</p></div>
          {selected === "input" && <textarea aria-label="Your idea" value={set.topic} onChange={(e) => change({ topic: e.target.value })} maxLength={1500} rows={6} placeholder="Example: our weekend offer for new customers" className="sf-input w-full" />}
          {selected === "content" && (
            <label className="block text-xs text-violet-200/80">AI model
              <select value={set.model} onChange={(e) => change({ model: e.target.value })} className="sf-input mt-1 h-10 w-full"><option value="auto">Auto (best)</option>{models.map((m) => <option key={m.id} value={m.id}>{m.label}</option>)}</select>
            </label>
          )}
          {selected === "images" && <label className="block text-xs text-violet-200/80">Number of pictures (0 switches them off)<input type="number" min={0} max={5} value={set.images} onChange={(e) => change({ images: Math.max(0, Math.min(5, Number(e.target.value))) })} className="sf-input mt-1 h-10 w-full" /></label>}
          {selected === "video" && (
            <>
              <label className="flex items-center justify-between text-sm">Make a video<input type="checkbox" checked={set.video} onChange={(e) => change({ video: e.target.checked })} className="h-5 w-5 accent-cyan-400" /></label>
              {set.video && <label className="mb-3 block text-xs text-violet-200/80">Voice language
                <select value={set.voice} onChange={(e) => change({ voice: e.target.value })} className="sf-input mt-1 h-10 w-full">
                  <option value="">Choose…</option>{Object.entries(VOICES).map(([l, k]) => <option key={k} value={k}>{l}</option>)}
                </select></label>}
              {set.video && <label className="block text-xs text-violet-200/80">Seconds<input type="number" min={4} max={45} value={set.seconds} onChange={(e) => change({ seconds: Number(e.target.value) })} onBlur={() => change({ seconds: Math.max(4, Math.min(45, set.seconds || 10)) })} className="sf-input mt-1 h-10 w-full" /></label>}
              {set.video && !set.images && <PostTypePicker label="This video is a" only={["reel", "short", "video"]} value={set.kind} onChange={(kind) => change({ kind })} />}
              {set.video && set.images > 0 && <p className="text-xs text-violet-200/80">Pictures are on too, so the post is &quot;Images and video&quot;. For a Reel or a Short, set the pictures to 0.</p>}
              {videoNote && <p className="text-sm text-amber-200">{videoNote}</p>}
            </>
          )}
          {selected === "caption" && <p className="text-sm">{job?.seo_title ? <><b>{job.seo_title}</b><br />{job.description}<br /><span className="text-cyan-300">{job.hashtags.join(" ")}</span></> : "The text shows here after the run."}</p>}
          {selected === "approval" && <p className="text-sm">{job?.status === "draft" ? "Look at the result below, choose what to post and send it." : "Your admin gets the post after you send it."}</p>}
          {selected === "date" && <><label className="block text-xs text-violet-200/80">Date and time<input type="datetime-local" value={set.date} onChange={(e) => change({ date: e.target.value })} className="sf-input mt-1 h-10 w-full" /></label>{places}{set.date && <button type="button" onClick={() => change({ date: "" })} className="text-sm text-cyan-300 underline">Remove the date</button>}</>}
          {selected === "publish" && <>{places}<Link href="/app/integrations" className="block text-sm text-cyan-300 underline">Connect accounts</Link></>}
        </aside>
      </div>
      {job && (
        <div className="mt-3 grid gap-3 lg:grid-cols-[1fr_1.4fr]">
          <section className="sf-panel p-4">
            <h2 className="mb-2 font-bold">Steps</h2>
            {job.status === "generating" && <MakingBar jobId={job.id} elapsed={job.elapsed} usual={job.usual_seconds} waiting={job.gen_state === "queued" ? `In the queue${job.waiting_before ? `, ${job.waiting_before} before you` : ""}.` : ""} onDone={() => { loadJob(); reload(); }} />}
            {job.gen_state === "cancelled" && <p className="mb-2 text-sm text-amber-200">You stopped this post. The credits for what was not made came back.</p>}
            <ul className="space-y-1.5 text-sm">{job.steps.map((s) => { const [M, c] = MARK[s.status]; return <li key={s.id} className="flex gap-2">{M && <M className={`mt-0.5 h-4 w-4 shrink-0 ${c}`} />}<span>{SAY[s.tool_name] ?? s.tool_name}{s.output?.error ? <span className="text-red-300">: {s.output.error}</span> : ""}{s.seconds !== null && (s.status === "running" || s.seconds > 0) && <span className="ml-2 text-xs text-violet-200/70"><Ticking base={s.seconds} running={s.status === "running"} /></span>}</span></li>; })}</ul>
          </section>
          <section className="sf-panel p-4">
            <h2 className="mb-2 font-bold">Result</h2>
            {job.assets.length ? <MediaChooser assets={job.assets} selected={job.selected_asset_ids} locked onChange={() => {}} /> : <p className="text-sm text-violet-200/70">{job.status === "generating" ? "The agent is working…" : "Nothing was made."}</p>}
            {["draft", "rejected"].includes(job.status) && job.assets.length > 0 && <button type="button" onClick={() => setSend(true)} className="sf-btn mt-3 w-full py-2.5 text-sm">Choose what to post and send for approval</button>}
            {job.status === "pending_approval" && <p className="mt-3 text-sm text-amber-200">With your admin. <Link href="/app/pending" className="underline">Follow it in Pending Actions</Link>.</p>}
          </section>
        </div>
      )}
      {send && job && <SendDialog jobId={job.id} onClose={() => setSend(false)} onSent={() => { setSend(false); setMsg({ ok: true, text: "Sent to your admin." }); loadJob(); }} />}
    </div>
  );
}
