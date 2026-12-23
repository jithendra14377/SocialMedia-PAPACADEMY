"use client";
/* eslint-disable @next/next/no-img-element */
import Link from "next/link";
import { useCallback, useEffect, useMemo, useState } from "react";
import {
  Activity, ArrowLeft, CalendarDays, CheckCircle2, ChevronLeft, ChevronRight, Clock, Copy, FileText,
  Layers, LayoutGrid, Link2, Plus, SlidersHorizontal, Sparkles, Trash2, Zap,
} from "lucide-react";
import { BrandLogo, type Brand } from "@/components/BrandLogo";
import type { Kit } from "@/components/ContentExtras";
import { Dialog } from "@/components/Dialog";
import { PLACES, PlanDialog } from "@/components/PlanDialog";
import { AiPlanDialog, BulkDialog } from "@/components/PlanMany";
import { SendDialog } from "@/components/SendDialog";
import { api } from "@/lib/api";
type JobItem = {
  id: number; status: string; seo_title: string | null; instruction: string; created_at: string;
  scheduled_at: string | null; scheduled_platform: string | null; thumb: number | null; has_video: boolean;
  first_publish_at: string | null; pub_state: string | null; pub_after: string | null; rejection_reason: string | null;
  results: { platform: string; status: string; error: string | null }[];
};
type Note = { ok: boolean; text: string } | null;
const WEEKDAYS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
const PLAT: { key: Brand; name: string; color: string }[] = [
  { key: "instagram", name: "Instagram", color: "#e1306c" },
  { key: "facebook", name: "Facebook", color: "#1877f2" },
  { key: "youtube", name: "YouTube", color: "#ff2d2d" },
  { key: "linkedin", name: "LinkedIn", color: "#0a8fe8" },
  { key: "x", name: "X (Twitter)", color: "#e5e7eb" },
  { key: "tiktok", name: "TikTok", color: "#5fd3c4" },
];
const ST: Record<string, { label: string; cls: string }> = {
  generating: { label: "Generating", cls: "bg-cyan-400/15 text-cyan-300" },
  pending_approval: { label: "Awaiting approval", cls: "bg-amber-400/15 text-amber-300" },
  approved: { label: "Approved", cls: "bg-emerald-400/15 text-emerald-300" },
  published: { label: "Published", cls: "bg-purple-400/15 text-purple-300" },
  publishing: { label: "Posting now", cls: "bg-cyan-400/15 text-cyan-300" },
  partly_failed: { label: "Failed somewhere", cls: "bg-red-400/15 text-red-300" },
  rejected: { label: "Rejected", cls: "bg-red-400/15 text-red-300" },
  failed: { label: "Failed", cls: "bg-red-400/15 text-red-300" },
  draft: { label: "Draft", cls: "bg-slate-400/15 text-slate-300" },
};
const CAN_PLAN = ["approved", "pending_approval", "draft", "rejected"];
type View = "month" | "week" | "day" | "list";
// A posted item stays on the day it really went out; the others stand on their planned day
const when = (j: JobItem) => j.first_publish_at ?? j.scheduled_at;
const places = (j: JobItem) => (j.results.length ? [...new Set(j.results.map((r) => r.platform))] : j.scheduled_platform && j.scheduled_platform !== "all" ? [j.scheduled_platform] : []);
const pad = (n: number) => String(n).padStart(2, "0");
const key = (d: Date) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
const fmtTime = (d: Date) => d.toLocaleTimeString("en-US", { hour: "numeric", minute: "2-digit" });
const badge = (j: JobItem) => (j.status === "approved" && j.scheduled_at ? { label: "Scheduled", cls: ST.approved.cls } : ST[j.status] ?? ST.draft);
const title = (j: JobItem) => j.seo_title || j.instruction;
const sel = "h-10 w-full rounded-lg border border-violet-400/40 bg-[#0e1f3d] px-3 text-sm text-white outline-none focus:border-cyan-300";
const opt = "bg-[#0e1f3d] text-white";
export default function CalendarPage() {
  const [today] = useState(() => new Date());
  const [cursor, setCursor] = useState(() => new Date(today.getFullYear(), today.getMonth(), 1));
  const [selectedDay, setSelectedDay] = useState(() => new Date());
  const [view, setView] = useState<View>("month");
  const [platFilter, setPlatFilter] = useState("all");
  const [jobs, setJobs] = useState<JobItem[]>([]);
  const [accounts, setAccounts] = useState<{ platform: string; account_name: string }[] | null>(null);
  const [kit, setKit] = useState<Kit | null>(null);
  const [dialog, setDialog] = useState<null | "plan" | "bulk" | "ai" | "send" | "delete">(null);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [queue, setQueue] = useState(false);
  const [note, setNote] = useState<Note>(null);
  const [busy, setBusy] = useState(false);
  const [eDate, setEDate] = useState("");
  const [eTime, setETime] = useState("10:00");
  const [ePlat, setEPlat] = useState("all");
  const load = useCallback(async () => {
    try { setJobs(await api<JobItem[]>("/jobs")); }
    catch { setNote({ ok: false, text: "Your content could not be loaded." }); }
  }, []);
  useEffect(() => {
    load();
    api<{ connections: { platform: string; account_name: string }[] }>("/connections").then((r) => setAccounts(r.connections)).catch(() => {});
    api<Kit>("/me/brand-kit").then(setKit).catch(() => {});
    const t = setInterval(load, 15000);        // posts that were made, approved or posted meanwhile
    return () => clearInterval(t);
  }, [load]);
  const sel_ = jobs.find((j) => j.id === selectedId) ?? null;
  useEffect(() => {
    if (!sel_) return;
    const d = sel_.scheduled_at ? new Date(sel_.scheduled_at) : selectedDay;
    setEDate(key(d));
    setETime(sel_.scheduled_at ? `${pad(d.getHours())}:${pad(d.getMinutes())}` : "10:00");
    setEPlat(sel_.scheduled_platform ?? "all");
    // eslint-disable-next-line react-hooks/exhaustive-deps -- only when another post, or its saved date, is opened
  }, [selectedId, sel_?.scheduled_at, sel_?.scheduled_platform]);
  const scheduled = useMemo(() => jobs.filter((j) => when(j)), [jobs]);
  const inCursorMonth = useCallback((iso: string) => {
    const d = new Date(iso);
    return d.getFullYear() === cursor.getFullYear() && d.getMonth() === cursor.getMonth();
  }, [cursor]);
  const monthJobs = useMemo(() => scheduled.filter((j) => inCursorMonth(when(j)!)), [scheduled, inCursorMonth]);
  const matches = useCallback((j: JobItem) => platFilter === "all" || j.scheduled_platform === "all" || places(j).includes(platFilter), [platFilter]);
  const byDay = useMemo(() => {
    const m = new Map<string, JobItem[]>();
    for (const j of scheduled.filter(matches)) {
      const k = key(new Date(when(j)!));
      m.set(k, [...(m.get(k) ?? []), j].sort((a, b) => when(a)!.localeCompare(when(b)!)));
    }
    return m;
  }, [scheduled, matches]);
  const cells = useMemo(() => {
    const first = new Date(cursor.getFullYear(), cursor.getMonth(), 1);
    const start = new Date(first);
    start.setDate(1 - first.getDay());
    return Array.from({ length: 42 }, (_, i) => { const d = new Date(start); d.setDate(start.getDate() + i); return d; });
  }, [cursor]);
  const week = useMemo(() => {
    const start = new Date(selectedDay); start.setDate(start.getDate() - start.getDay());
    return Array.from({ length: 7 }, (_, i) => { const d = new Date(start); d.setDate(start.getDate() + i); return d; });
  }, [selectedDay]);
  const queueItems = jobs.filter((j) => !j.scheduled_at && CAN_PLAN.includes(j.status) && !j.pub_state);
  const free = queueItems.map((j) => ({ id: j.id, title: title(j), status: badge(j).label }));
  const stats = {
    scheduled: monthJobs.filter((j) => CAN_PLAN.includes(j.status)).length,
    published: monthJobs.filter((j) => j.status === "published").length,
    drafts: jobs.filter((j) => j.status === "draft").length,
    awaiting: jobs.filter((j) => j.status === "pending_approval").length,
  };
  const daysInMonth = new Date(cursor.getFullYear(), cursor.getMonth() + 1, 0).getDate();
  const perDay = Array.from({ length: daysInMonth }, (_, i) => monthJobs.filter((j) => new Date(when(j)!).getDate() === i + 1).length);
  const maxDay = Math.max(1, ...perDay);
  const perPlat = PLAT.map((p) => ({ ...p, n: monthJobs.filter((j) => places(j).includes(p.key)).length }));
  const total = perPlat.reduce((s, p) => s + p.n, 0);
  const goMonth = (delta: number) => setCursor(new Date(cursor.getFullYear(), cursor.getMonth() + delta, 1));
  const pickDay = (d: Date) => { setSelectedDay(d); setCursor(new Date(d.getFullYear(), d.getMonth(), 1)); setSelectedId(null); setQueue(false); };
  const goToday = () => pickDay(new Date());
  const step = (n: number) => {
    if (view === "month" || view === "list") { goMonth(n); return; }
    const d = new Date(selectedDay); d.setDate(d.getDate() + n * (view === "week" ? 7 : 1)); pickDay(d);
  };
  const past = (d: Date) => key(d) < key(today);
  // A click on a day opens the schedule form for that day. Days that are over only show what went out.
  const openDay = (d: Date) => { pickDay(d); setNote(past(d) ? { ok: false, text: "That day is over. Choose today or a later day to schedule a post." } : null); if (!past(d)) setDialog("plan"); };
  const done = (text: string) => { setDialog(null); setNote({ ok: true, text }); load(); };
  async function act(done: string, fn: () => Promise<unknown>) {
    setBusy(true); setNote(null);
    try { await fn(); await load(); setNote({ ok: true, text: done }); }
    catch (e) { setNote({ ok: false, text: (e as Error).message }); }
    finally { setBusy(false); }
  }
  const post = (path: string, body?: unknown) =>
    api(path, { method: "POST", body: body ? JSON.stringify(body) : undefined });
  function saveSchedule(id: number) {
    if (!eDate || !eTime) { setNote({ ok: false, text: "Pick a date and a time." }); return; }
    const at = new Date(`${eDate}T${eTime}`);
    act("The new date is saved.", () => api(`/jobs/${id}/schedule`, { method: "PUT", body: JSON.stringify({ scheduled_at: at.toISOString(), platform: ePlat }) }));
  }
  function remove(id: number) {
    act("Deleted.", async () => { await api(`/jobs/${id}`, { method: "DELETE" }); setSelectedId(null); setDialog(null); });
  }
  function duplicate(id: number) {
    act("Duplicated as a draft.", async () => { const r = (await post(`/jobs/${id}/duplicate`)) as { id: number }; setSelectedId(r.id); });
  }
  const Thumb = ({ j, cls }: { j: JobItem; cls: string }) => (
    <div className={`overflow-hidden bg-gradient-to-br from-purple-700/60 to-cyan-600/40 ${cls}`}>
      {j.thumb && <img src={`/api/assets/${j.thumb}/file`} alt="" className="h-full w-full object-cover" />}
    </div>
  );
  const ghost = "flex items-center justify-center gap-2 rounded-lg border border-violet-400/40 bg-white/5 px-3 py-2 text-sm hover:bg-white/10 disabled:opacity-50";
  function detail(j: JobItem) {
    const b = badge(j);
    const locked = ["published", "generating", "publishing"].includes(j.status);
    const canPlan = CAN_PLAN.includes(j.status);
    return (
      <>
        <div className="mb-3 flex items-center justify-between">
          <button type="button" onClick={() => setSelectedId(null)} className="flex items-center gap-1 text-xs text-violet-200/70 hover:text-white"><ArrowLeft className="h-3.5 w-3.5" /> Back</button>
          <span className={`rounded-full px-2.5 py-0.5 text-xs ${b.cls}`}>{b.label}</span>
        </div>
        <Thumb j={j} cls="mb-3 aspect-video rounded-xl" />
        <div className="mb-3 font-semibold leading-snug">{title(j)}</div>
        {canPlan && (
          <div className="mb-3 space-y-2">
            <div className="grid grid-cols-2 gap-2">
              <input type="date" value={eDate} onChange={(e) => setEDate(e.target.value)} className={sel} />
              <input type="time" value={eTime} onChange={(e) => setETime(e.target.value)} className={sel} />
            </div>
            <select value={ePlat} onChange={(e) => setEPlat(e.target.value)} className={sel}>
              {PLACES.map(([k, l]) => <option key={k} value={k} className={opt}>{l}</option>)}
            </select>
            <button type="button" disabled={busy} onClick={() => saveSchedule(j.id)} className="sf-btn flex h-10 w-full items-center justify-center gap-2 text-sm">
              <CalendarDays className="h-4 w-4" /> {j.scheduled_at ? "Save the new date" : "Schedule"}
            </button>
            {j.scheduled_at && <button type="button" disabled={busy} onClick={() => act("The date was removed.", () => api(`/jobs/${j.id}/schedule`, { method: "DELETE" }))} className={`${ghost} w-full`}>Remove the date</button>}
          </div>
        )}
        {!canPlan && when(j) && (
          <div className="mb-3 flex items-center gap-2 text-sm text-violet-100/80"><Clock className="h-4 w-4" />{new Date(when(j)!).toLocaleString("en-GB", { dateStyle: "medium", timeStyle: "short" })}</div>
        )}
        {j.results.map((r, i) => (
          <p key={i} className={`mb-1 text-sm ${["posted", "simulated"].includes(r.status) ? "text-emerald-300" : "text-red-300"}`}>{PLAT.find((p) => p.key === r.platform)?.name ?? r.platform}: {["posted", "simulated"].includes(r.status) ? "posted" : r.status === "failed" ? r.error || "failed" : r.error || r.status}</p>
        ))}
        {j.status === "rejected" && j.rejection_reason && <p className="mb-3 text-sm text-red-300">Reason: {j.rejection_reason}</p>}
        {j.status === "generating" && <p className="mb-3 text-sm text-cyan-200">The agent is still making this post.</p>}
        {j.status === "pending_approval" && <p className="mb-3 text-sm text-amber-200/90">Waiting for your admin. {j.scheduled_at ? "It goes out at the planned time once it is approved." : "Nothing is posted until then."}</p>}
        {(j.status === "draft" || j.status === "rejected") && (
          <button type="button" disabled={busy} onClick={() => setDialog("send")} className="sf-btn mb-3 flex h-10 w-full items-center justify-center gap-2 text-sm">Choose the picture and send for approval</button>
        )}
        <div className="grid grid-cols-2 gap-2">
          <button type="button" disabled={busy || j.status === "generating"} onClick={() => duplicate(j.id)} className={ghost}><Copy className="h-4 w-4" /> Duplicate</button>
          <button type="button" disabled={busy || locked || j.status === "draft"} onClick={() => act("Moved to draft.", () => post(`/jobs/${j.id}/draft`))} className={ghost}><FileText className="h-4 w-4" /> Move to Draft</button>
          <button type="button" disabled={busy || j.status === "generating"} onClick={() => setDialog("delete")}
            className="col-span-2 flex items-center justify-center gap-2 rounded-lg border border-red-400/50 px-3 py-2 text-sm text-red-300 hover:bg-red-500/10 disabled:opacity-50"><Trash2 className="h-4 w-4" /> Delete</button>
        </div>
      </>
    );
  }
  function rowBtn(j: JobItem, extra?: string) {
    const b = badge(j);
    return (
      <button key={j.id} type="button" onClick={() => { setSelectedId(j.id); setQueue(false); }}
        className="flex w-full items-center gap-2 rounded-xl border border-violet-400/20 bg-white/5 p-2 text-left hover:border-fuchsia-400/60">
        <Thumb j={j} cls="h-12 w-16 shrink-0 rounded-lg" />
        <div className="min-w-0 flex-1">
          <div className="line-clamp-2 text-sm font-semibold leading-tight">{title(j)}</div>
          <div className="mt-1 flex items-center justify-between text-[11px]">
            <span className={`rounded-full px-2 py-0.5 ${b.cls}`}>{b.label}</span>
            <span className="text-violet-200/60">{extra}</span>
          </div>
        </div>
      </button>
    );
  }
  const dayList = byDay.get(key(selectedDay)) ?? [];
  let right;
  if (sel_) right = detail(sel_);
  else if (queue) right = (
    <>
      <div className="mb-3 flex items-center justify-between">
        <button type="button" onClick={() => setQueue(false)} className="flex items-center gap-1 text-xs text-violet-200/70 hover:text-white"><ArrowLeft className="h-3.5 w-3.5" /> Back</button>
        <span className="text-xs text-violet-200/70">No date yet</span>
      </div>
      <div className="space-y-2">
        {queueItems.length === 0 && <p className="text-sm text-violet-200/70">Every post has a date.</p>}
        {queueItems.map((j) => rowBtn(j))}
      </div>
    </>
  );
  else right = (
    <>
      <h2 className="mb-3 font-bold">{selectedDay.toLocaleDateString("en-US", { weekday: "long", day: "numeric", month: "long", year: "numeric" })}</h2>
      <div className="space-y-2">
        {dayList.length === 0 && <p className="text-sm text-violet-200/70">Nothing on this day.</p>}
        {!past(selectedDay) && <button type="button" onClick={() => setDialog("plan")} className="sf-btn flex h-10 w-full items-center justify-center gap-2 text-sm"><Plus className="h-4 w-4" /> Schedule a post on this day</button>}
        {dayList.map((j) => rowBtn(j, fmtTime(new Date(when(j)!))))}
      </div>
    </>
  );
  return (
    <div className="pb-4">
      <div className="sf-panel mb-3 flex flex-wrap items-center justify-between gap-3 px-5 py-3">
        <div className="flex items-center gap-3">
          <span className="grid h-11 w-11 place-items-center rounded-xl border border-violet-400/40 bg-white/5"><CalendarDays className="h-6 w-6 text-purple-300" /></span>
          <div>
            <h1 className="text-2xl font-bold leading-tight">Content Calendar</h1>
            <p className="text-sm text-violet-200/70">Click a day to schedule a post. Times are in your local time.</p>
          </div>
        </div>
        <div className="flex flex-wrap gap-2">
          <Link href="/app/content" className="sf-btn flex items-center gap-2 px-4 py-2.5 text-sm"><Plus className="h-4 w-4" /> Create Content</Link>
          <button type="button" onClick={() => setDialog("bulk")} className={`${ghost} px-4`}><Layers className="h-4 w-4" /> Bulk Schedule</button>
          <button type="button" onClick={() => setDialog("ai")} className={`${ghost} px-4`}><Sparkles className="h-4 w-4" /> AI Plan (Auto)</button>
        </div>
      </div>
      {note && <p role="status" className={`mb-3 rounded-lg px-3 py-2 text-sm ${note.ok ? "bg-emerald-400/10 text-emerald-300" : "bg-red-500/15 text-red-300"}`}>{note.text}</p>}
      <div className="grid gap-3 lg:grid-cols-[250px_1fr] xl:grid-cols-[250px_1fr_310px]">
        <div className="space-y-3">
          <section className="sf-panel p-3">
            <h2 className="mb-2 flex items-center gap-2 font-bold"><Zap className="h-4 w-4 text-purple-300" /> Quick Actions</h2>
            <div className="space-y-2">
              <button type="button" onClick={() => openDay(past(selectedDay) ? new Date() : selectedDay)} className="sf-btn flex h-10 w-full items-center justify-center gap-2 text-sm"><Plus className="h-4 w-4" /> Schedule New Post</button>
              <button type="button" onClick={() => setDialog("ai")} className={`${ghost} w-full`}><Sparkles className="h-4 w-4" /> AI Content Plan</button>
              <button type="button" onClick={() => setDialog("bulk")} className={`${ghost} w-full`}><Layers className="h-4 w-4" /> Bulk Schedule</button>
              <button type="button" onClick={() => { setSelectedId(null); setQueue(true); }} className={`${ghost} w-full`}><Layers className="h-4 w-4" /> Posts without a date ({queueItems.length})</button>
            </div>
          </section>
          <section className="sf-panel p-3">
            <div className="mb-2 flex items-center justify-between">
              <h2 className="flex items-center gap-2 font-bold"><Link2 className="h-4 w-4 text-purple-300" /> Connected Accounts</h2>
              <Link href="/app/integrations" className="text-xs text-cyan-300 underline">Manage</Link>
            </div>
            <div className="space-y-1.5">
              {PLAT.map((p) => (
                <div key={p.key} className="flex items-center gap-2 rounded-lg border border-violet-400/20 bg-white/5 px-2 py-1.5 text-sm">
                  <BrandLogo brand={p.key} size={24} /><span className="flex-1">{p.name}</span>
                  {accounts?.some((a) => a.platform === p.key)
                    ? <span className="max-w-28 truncate rounded-full bg-emerald-400/15 px-2 py-0.5 text-[11px] text-emerald-300" title={accounts.filter((a) => a.platform === p.key).map((a) => a.account_name).join(", ")}>{accounts.filter((a) => a.platform === p.key).length > 1 ? `${accounts.filter((a) => a.platform === p.key).length} accounts` : accounts.find((a) => a.platform === p.key)!.account_name}</span>
                    : <span className="rounded-full bg-slate-400/15 px-2 py-0.5 text-[11px] text-slate-300">{accounts ? "Not connected" : "…"}</span>}
                </div>
              ))}
            </div>
          </section>
          <section className="sf-panel p-3">
            <h2 className="mb-2 flex items-center gap-2 font-bold"><Activity className="h-4 w-4 text-purple-300" /> This Month Overview</h2>
            <div className="grid grid-cols-2 gap-2">
              {([[CalendarDays, stats.scheduled, "Scheduled"], [CheckCircle2, stats.published, "Published"], [FileText, stats.drafts, "Drafts"], [Clock, stats.awaiting, "Awaiting approval"]] as const).map(([Icon, n, l]) => (
                <div key={l} className="rounded-xl border border-violet-400/25 bg-white/5 p-2.5">
                  <div className="flex items-center gap-2"><Icon className="h-4 w-4 text-fuchsia-300" /><span className="text-xl font-bold">{n}</span></div>
                  <div className="mt-0.5 text-[11px] text-violet-200/70">{l}</div>
                </div>
              ))}
            </div>
          </section>
        </div>
        <section className="sf-panel p-3">
          <div className="mb-3 flex flex-wrap items-center gap-2">
            <button type="button" aria-label="Previous" onClick={() => step(-1)} className="grid h-9 w-9 place-items-center rounded-lg border border-violet-400/40 bg-white/5 hover:bg-white/10"><ChevronLeft className="h-4 w-4" /></button>
            <div className="min-w-36 rounded-lg border border-violet-400/40 bg-white/5 px-4 py-1.5 text-center font-bold">{cursor.toLocaleDateString("en-US", { month: "long", year: "numeric" })}</div>
            <button type="button" aria-label="Next" onClick={() => step(1)} className="grid h-9 w-9 place-items-center rounded-lg border border-violet-400/40 bg-white/5 hover:bg-white/10"><ChevronRight className="h-4 w-4" /></button>
            <button type="button" onClick={goToday} className="rounded-lg border border-violet-400/40 bg-white/5 px-3 py-1.5 text-sm hover:bg-white/10">Today</button>
            <div className="ml-auto flex gap-1 rounded-xl border border-violet-400/25 bg-white/5 p-1 text-sm">
              {([["month", "Month"], ["week", "Week"], ["day", "Day"], ["list", "List"]] as const).map(([k, l]) => (
                <button key={k} type="button" onClick={() => setView(k)} className={`rounded-lg px-3 py-1 ${view === k ? "sf-nav-active text-white" : "text-violet-200/80"}`}>{l}</button>
              ))}
            </div>
            <div className="relative">
              <SlidersHorizontal className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2" />
              <select value={platFilter} onChange={(e) => setPlatFilter(e.target.value)} className={`${sel} w-44 pl-9`} aria-label="Filter by platform">
                <option value="all" className={opt}>All Platforms</option>
                {PLAT.map((p) => <option key={p.key} value={p.key} className={opt}>{p.name}</option>)}
              </select>
            </div>
          </div>
          {view === "month" ? (
            <>
              <div className="mb-1 grid grid-cols-7 gap-1 text-center text-xs text-fuchsia-200/80">{WEEKDAYS.map((w) => <div key={w} className="py-1">{w}</div>)}</div>
              <div className="grid grid-cols-7 gap-1">
                {cells.map((d) => {
                  const k = key(d);
                  const inMonth = d.getMonth() === cursor.getMonth();
                  const list = byDay.get(k) ?? [];
                  const isSel = k === key(selectedDay);
                  return (
                    <div key={k} role="button" tabIndex={0} aria-label={`${d.toDateString()}, ${list.length} scheduled`}
                      onClick={() => openDay(d)}
                      onKeyDown={(e) => { if (e.key === "Enter" && e.target === e.currentTarget) openDay(d); }}
                      className={`min-h-[92px] cursor-pointer rounded-lg border p-1 transition ${isSel ? "border-fuchsia-400 shadow-[0_0_14px_rgba(212,169,79,0.45)]" : "border-violet-400/15 hover:border-violet-400/50"} ${inMonth ? "bg-white/[0.04]" : "opacity-40"}`}>
                      <div className={`mb-1 grid h-6 w-6 place-items-center rounded-full text-xs ${k === key(today) ? "bg-purple-500 font-bold" : ""}`}>{d.getDate()}</div>
                      {list.slice(0, 2).map((j) => (
                        <button key={j.id} type="button" onClick={(e) => { e.stopPropagation(); setSelectedDay(d); setSelectedId(j.id); setQueue(false); }}
                          className={`mb-1 block w-full rounded-md border bg-[#16294b] px-1 py-0.5 text-left ${selectedId === j.id ? "border-fuchsia-400" : "border-violet-400/30"}`}>
                          <span className="flex items-center gap-1 text-[10px]">
                            {places(j).slice(0, 3).map((p) => <BrandLogo key={p} brand={p as Brand} size={13} />)}
                            {fmtTime(new Date(when(j)!))}
                            {["approved", "published"].includes(j.status) && <CheckCircle2 className="ml-auto h-3 w-3 text-emerald-400" />}
                          </span>
                          <span className="block truncate text-[10px] text-violet-100/80">{title(j)}</span>
                        </button>
                      ))}
                      {list.length > 2 && <div className="text-[10px] text-violet-200/70">+{list.length - 2} more</div>}
                    </div>
                  );
                })}
              </div>
              {scheduled.length === 0 && <p className="mt-3 text-xs text-violet-200/70">Nothing is scheduled yet. Click a day to plan your first post.</p>}
            </>
          ) : view === "week" ? (
            <div className="grid gap-2 sm:grid-cols-7">
              {week.map((d) => (
                <div key={key(d)} className={`min-h-64 rounded-lg border p-1.5 ${key(d) === key(selectedDay) ? "border-fuchsia-400" : "border-violet-400/20"}`}>
                  <button type="button" onClick={() => openDay(d)} className="mb-2 w-full rounded-md py-1 text-center text-xs hover:bg-white/10">{WEEKDAYS[d.getDay()]}<br /><b className="text-base">{d.getDate()}</b></button>
                  {(byDay.get(key(d)) ?? []).map((j) => (
                    <button key={j.id} type="button" onClick={() => { setSelectedDay(d); setSelectedId(j.id); setQueue(false); }} className="mb-1 block w-full rounded-md border border-violet-400/30 bg-white/5 p-1.5 text-left text-xs hover:border-fuchsia-400/60">
                      <b>{fmtTime(new Date(when(j)!))}</b><span className="line-clamp-2">{title(j)}</span>
                    </button>
                  ))}
                </div>
              ))}
            </div>
          ) : view === "day" ? (
            <div className="space-y-2">
              <h3 className="font-semibold">{selectedDay.toLocaleDateString("en-GB", { weekday: "long", day: "numeric", month: "long", year: "numeric" })}</h3>
              {dayList.length === 0 && <p className="py-6 text-center text-sm text-violet-200/70">Nothing on this day.</p>}
              {dayList.map((j) => rowBtn(j, fmtTime(new Date(when(j)!))))}
              {!past(selectedDay) && <button type="button" onClick={() => setDialog("plan")} className="sf-btn w-full py-2.5 text-sm">Schedule a post on this day</button>}
            </div>
          ) : (
            <div className="space-y-2">
              {monthJobs.filter(matches).length === 0 && <p className="py-6 text-center text-sm text-violet-200/70">Nothing scheduled in this month.</p>}
              {[...monthJobs].filter(matches).sort((a, b) => when(a)!.localeCompare(when(b)!)).map((j) => {
                const d = new Date(when(j)!);
                return rowBtn(j, `${d.toLocaleDateString("en-GB", { day: "numeric", month: "short" })}, ${fmtTime(d)}`);
              })}
            </div>
          )}
        </section>
        <aside className="sf-panel p-4 lg:col-span-2 xl:col-span-1 xl:self-start">
          <h2 className="mb-3 flex items-center gap-2 font-bold"><CalendarDays className="h-4 w-4 text-purple-300" /> {sel_ ? "This post" : "This day"}</h2>
          {right}
        </aside>
      </div>
      <div className="mt-3 grid gap-3 lg:grid-cols-[1.6fr_1fr]">
        <section className="sf-panel p-4">
          <h2 className="mb-3 flex items-center gap-2 font-bold"><Activity className="h-4 w-4 text-purple-300" /> Content Schedule <span className="font-normal text-violet-200/70">({cursor.toLocaleDateString("en-US", { month: "short", year: "numeric" })})</span></h2>
          <div className="flex h-36 gap-1">
            <div className="flex flex-col justify-between pb-4 text-[10px] text-violet-200/60"><span>{maxDay}</span><span>0</span></div>
            {perDay.map((n, i) => (
              <div key={i} className="flex flex-1 flex-col items-center justify-end gap-1" title={`Day ${i + 1}: ${n} posts`}>
                <div className="w-full rounded-t bg-gradient-to-t from-purple-600 to-fuchsia-400" style={{ height: `${(n / maxDay) * 100}%`, minHeight: n ? 4 : 1, opacity: n ? 1 : 0.25 }} />
                <span className="text-[9px] text-violet-200/60">{i + 1}</span>
              </div>
            ))}
          </div>
        </section>
        <section className="sf-panel p-4">
          <h2 className="mb-3 flex items-center gap-2 font-bold"><LayoutGrid className="h-4 w-4 text-purple-300" /> Platform Distribution</h2>
          <div className="flex items-center gap-4">
            <svg viewBox="0 0 36 36" className="h-32 w-32 shrink-0 -rotate-90" aria-hidden="true">
              <circle cx="18" cy="18" r="15.9155" fill="none" stroke="rgba(255,255,255,0.08)" strokeWidth="4" />
              {(() => {
                let off = 0;
                return perPlat.filter((p) => p.n).map((p) => {
                  const pct = (p.n / total) * 100;
                  const el = <circle key={p.key} cx="18" cy="18" r="15.9155" fill="none" stroke={p.color} strokeWidth="4" strokeDasharray={`${pct} ${100 - pct}`} strokeDashoffset={-off} />;
                  off += pct;
                  return el;
                });
              })()}
            </svg>
            <div className="min-w-0 flex-1 text-sm">
              <div className="mb-2 text-xs text-violet-200/70">{total} total {total === 1 ? "post" : "posts"} this month</div>
              {perPlat.map((p) => (
                <div key={p.key} className="flex items-center gap-2 py-0.5 text-xs">
                  <BrandLogo brand={p.key} size={16} /><span className="flex-1 truncate">{p.name}</span>
                  <span className="text-violet-200/70">{total ? Math.round((p.n / total) * 100) : 0}% ({p.n})</span>
                </div>
              ))}
            </div>
          </div>
        </section>
      </div>
      {dialog === "plan" && <PlanDialog key={key(selectedDay)} day={selectedDay} posts={free} kit={kit} onClose={() => setDialog(null)} onDone={done} />}
      {dialog === "bulk" && <BulkDialog posts={free} onClose={() => setDialog(null)} onDone={done} />}
      {dialog === "ai" && <AiPlanDialog kit={kit} onClose={() => setDialog(null)} onDone={done} />}
      {dialog === "send" && sel_ && <SendDialog jobId={sel_.id} onClose={() => setDialog(null)} onSent={() => done("Sent for approval.")} />}
      {dialog === "delete" && sel_ && (
        <Dialog title="Delete this post?" onClose={() => setDialog(null)}>
          <p className="text-sm"><b>{title(sel_)}</b> and its files are deleted. This cannot be undone.</p>
          <div className="mt-4 flex justify-end gap-2">
            <button type="button" onClick={() => setDialog(null)} className={ghost}>Cancel</button>
            <button type="button" disabled={busy} onClick={() => remove(sel_.id)} className="rounded-lg bg-red-600 px-5 py-2 text-sm font-semibold text-white">{busy ? "Deleting…" : "Delete"}</button>
          </div>
        </Dialog>
      )}
    </div>
  );
}
