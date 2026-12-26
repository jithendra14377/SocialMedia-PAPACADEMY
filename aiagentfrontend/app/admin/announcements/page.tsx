"use client";
// Announcements (design image 15). Published announcements show as a banner on the users' screens and in the bell;
// with email on (and SMTP set up) they are emailed too. Scheduled ones go out at their time.
import { useEffect, useState } from "react";
import { CalendarClock, Eye, FileEdit, Megaphone, Pencil, Plus, Search, Send, Trash2, Users } from "lucide-react";
import {
  Badge, Empty, ErrorNote, Field, Kpi, Loading, Modal, PAP, PageHeader, Pager, Panel, StatusBadge, Tabs, Toggle,
  dateText, num, send, title, useApi, useFlash,
} from "@/components/admin/kit";
 
type Ann = {
  id: number; title: string; message: string; type: string; audience: string[]; status: string; state: string;
  publish_at: string | null; expires_at: string | null; send_in_app: boolean; send_email: boolean; created_at: string; views: number; reach: number;
};
type Data = {
  items: Ann[]; total: number; page: number; per_page: number;
  counts: { all: number; published: number; scheduled: number; draft: number; expired: number };
  kpi: { views: number; reach: number; this_month: number }; plans: string[]; email_ready: boolean;
};
const TYPES = ["general", "feature", "promotion", "maintenance", "update", "event", "policy"];
const TYPE_TONE: Record<string, string> = { general: "slate", feature: "teal", promotion: "gold", maintenance: "amber", update: "blue", event: "green", policy: "red" };
 
const toLocal = (iso: string | null) => (iso ? new Date(new Date(iso).getTime() - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 16) : "");
const fromLocal = (v: string) => (v ? new Date(v).toISOString() : null);
 
export default function AnnouncementsPage() {
  const flash = useFlash();
  const [tab, setTab] = useState("all");
  const [q, setQ] = useState(""); const [query, setQuery] = useState(""); const [page, setPage] = useState(1);
  const [edit, setEdit] = useState<Ann | "new" | null>(null);
  useEffect(() => { const t = setTimeout(() => { setQuery(q.trim()); setPage(1); }, 350); return () => clearTimeout(t); }, [q]);
  const { data: d, error, reload } = useApi<Data>(`/admin/announcements?${new URLSearchParams({ tab, q: query, page: String(page), per_page: "8" })}`);
 
  async function remove(a: Ann) {
    if (!window.confirm(`Delete "${a.title}"?`)) return;
    try { await send(`/admin/announcements/${a.id}`, "DELETE"); await reload(); flash.ok("Deleted."); } catch (e) { flash.fail(e); }
  }
  if (!d) return <>{error ? <ErrorNote text={error} /> : <Loading />}</>;
  const c = d.counts;
  return (
    <div className="space-y-4 pb-4">
      {flash.node}
      <PageHeader title="Announcements" subtitle="Tell users about new features, offers and maintenance."
        actions={<button type="button" onClick={() => setEdit("new")} className="sf-btn inline-flex h-10 items-center gap-2 px-4 text-sm"><Plus className="h-4 w-4" /> Create Announcement</button>} />
      <ErrorNote text={error} />
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3 2xl:grid-cols-6">
        <Kpi icon={Megaphone} label="Total" onClick={() => { setTab("all"); setPage(1); }} value={num(c.all)} sub={<span className="text-xs text-violet-200/65">{num(d.kpi.this_month)} created this month</span>} />
        <Kpi icon={Send} label="Published" onClick={() => { setTab("published"); setPage(1); }} value={num(c.published)} color={PAP.green} sub={<span className="text-xs text-violet-200/65">Live now</span>} />
        <Kpi icon={CalendarClock} label="Scheduled" onClick={() => { setTab("scheduled"); setPage(1); }} value={num(c.scheduled)} color={PAP.blue} sub={<span className="text-xs text-violet-200/65">Go out at their time</span>} />
        <Kpi icon={FileEdit} label="Drafts" onClick={() => { setTab("draft"); setPage(1); }} value={num(c.draft)} color={PAP.muted} sub={<span className="text-xs text-violet-200/65">{num(c.expired)} expired</span>} />
        <Kpi icon={Eye} label="Total Views" value={num(d.kpi.views)} color={PAP.gold} sub={<span className="text-xs text-violet-200/65">Times users saw a banner</span>} />
        <Kpi icon={Users} label="Users Reached" value={num(d.kpi.reach)} color={PAP.mint} sub={<span className="text-xs text-violet-200/65">Different users</span>} />
      </div>
 
      <Panel pad={false}>
        <div className="flex flex-wrap items-end justify-between gap-2 px-4 pt-3">
          <Tabs value={tab} onChange={(k) => { setTab(k); setPage(1); }} tabs={[
            { key: "all", label: "All", count: c.all }, { key: "published", label: "Published", count: c.published },
            { key: "scheduled", label: "Scheduled", count: c.scheduled }, { key: "draft", label: "Drafts", count: c.draft }, { key: "expired", label: "Expired", count: c.expired }]} />
          <div className="relative mb-2 w-64"><Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-violet-200/60" />
            <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search announcements" className="sf-input pl-9" /></div>
        </div>
        <div className="overflow-x-auto pt-2">
          <table className="sf-table w-full">
            <thead><tr><th>Announcement</th><th>Type</th><th>Audience</th><th>Status</th><th>Publish</th><th>Expires</th><th>Channels</th><th>Views</th><th className="text-right">Actions</th></tr></thead>
            <tbody>{d.items.map((a) => (
              <tr key={a.id}>
                <td className="max-w-[320px]"><div className="truncate font-medium">{a.title}</div><div className="truncate text-xs text-violet-200/65">{a.message}</div></td>
                <td><Badge tone={TYPE_TONE[a.type] ?? "slate"}>{title(a.type)}</Badge></td>
                <td className="text-xs">{a.audience.includes("all") ? "All users" : a.audience.join(", ")}<div className="text-violet-200/60">{num(a.reach)} users</div></td>
                <td><StatusBadge status={a.state} /></td>
                <td className="whitespace-nowrap">{dateText(a.publish_at, true)}</td>
                <td className="whitespace-nowrap">{a.expires_at ? dateText(a.expires_at, true) : "Never"}</td>
                <td className="text-xs">{[a.send_in_app && "In-app", a.send_email && "Email"].filter(Boolean).join(" + ") || "—"}</td>
                <td>{num(a.views)}</td>
                <td><div className="flex justify-end gap-1">
                  <button type="button" aria-label="Edit" onClick={() => setEdit(a)} className="rounded-lg p-1.5 hover:bg-white/10"><Pencil className="h-4 w-4" /></button>
                  <button type="button" aria-label="Delete" onClick={() => remove(a)} className="rounded-lg p-1.5 text-red-300 hover:bg-red-500/10"><Trash2 className="h-4 w-4" /></button>
                </div></td>
              </tr>
            ))}</tbody>
          </table>
          {d.items.length === 0 && <Empty text="No announcements here yet." />}
        </div>
        <div className="px-4 pb-4"><Pager page={page} perPage={d.per_page} total={d.total} onPage={setPage} /></div>
      </Panel>
      {edit && <Editor ann={edit === "new" ? null : edit} plans={d.plans} emailReady={d.email_ready} onClose={() => setEdit(null)}
        onSaved={async (st) => { setEdit(null); await reload(); flash.ok(st === "draft" ? "Saved as draft." : st === "scheduled" ? "Scheduled." : "Published to users."); }} flash={flash} />}
    </div>
  );
}
 
function Editor({ ann, plans, emailReady, onClose, onSaved, flash }: {
  ann: Ann | null; plans: string[]; emailReady: boolean; onClose: () => void; onSaved: (status: string) => void; flash: ReturnType<typeof useFlash>;
}) {
  const [f, setF] = useState({
    title: ann?.title ?? "", message: ann?.message ?? "", type: ann?.type ?? "general", audience: ann?.audience ?? ["all"],
    publish_at: toLocal(ann?.publish_at ?? null), expires_at: toLocal(ann?.expires_at ?? null),
    send_in_app: ann?.send_in_app ?? true, send_email: ann?.send_email ?? false,
  });
  const [busy, setBusy] = useState(false);
  async function save(action: "draft" | "publish") {
    setBusy(true);
    try {
      const body = { ...f, publish_at: fromLocal(f.publish_at), expires_at: fromLocal(f.expires_at), action };
      const r = await send<{ status: string }>(ann ? `/admin/announcements/${ann.id}` : "/admin/announcements", ann ? "PUT" : "POST", body);
      onSaved(r.status);
    } catch (e) { flash.fail(e); } finally { setBusy(false); }
  }
  const all = f.audience.includes("all");
  const toggleAud = (p: string) => setF({ ...f, audience: f.audience.includes(p) ? f.audience.filter((x) => x !== p) : [...f.audience.filter((x) => x !== "all"), p] });
  const future = f.publish_at && new Date(f.publish_at) > new Date();
  return (
    <Modal open wide onClose={onClose} title={ann ? "Edit announcement" : "Create announcement"} footer={<>
      <button type="button" onClick={onClose} className="sf-btn-ghost h-10 px-4 text-sm">Cancel</button>
      <button type="button" disabled={busy} onClick={() => save("draft")} className="sf-btn-ghost h-10 px-4 text-sm">Save as draft</button>
      <button type="button" disabled={busy || f.title.trim().length < 3 || f.message.trim().length < 3} onClick={() => save("publish")} className="sf-btn h-10 px-4 text-sm">{future ? "Schedule" : "Publish now"}</button></>}>
      <div className="grid gap-4 md:grid-cols-[1fr_280px]">
        <div className="space-y-3">
          <Field label="Title"><input className="sf-input" maxLength={120} value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} /></Field>
          <Field label={`Message (${f.message.length}/500)`}><textarea className="sf-input" rows={4} maxLength={500} value={f.message} onChange={(e) => setF({ ...f, message: e.target.value })} /></Field>
          <Field label="Type"><select className="sf-input" value={f.type} onChange={(e) => setF({ ...f, type: e.target.value })}>{TYPES.map((t) => <option key={t} value={t}>{title(t)}</option>)}</select></Field>
          <Field label="Audience"><div className="flex flex-wrap gap-2">
            <button type="button" onClick={() => setF({ ...f, audience: ["all"] })} className={`rounded-full border px-3 py-1 text-xs ${all ? "border-purple-400 bg-purple-500/15" : "border-violet-400/25"}`}>All users</button>
            {plans.map((p) => <button key={p} type="button" onClick={() => toggleAud(p)} className={`rounded-full border px-3 py-1 text-xs ${f.audience.includes(p) ? "border-purple-400 bg-purple-500/15" : "border-violet-400/25"}`}>{p}</button>)}
          </div></Field>
          <div className="grid grid-cols-2 gap-3">
            <Field label="Publish at" hint="Empty = now"><input className="sf-input" type="datetime-local" value={f.publish_at} onChange={(e) => setF({ ...f, publish_at: e.target.value })} /></Field>
            <Field label="Expires at" hint="Empty = never"><input className="sf-input" type="datetime-local" value={f.expires_at} onChange={(e) => setF({ ...f, expires_at: e.target.value })} /></Field>
          </div>
          <div className="flex flex-wrap gap-6 text-sm">
            <label className="flex items-center gap-2"><Toggle checked={f.send_in_app} onChange={(v) => setF({ ...f, send_in_app: v })} label="In-app" /> In-app banner + bell</label>
            <label className="flex items-center gap-2"><Toggle checked={f.send_email} disabled={!emailReady} onChange={(v) => setF({ ...f, send_email: v })} label="Email" /> Email {!emailReady && <span className="text-xs text-violet-200/60">(set up SMTP first)</span>}</label>
          </div>
        </div>
        <div>
          <div className="mb-2 text-sm text-violet-200/80">Preview</div>
          <div className="flex gap-3 rounded-xl border border-cyan-300/40 bg-cyan-400/10 px-4 py-3 text-sm">
            <Megaphone className="mt-0.5 h-4 w-4 shrink-0 text-cyan-300" />
            <div><b>{f.title || "Your title"}</b> <span className="text-violet-100/90">{f.message || "Your message shows here."}</span></div>
          </div>
          <p className="mt-2 text-xs text-violet-200/60">Users see this at the top of their screens until they close it or it expires.</p>
        </div>
      </div>
    </Modal>
  );
}
 