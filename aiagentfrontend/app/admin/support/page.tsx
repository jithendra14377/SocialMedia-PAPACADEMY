"use client";
// Support & Tickets (design image 16). Users open tickets from Help & Support; replies notify them in the bell.
import { useEffect, useState } from "react";
import { CheckCircle2, Clock, Download, Inbox, LifeBuoy, Lock, Search, Send, Smile, Star, Timer } from "lucide-react";
import {
  Avatar, Badge, Donut, Empty, ErrorNote, Kpi, Legend, LineChart, Loading, Modal, PAP, PageHeader, Pager, Panel, StatusBadge, Tabs,
  dateText, downloadCsv, duration, num, send, title, useApi, useFlash,
} from "@/components/admin/kit";
import { timeAgo } from "@/lib/format";
 
type Ticket = { id: number; code: string; subject: string; category: string; priority: string; status: string; created_at: string; updated_at: string; rating: number | null; user_id: number; user_name: string; user_email: string; plan: string; assigned_id: number | null; assigned_name: string | null };
type Data = {
  items: Ticket[]; total: number; page: number; per_page: number;
  kpi: { total: number; total_delta: number | null; open: number; in_progress: number; resolved: number; resolved_delta: number | null; avg_resolution_seconds: number | null; resolution_delta: number | null; csat: number | null; ratings: number; csat_delta: number | null };
  by_status: Record<string, number>; by_priority: Record<string, number>; trend: number[]; labels: string[];
};
type Detail = Ticket & {
  first_response_at: string | null; resolved_at: string | null; assigned_admin_id: number | null;
  messages: { id: number; author_kind: "user" | "admin"; body: string; internal: boolean; created_at: string; author: string }[];
  activity: { action: string; detail: Record<string, unknown> | null; created_at: string; actor: string | null }[];
};
type Admin = { id: number; name: string; email: string };
const STATUS_COLOR: Record<string, string> = { open: PAP.teal, in_progress: PAP.blue, resolved: PAP.green, closed: PAP.muted };
 
export default function SupportAdminPage() {
  const flash = useFlash();
  const [tab, setTab] = useState("all");
  const [status, setStatus] = useState(""); const [priority, setPriority] = useState(""); const [assigned, setAssigned] = useState("");
  const [plan, setPlan] = useState(""); const [days, setDays] = useState(0);
  const [q, setQ] = useState(""); const [query, setQuery] = useState(""); const [page, setPage] = useState(1);
  const [open, setOpen] = useState<number | null>(null);
  useEffect(() => { const t = setTimeout(() => { setQuery(q.trim()); setPage(1); }, 350); return () => clearTimeout(t); }, [q]);
  const params = new URLSearchParams({ tab, status, priority, assigned, plan, days: String(days), q: query, page: String(page), per_page: "8" });
  const { data: d, error, reload } = useApi<Data>(`/admin/support/tickets?${params}`, 20000);
  const admins = useApi<Admin[]>("/admin/admins", 0);
  const plans = useApi<{ id: number; name: string }[]>("/admin/plans", 0);
 
  if (!d) return <>{error ? <ErrorNote text={error} /> : <Loading />}</>;
  const statusItems = Object.entries(d.by_status).map(([k, v]) => ({ label: title(k), value: v, color: STATUS_COLOR[k] }));
  return (
    <div className="space-y-4 pb-4">
      {flash.node}
      <PageHeader title="Support & Tickets" subtitle="Answer users, assign tickets and track how fast problems are solved."
        actions={<button type="button" className="sf-btn-ghost inline-flex h-10 items-center gap-2 px-3 text-sm" onClick={() => downloadCsv("tickets.csv",
          [["Ticket", "Subject", "User", "Email", "Plan", "Category", "Priority", "Status", "Assigned", "Created", "Updated", "Rating"],
            ...d.items.map((t) => [t.code, t.subject, t.user_name, t.user_email, t.plan, t.category, t.priority, t.status, t.assigned_name ?? "", t.created_at, t.updated_at, t.rating ?? ""])])}>
          <Download className="h-4 w-4" /> Export</button>} />
      <ErrorNote text={error} />
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3 2xl:grid-cols-6">
        <Kpi icon={Inbox} label="Total Tickets" onClick={() => { setTab("all"); setStatus(""); setPage(1); }} value={num(d.kpi.total)} delta={d.kpi.total_delta} spark={d.trend} />
        <Kpi icon={LifeBuoy} label="Open" onClick={() => { setStatus("open"); setPage(1); }} value={num(d.kpi.open)} color={PAP.amber} sub={<span className="text-xs text-violet-200/65">Waiting for a reply</span>} />
        <Kpi icon={Clock} label="In Progress" onClick={() => { setStatus("in_progress"); setPage(1); }} value={num(d.kpi.in_progress)} color={PAP.blue} sub={<span className="text-xs text-violet-200/65">Being worked on</span>} />
        <Kpi icon={CheckCircle2} label="Resolved (30 days)" onClick={() => { setStatus("resolved"); setPage(1); }} value={num(d.kpi.resolved)} delta={d.kpi.resolved_delta} color={PAP.green} />
        <Kpi icon={Timer} label="Avg. Resolution Time" value={duration(d.kpi.avg_resolution_seconds)} delta={d.kpi.resolution_delta} invert color={PAP.mint} />
        <Kpi icon={Smile} label="Customer Satisfaction" value={d.kpi.csat == null ? "—" : `${d.kpi.csat}/5`} delta={d.kpi.csat_delta} color={PAP.gold}
          sub={d.kpi.csat == null ? <span className="text-xs text-violet-200/65">No ratings yet</span> : undefined} />
      </div>
 
      <div className="grid gap-4 2xl:grid-cols-[1fr_320px]">
        <Panel pad={false} className="min-w-0">
          <div className="px-4 pt-3"><Tabs value={tab} onChange={(k) => { setTab(k); setPage(1); }} tabs={[
            { key: "all", label: "All Tickets" }, { key: "mine", label: "My Tickets" }, { key: "unassigned", label: "Unassigned" }, { key: "priority", label: "High Priority" }]} /></div>
          <div className="flex flex-wrap gap-2 p-4 pb-3">
            <div className="relative min-w-[200px] flex-1"><Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-violet-200/60" />
              <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search ticket ID, subject or user" className="sf-input pl-9" /></div>
            <select aria-label="Status" className="sf-input w-auto" value={status} onChange={(e) => { setStatus(e.target.value); setPage(1); }}>
              <option value="">All Status</option>{Object.keys(STATUS_COLOR).map((s) => <option key={s} value={s}>{title(s)}</option>)}</select>
            <select aria-label="Priority" className="sf-input w-auto" value={priority} onChange={(e) => { setPriority(e.target.value); setPage(1); }}>
              <option value="">All Priority</option>{["low", "medium", "high", "critical"].map((s) => <option key={s} value={s}>{title(s)}</option>)}</select>
            <select aria-label="Assigned to" className="sf-input w-auto" value={assigned} onChange={(e) => { setAssigned(e.target.value); setPage(1); }}>
              <option value="">Anyone</option>{admins.data?.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}</select>
            <select aria-label="Plan" className="sf-input w-auto" value={plan} onChange={(e) => { setPlan(e.target.value); setPage(1); }}>
              <option value="">All Plans</option>{plans.data?.map((p) => <option key={p.id} value={p.name}>{p.name}</option>)}</select>
            <select aria-label="Created" className="sf-input w-auto" value={days} onChange={(e) => { setDays(Number(e.target.value)); setPage(1); }}>
              <option value={0}>Any date</option><option value={7}>Last 7 days</option><option value={30}>Last 30 days</option><option value={90}>Last 90 days</option></select>
          </div>
          <div className="overflow-x-auto">
            <table className="sf-table w-full">
              <thead><tr><th>Ticket</th><th>User</th><th>Category</th><th>Priority</th><th>Status</th><th>Assigned</th><th>Created</th><th>Updated</th></tr></thead>
              <tbody>{d.items.map((t) => (
                <tr key={t.id} className="cursor-pointer" onClick={() => setOpen(t.id)}>
                  <td className="max-w-[280px]"><div className="text-xs text-violet-200/65">{t.code}</div><div className="truncate font-medium">{t.subject}</div></td>
                  <td><div className="flex items-center gap-2"><Avatar name={t.user_name} size={28} /><div className="min-w-0 leading-tight"><div className="truncate">{t.user_name}</div><div className="truncate text-xs text-violet-200/60">{t.plan}</div></div></div></td>
                  <td>{title(t.category)}</td><td><StatusBadge status={t.priority} /></td><td><StatusBadge status={t.status} /></td>
                  <td>{t.assigned_name ?? <span className="text-violet-200/55">Unassigned</span>}</td>
                  <td className="whitespace-nowrap">{dateText(t.created_at)}</td><td className="whitespace-nowrap">{timeAgo(t.updated_at)}</td>
                </tr>
              ))}</tbody>
            </table>
            {d.items.length === 0 && <Empty text="No tickets here." />}
          </div>
          <div className="px-4 pb-4"><Pager page={page} perPage={d.per_page} total={d.total} onPage={setPage} /></div>
        </Panel>
        <div className="space-y-4">
          <Panel title="Tickets by Status"><div className="flex items-center gap-3"><Donut items={statusItems} size={120} sub="Tickets" /><Legend items={statusItems} /></div></Panel>
          <Panel title="By Priority"><ul className="space-y-1.5 text-sm">{["critical", "high", "medium", "low"].map((p) => (
            <li key={p} className="flex justify-between"><StatusBadge status={p} /><b>{num(d.by_priority[p] ?? 0)}</b></li>
          ))}</ul></Panel>
          <Panel title="New tickets (30 days)"><LineChart labels={d.labels} height={140} series={[{ label: "Tickets", data: d.trend }]} /></Panel>
        </div>
      </div>
      {open !== null && <TicketModal id={open} admins={admins.data ?? []} onClose={() => setOpen(null)} onChanged={reload} flash={flash} />}
    </div>
  );
}
 
function TicketModal({ id, admins, onClose, onChanged, flash }: { id: number; admins: Admin[]; onClose: () => void; onChanged: () => void; flash: ReturnType<typeof useFlash> }) {
  const { data: t, reload } = useApi<Detail>(`/admin/support/tickets/${id}`, 15000);
  const [body, setBody] = useState(""); const [internal, setInternal] = useState(false); const [busy, setBusy] = useState(false);
  async function run(fn: () => Promise<unknown>, msg: string) {
    setBusy(true);
    try { await fn(); await reload(); onChanged(); flash.ok(msg); } catch (e) { flash.fail(e); } finally { setBusy(false); }
  }
  if (!t) return <Modal open onClose={onClose} title="Ticket"><Loading /></Modal>;
  const patch = (b: Record<string, unknown>, msg: string) => run(() => send(`/admin/support/tickets/${t.id}`, "PATCH", b), msg);
  return (
    <Modal open wide onClose={onClose} title={`${t.code} · ${t.subject}`}>
      <div className="grid gap-4 md:grid-cols-[1fr_250px]">
        <div className="flex min-h-[360px] flex-col">
          <div className="flex-1 space-y-3 overflow-y-auto pr-1" style={{ maxHeight: 420 }}>
            {t.messages.map((m) => (
              <div key={m.id} className={`flex ${m.author_kind === "admin" ? "justify-end" : "justify-start"}`}>
                <div className={`max-w-[85%] rounded-2xl px-4 py-2.5 text-sm ${m.internal ? "border border-dashed border-amber-400/50 bg-amber-400/10" : m.author_kind === "admin" ? "bg-purple-500/20" : "border border-violet-400/20 bg-white/5"}`}>
                  <div className="mb-1 flex items-center gap-1 text-xs text-violet-200/70">{m.internal && <Lock className="h-3 w-3" />}{m.author}{m.internal ? " · internal note" : ""} · {timeAgo(m.created_at)}</div>
                  <p className="whitespace-pre-wrap">{m.body}</p>
                </div>
              </div>
            ))}
          </div>
          <form className="mt-3 space-y-2" onSubmit={(e) => { e.preventDefault(); if (body.trim()) run(() => send(`/admin/support/tickets/${t.id}/messages`, "POST", { body: body.trim(), internal }).then(() => setBody("")), internal ? "Note added." : "Reply sent. The user was notified."); }}>
            <textarea className="sf-input" rows={3} value={body} onChange={(e) => setBody(e.target.value)} placeholder={internal ? "Internal note (only admins see it)" : "Write a reply to the user"} />
            <div className="flex items-center justify-between">
              <label className="flex items-center gap-2 text-xs"><input type="checkbox" className="sf-check" checked={internal} onChange={(e) => setInternal(e.target.checked)} /> Internal note</label>
              <button type="submit" disabled={busy || !body.trim()} className="sf-btn inline-flex h-9 items-center gap-2 px-4 text-sm"><Send className="h-4 w-4" /> {internal ? "Add note" : "Send reply"}</button>
            </div>
          </form>
        </div>
        <div className="space-y-3 text-sm">
          <div className="rounded-xl border border-violet-400/20 bg-white/5 p-3">
            <div className="flex items-center gap-2"><Avatar name={t.user_name} size={32} /><div className="min-w-0"><div className="truncate font-medium">{t.user_name}</div><div className="truncate text-xs text-violet-200/65">{t.user_email}</div></div></div>
            <div className="mt-2 text-xs text-violet-200/70">{t.plan} · {title(t.category)}</div>
            <div className="mt-1 text-xs text-violet-200/70">Opened {dateText(t.created_at, true)}</div>
            {t.first_response_at && <div className="text-xs text-violet-200/70">First reply {timeAgo(t.first_response_at)}</div>}
            {t.rating && <div className="mt-1 flex items-center gap-1 text-xs text-fuchsia-300"><Star className="h-3.5 w-3.5 fill-fuchsia-400" /> Rated {t.rating}/5</div>}
          </div>
          <label className="block"><span className="mb-1 block text-xs text-violet-200/75">Status</span>
            <select className="sf-input" value={t.status} disabled={busy} onChange={(e) => patch({ status: e.target.value }, "Status updated.")}>
              {["open", "in_progress", "resolved", "closed"].map((s) => <option key={s} value={s}>{title(s)}</option>)}</select></label>
          <label className="block"><span className="mb-1 block text-xs text-violet-200/75">Priority</span>
            <select className="sf-input" value={t.priority} disabled={busy} onChange={(e) => patch({ priority: e.target.value }, "Priority updated.")}>
              {["low", "medium", "high", "critical"].map((s) => <option key={s} value={s}>{title(s)}</option>)}</select></label>
          <label className="block"><span className="mb-1 block text-xs text-violet-200/75">Assigned to</span>
            <select className="sf-input" value={t.assigned_admin_id ?? ""} disabled={busy} onChange={(e) => patch(e.target.value ? { assigned_admin_id: Number(e.target.value) } : { unassign: true }, "Assignment updated.")}>
              <option value="">Unassigned</option>{admins.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}</select></label>
          <div>
            <div className="mb-1 text-xs text-violet-200/75">Activity</div>
            <ul className="max-h-40 space-y-1 overflow-y-auto text-xs">{t.activity.map((a, i) => (
              <li key={i} className="rounded-lg bg-white/5 px-2 py-1">{a.actor ?? "System"} · {title(a.action)}{a.detail?.status ? ` → ${title(String(a.detail.status))}` : ""}<div className="text-violet-200/55">{timeAgo(a.created_at)}</div></li>
            ))}</ul>
          </div>
          <Badge tone="slate">Updated {timeAgo(t.updated_at)}</Badge>
        </div>
      </div>
    </Modal>
  );
}
 