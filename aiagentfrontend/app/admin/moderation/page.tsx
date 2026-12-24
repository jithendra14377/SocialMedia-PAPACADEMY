"use client";
/* eslint-disable @next/next/no-img-element */
// Content Moderation (design image 8). Lists every content job with a keyword risk scan.
// Approve / Reject use the same routes as Approval Workflows, so both screens always agree.
import { useEffect, useState } from "react";
import Link from "next/link";
import {
  CheckCircle2, Eye, FileText, Flag, FlagOff, Search, ShieldAlert, ShieldCheck, Sparkles, XCircle,
} from "lucide-react";
import {
  Badge, Empty, ErrorNote, Field, Kpi, Loading, Modal, PAP, PLATFORM_LABEL, PageHeader, Pager, Panel, StatusBadge, Tabs, Toggle,
  dateText, num, send, title, useApi, useFlash,
} from "@/components/admin/kit";
import { BrandLogo } from "@/components/BrandLogo";
 
type Risk = { level: "low" | "medium" | "high"; score: number; words: string[]; groups: Record<string, boolean> };
type Item = {
  id: number; post_code: string; title: string; hashtags: string[]; status: string; flagged: boolean; flag_reason: string | null;
  created_at: string; user_id: number; user_name: string; user_email: string; thumb: number | null; video: number | null; images: number;
  platforms: string[]; scheduled_platform: string | null; type: string; post_type: string; risk: Risk; tab: string;
};
type List = {
  items: Item[]; total: number; page: number; per_page: number;
  counts: { all: number; pending: number; approved: number; rejected: number; flagged: number };
  kpi: { total: number; total_delta: number | null; low_risk_pct: number };
  settings: { auto_scan: boolean; blocked_words: string[] };
};
type Detail = {
  id: number; post_code: string; seo_title: string | null; description: string | null; hashtags: string[]; copy_by_platform: Record<string, string>;
  status: string; flagged: boolean; flag_reason: string | null; admin_note: string | null; rejection_reason: string | null; created_at: string;
  user_id: number; user_name: string; user_email: string; assets: { id: number; kind: "image" | "video"; name: string }[]; risk: Risk;
  notes: { id: number; detail: { note: string }; created_at: string; admin: string }[];
  posts: { platform: string; status: string; error: string | null; posted_at: string | null }[];
};
const RISK_TONE = { low: "green", medium: "amber", high: "red" } as const;
 
export default function ModerationPage() {
  const flash = useFlash();
  const [tab, setTab] = useState("all");
  const [q, setQ] = useState(""); const [query, setQuery] = useState("");
  const [type, setType] = useState(""); const [platform, setPlatform] = useState(""); const [risk, setRisk] = useState("");
  const [days, setDays] = useState(0); const [page, setPage] = useState(1);
  const [open, setOpen] = useState<number | null>(null);
  const [words, setWords] = useState("");
  useEffect(() => { const t = setTimeout(() => { setQuery(q.trim()); setPage(1); }, 350); return () => clearTimeout(t); }, [q]);
  const { data: d, error, reload } = useApi<List>(`/admin/moderation?${new URLSearchParams({ tab, q: query, type, platform, risk, days: String(days), page: String(page), per_page: "8" })}`);
  useEffect(() => { if (d && !words) setWords(d.settings.blocked_words.join(", ")); }, [d, words]);
 
  async function saveSettings(body: { auto_scan?: boolean; blocked_words?: string[] }) {
    try { await send("/admin/moderation-settings", "PUT", body); await reload(); flash.ok("Moderation settings saved."); } catch (e) { flash.fail(e); }
  }
  const c = d?.counts;
  return (
    <div className="space-y-4 pb-4">
      {flash.node}
      <PageHeader title="Content Moderation" subtitle="Review what users create, spot risky content and act on it."
        actions={<Link href="/admin/approvals" className="sf-btn-ghost inline-flex h-10 items-center px-4 text-sm">Open Approval Workflows</Link>} />
      <ErrorNote text={error} />
      {!d ? <Loading /> : (
        <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-5">
          <Kpi icon={FileText} label="Total Content" onClick={() => { setTab("all"); setPage(1); }} value={num(d.kpi.total)} delta={d.kpi.total_delta} />
          <Kpi icon={ShieldAlert} label="Pending Review" onClick={() => { setTab("pending"); setPage(1); }} value={num(c!.pending)} color={PAP.amber} sub={<span className="text-xs text-violet-200/65">Waiting in Approval Workflows</span>} />
          <Kpi icon={CheckCircle2} label="Approved" onClick={() => { setTab("approved"); setPage(1); }} value={num(c!.approved)} color={PAP.green} sub={<span className="text-xs text-violet-200/65">{c!.all ? Math.round((c!.approved / c!.all) * 100) : 0}% of all content</span>} />
          <Kpi icon={XCircle} label="Rejected" onClick={() => { setTab("rejected"); setPage(1); }} value={num(c!.rejected)} color={PAP.red} sub={<span className="text-xs text-violet-200/65">{c!.all ? Math.round((c!.rejected / c!.all) * 100) : 0}% of all content</span>} />
          <Kpi icon={Flag} label="Flagged" onClick={() => { setTab("flagged"); setPage(1); }} value={num(c!.flagged)} color={PAP.gold} sub={<span className="text-xs text-violet-200/65">{d.kpi.low_risk_pct}% of content is low risk</span>} />
        </div>
      )}
 
      <div className="grid gap-4 2xl:grid-cols-[1fr_320px]">
        <Panel pad={false} className="min-w-0">
          <div className="px-4 pt-3">
            <Tabs value={tab} onChange={(k) => { setTab(k); setPage(1); }} tabs={[
              { key: "all", label: "All Content", count: c?.all }, { key: "pending", label: "Pending", count: c?.pending },
              { key: "approved", label: "Approved", count: c?.approved }, { key: "rejected", label: "Rejected", count: c?.rejected },
              { key: "flagged", label: "Flagged", count: c?.flagged }]} />
          </div>
          <div className="flex flex-wrap gap-2 p-4 pb-3">
            <div className="relative min-w-[200px] flex-1"><Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-violet-200/60" />
              <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search title, user or POST ID" className="sf-input pl-9" /></div>
            <select aria-label="Type" className="sf-input w-auto" value={type} onChange={(e) => { setType(e.target.value); setPage(1); }}>
              <option value="">All Types</option><option value="text">Text post</option><option value="image">Image</option><option value="carousel">Carousel</option><option value="video">Video</option></select>
            <select aria-label="Platform" className="sf-input w-auto" value={platform} onChange={(e) => { setPlatform(e.target.value); setPage(1); }}>
              <option value="">All Platforms</option>{Object.entries(PLATFORM_LABEL).slice(0, 6).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
            <select aria-label="Risk" className="sf-input w-auto" value={risk} onChange={(e) => { setRisk(e.target.value); setPage(1); }}>
              <option value="">All Risk</option><option value="low">Low</option><option value="medium">Medium</option><option value="high">High</option></select>
            <select aria-label="Date" className="sf-input w-auto" value={days} onChange={(e) => { setDays(Number(e.target.value)); setPage(1); }}>
              <option value={0}>Any date</option><option value={1}>Today</option><option value={7}>Last 7 days</option><option value={30}>Last 30 days</option></select>
          </div>
          <div className="overflow-x-auto">
            <table className="sf-table w-full">
              <thead><tr><th>Content</th><th>User</th><th>Type</th><th>Platforms</th><th>Risk</th><th>Status</th><th>Submitted</th><th className="text-right">Actions</th></tr></thead>
              <tbody>{d?.items.map((it) => (
                <tr key={it.id}>
                  <td><div className="flex items-center gap-2.5">
                    <div className="h-11 w-11 shrink-0 overflow-hidden rounded-lg bg-white/10">
                      {it.thumb ? <img src={`/api/assets/${it.thumb}/file`} alt="" loading="lazy" className="h-full w-full object-cover" />
                        : it.video ? <video src={`/api/assets/${it.video}/file`} muted preload="metadata" className="h-full w-full object-cover" />
                        : <FileText className="m-3 h-5 w-5 text-violet-200/60" />}
                    </div>
                    <div className="min-w-0 max-w-[260px]"><div className="truncate font-medium">{it.title}</div>
                      <div className="text-xs text-violet-200/65">{it.post_code}{it.flagged && <span className="ml-2 text-fuchsia-300">⚑ flagged</span>}</div></div>
                  </div></td>
                  <td><div className="truncate">{it.user_name}</div><div className="truncate text-xs text-violet-200/60">{it.user_email}</div></td>
                  <td>{it.post_type || title(it.type)}</td>
                  <td><div className="flex gap-1">{(it.platforms.length ? it.platforms : it.scheduled_platform ? [it.scheduled_platform] : []).slice(0, 4).map((p) => <BrandLogo key={p} brand={p} size={20} />)}
                    {!it.platforms.length && !it.scheduled_platform && <span className="text-xs text-violet-200/50">—</span>}</div></td>
                  <td><Badge tone={RISK_TONE[it.risk.level]}>{title(it.risk.level)}{it.risk.score ? ` · ${it.risk.score}` : ""}</Badge></td>
                  <td><StatusBadge status={it.status} /></td>
                  <td className="whitespace-nowrap">{dateText(it.created_at, true)}</td>
                  <td><div className="flex justify-end gap-1">
                    <button type="button" aria-label="Review" onClick={() => setOpen(it.id)} className="rounded-lg p-1.5 hover:bg-white/10"><Eye className="h-4 w-4" /></button>
                    {it.flagged
                      ? <button type="button" aria-label="Remove flag" onClick={() => send(`/admin/moderation/${it.id}/unflag`, "POST").then(reload).catch(flash.fail)} className="rounded-lg p-1.5 hover:bg-white/10"><FlagOff className="h-4 w-4" /></button>
                      : <button type="button" aria-label="Flag" onClick={() => send(`/admin/moderation/${it.id}/flag`, "POST", { reason: "Flagged from the list" }).then(reload).catch(flash.fail)} className="rounded-lg p-1.5 hover:bg-white/10"><Flag className="h-4 w-4" /></button>}
                  </div></td>
                </tr>
              ))}</tbody>
            </table>
            {d && d.items.length === 0 && <Empty text="Nothing here." />}
          </div>
          {d && <div className="px-4 pb-4"><Pager page={page} perPage={d.per_page} total={d.total} onPage={setPage} /></div>}
        </Panel>
 
        <div className="space-y-4">
          <Panel title={<span className="flex items-center gap-2"><Sparkles className="h-4 w-4 text-purple-300" /> AI Moderation Settings</span>}>
            {d && (
              <div className="space-y-4 text-sm">
                <label className="flex items-start gap-3"><Toggle checked={d.settings.auto_scan} onChange={(v) => saveSettings({ auto_scan: v })} label="Auto scan" />
                  <span><b>Auto scan content</b><br /><span className="text-xs text-violet-200/65">Give every item a risk level from the words in it.</span></span></label>
                <Field label="Blocked words" hint="Comma separated. Content with these words is marked high risk.">
                  <textarea className="sf-input" rows={4} value={words} onChange={(e) => setWords(e.target.value)} />
                </Field>
                <button type="button" className="sf-btn h-9 w-full text-sm" onClick={() => saveSettings({ blocked_words: words.split(",").map((w) => w.trim()).filter(Boolean) })}>Save words</button>
              </div>
            )}
          </Panel>
          <Panel title="Risk levels">
            <ul className="space-y-2 text-sm text-violet-200/85">
              <li className="flex items-center gap-2"><Badge tone="green">Low</Badge> No risky words found</li>
              <li className="flex items-center gap-2"><Badge tone="amber">Medium</Badge> One risky word found</li>
              <li className="flex items-center gap-2"><Badge tone="red">High</Badge> Two or more risky words</li>
            </ul>
            <p className="mt-3 flex items-center gap-2 text-xs text-violet-200/60"><ShieldCheck className="h-4 w-4" /> Checks titles, captions and hashtags against the blocked words list (it starts with violence, adult, drugs and scam words).</p>
          </Panel>
        </div>
      </div>
      {open !== null && <Review id={open} onClose={() => setOpen(null)} onChanged={reload} flash={flash} />}
    </div>
  );
}
 
function Review({ id, onClose, onChanged, flash }: { id: number; onClose: () => void; onChanged: () => void; flash: ReturnType<typeof useFlash> }) {
  const { data: d, reload } = useApi<Detail>(`/admin/moderation/${id}`, 0);
  const [note, setNote] = useState("");
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [needsBusiness, setNeedsBusiness] = useState(false);
  async function run(fn: () => Promise<unknown>, msg: string) {
    setBusy(true);
    try { await fn(); await reload(); onChanged(); flash.ok(msg); }
    catch (e) { if (e instanceof Error && /business/i.test(e.message)) setNeedsBusiness(true); flash.fail(e); }
    finally { setBusy(false); }
  }
  if (!d) return <Modal open onClose={onClose} title="Review content"><Loading /></Modal>;
  return (
    <Modal open wide onClose={onClose} title={`${d.post_code} · ${d.seo_title || "Untitled"}`}>
      <div className="grid gap-4 md:grid-cols-[1fr_260px]">
        <div className="space-y-3 text-sm">
          <div className="grid grid-cols-3 gap-2">
            {d.assets.slice(0, 6).map((a) => (
              <div key={a.id} className="aspect-square overflow-hidden rounded-lg bg-white/10">
                {a.kind === "video" ? <video src={`/api/assets/${a.id}/file`} controls className="h-full w-full object-cover" /> : <img src={`/api/assets/${a.id}/file`} alt="" className="h-full w-full object-cover" />}
              </div>
            ))}
            {d.assets.length === 0 && <p className="col-span-3 text-violet-200/65">Text only.</p>}
          </div>
          {d.description && <p className="whitespace-pre-wrap rounded-xl bg-white/5 p-3">{d.description}</p>}
          {d.hashtags.length > 0 && <p className="text-purple-300">{d.hashtags.map((h) => (h.startsWith("#") ? h : `#${h}`)).join(" ")}</p>}
          {d.posts.length > 0 && (
            <div className="flex flex-wrap gap-2">{d.posts.map((p, i) => <span key={i} className="flex items-center gap-1.5 text-xs"><BrandLogo brand={p.platform} size={18} /><StatusBadge status={p.status} /></span>)}</div>
          )}
        </div>
        <div className="space-y-3 text-sm">
          <div className="rounded-xl border border-violet-400/20 bg-white/5 p-3">
            <div className="text-xs text-violet-200/70">By</div><div className="font-medium">{d.user_name}</div><div className="text-xs text-violet-200/65">{d.user_email}</div>
            <div className="mt-2 flex flex-wrap gap-2"><StatusBadge status={d.status} /><Badge tone={RISK_TONE[d.risk.level]}>Risk {d.risk.level}{d.risk.score ? ` · ${d.risk.score}` : ""}</Badge></div>
            {d.risk.words.length > 0 && <div className="mt-2 text-xs text-red-200">Words found: {d.risk.words.join(", ")}</div>}
            {d.rejection_reason && <div className="mt-2 text-xs text-amber-200">Rejected: {d.rejection_reason}</div>}
          </div>
          {d.status === "pending_approval" && (
            <div className="space-y-2">
              <button type="button" disabled={busy} className="sf-btn h-9 w-full text-sm" onClick={() => run(() => send(`/jobs/${d.id}/approve`, "POST", {}), "Approved. It will publish now.")}>Approve</button>
              {needsBusiness && <Link href="/admin/approvals" className="block text-center text-xs text-purple-300 underline">Pick the business in Approval Workflows</Link>}
              <input className="sf-input" placeholder="Reason for rejecting" value={reason} onChange={(e) => setReason(e.target.value)} />
              <button type="button" disabled={busy || reason.trim().length < 3} className="h-9 w-full rounded-xl border border-red-400/40 bg-red-500/10 text-sm text-red-200 hover:bg-red-500/20"
                onClick={() => run(() => send(`/jobs/${d.id}/reject`, "POST", { reason }), "Rejected. The user was told why.")}>Reject</button>
            </div>
          )}
          {d.flagged
            ? <button type="button" disabled={busy} className="sf-btn-ghost h-9 w-full text-sm" onClick={() => run(() => send(`/admin/moderation/${d.id}/unflag`, "POST"), "Flag removed.")}>Remove flag</button>
            : <button type="button" disabled={busy} className="sf-btn-ghost h-9 w-full text-sm" onClick={() => run(() => send(`/admin/moderation/${d.id}/flag`, "POST", { reason: note || "Needs a closer look" }), "Flagged.")}>Flag for review</button>}
          <div>
            <div className="mb-1 font-semibold">Internal notes</div>
            <ul className="mb-2 max-h-36 space-y-1.5 overflow-y-auto text-xs">{d.notes.map((n) => <li key={n.id} className="rounded-lg bg-white/5 px-2 py-1.5">{n.detail?.note}<div className="text-violet-200/60">{n.admin} · {dateText(n.created_at, true)}</div></li>)}</ul>
            <div className="flex gap-2"><input className="sf-input" placeholder="Add a note" value={note} onChange={(e) => setNote(e.target.value)} />
              <button type="button" disabled={busy || !note.trim()} className="sf-btn h-10 px-3 text-sm" onClick={() => run(() => send(`/admin/moderation/${d.id}/note`, "POST", { text: note }).then(() => setNote("")), "Note added.")}>Add</button></div>
          </div>
        </div>
      </div>
    </Modal>
  );
}
 