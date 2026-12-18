"use client";
// Audit Logs (design image 14). Every sign-in, change and admin action is written to audit_log with IP and result.
import { useEffect, useState } from "react";
import { useQueryParam } from "@/lib/useQueryParam";
import { AlertTriangle, Download, FileText, KeyRound, Search, ShieldAlert, Trash2, UserCog, Users, Webhook } from "lucide-react";
import {
  Avatar, Badge, Donut, Empty, ErrorNote, Field, Kpi, Legend, LineChart, Loading, Modal, PAP, PageHeader, Pager, Panel, StatusBadge,
  dateText, downloadCsv, num, send, title, useApi, useFlash,
} from "@/components/admin/kit";
import { timeAgo } from "@/lib/format";
 
type Log = { id: number; created_at: string; action: string; job_id: number | null; detail: Record<string, unknown> | null; ip: string | null; status: string; event_type: string; actor: string | null; actor_email: string | null; actor_admin_id: number | null };
type Data = {
  items: Log[]; total: number; page: number; per_page: number;
  kpi: { total: number; total_delta: number | null; user: number; user_delta: number | null; security: number; security_delta: number | null; admin: number; admin_delta: number | null; api: number; api_delta: number | null; logins: number; logins_delta: number | null };
  distribution: Record<string, number>; trend: number[]; labels: string[];
  alerts: { level: "critical" | "warn"; text: string; ip: string | null; at: string }[]; retention_days: number;
};
const TYPE_COLOR: Record<string, string> = { user: PAP.teal, security: PAP.red, admin: PAP.gold, integration: PAP.blue, workflow: PAP.mint, system: PAP.muted };
const TYPE_TONE: Record<string, string> = { user: "teal", security: "red", admin: "gold", integration: "blue", workflow: "green", system: "slate" };
 
function describe(l: Log) {
  const d = l.detail ?? {};
  const bits = Object.entries(d).filter(([, v]) => v != null && typeof v !== "object").slice(0, 3).map(([k, v]) => `${title(k)}: ${String(v)}`);
  return [l.job_id ? `POST-${100000 + l.job_id}` : "", ...bits].filter(Boolean).join(" · ");
}
 
export default function AuditPage() {
  const flash = useFlash();
  const [type, setType] = useState(""); const [status, setStatus] = useState(""); const [days, setDays] = useState(30);
  const [uq, setUq] = useState(""); const [userQ, setUserQ] = useState("");
  const [q, setQ] = useState(""); const [query, setQuery] = useState(""); const [page, setPage] = useState(1);
  const [open, setOpen] = useState<Log | null>(null);
  const [retention, setRetention] = useState<number | null>(null);
  useEffect(() => { const t = setTimeout(() => { setQuery(q.trim()); setUserQ(uq.trim()); setPage(1); }, 350); return () => clearTimeout(t); }, [q, uq]);
  const adminFilter = useQueryParam("admin") ?? "";   // the Super Admin opens one admin's activity from Admins > Activity
  const params = new URLSearchParams({ type, status, days: String(days), user_q: userQ, q: query, page: String(page), per_page: "10", admin: adminFilter });
  const { data: d, error, reload } = useApi<Data>(`/admin/audit-logs?${params}`, 20000);
  useEffect(() => { if (d && retention === null) setRetention(d.retention_days); }, [d, retention]);
 
  async function exportCsv() {
    try {
      const all = await send<Data>(`/admin/audit-logs?${new URLSearchParams({ type, status, days: String(days), user_q: userQ, q: query, page: "1", per_page: "1000" })}`, "GET");
      downloadCsv("audit-logs.csv", [["Time", "User", "Email", "Event type", "Action", "Details", "IP", "Status"],
        ...all.items.map((l) => [l.created_at, l.actor ?? "System", l.actor_email ?? "", l.event_type, l.action, describe(l), l.ip ?? "", l.status])]);
    } catch (e) { flash.fail(e); }
  }
  async function saveRetention() {
    try { await send("/admin/audit-logs/retention", "PUT", { retention_days: retention }); flash.ok("Retention saved."); } catch (e) { flash.fail(e); }
  }
  async function cleanup() {
    if (!window.confirm(`Delete audit logs older than ${retention} days? This cannot be undone.`)) return;
    try { const r = await send<{ deleted: number }>("/admin/audit-logs/cleanup", "POST"); await reload(); flash.ok(`${num(r.deleted)} old log(s) deleted.`); } catch (e) { flash.fail(e); }
  }
 
  if (!d) return <>{error ? <ErrorNote text={error} /> : <Loading />}</>;
  const dist = Object.entries(d.distribution).map(([k, v]) => ({ label: title(k), value: v, color: TYPE_COLOR[k] }));
  return (
    <div className="space-y-4 pb-4">
      {flash.node}
      <PageHeader title="Audit Logs" subtitle="Who did what, when and from where."
        actions={<button type="button" onClick={exportCsv} className="sf-btn inline-flex h-10 items-center gap-2 px-4 text-sm"><Download className="h-4 w-4" /> Export Logs</button>} />
      <ErrorNote text={error} />
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3 2xl:grid-cols-6">
        <Kpi icon={FileText} label="Total Events" value={num(d.kpi.total)} delta={d.kpi.total_delta} spark={d.trend} />
        <Kpi icon={Users} label="User Activities" value={num(d.kpi.user)} delta={d.kpi.user_delta} color={PAP.blue} />
        <Kpi icon={ShieldAlert} label="Security Events" value={num(d.kpi.security)} delta={d.kpi.security_delta} color={PAP.red} invert />
        <Kpi icon={UserCog} label="Admin Actions" value={num(d.kpi.admin)} delta={d.kpi.admin_delta} color={PAP.gold} />
        <Kpi icon={Webhook} label="API Requests" value={num(d.kpi.api)} delta={d.kpi.api_delta} color={PAP.mint} />
        <Kpi icon={KeyRound} label="Logins" value={num(d.kpi.logins)} delta={d.kpi.logins_delta} color={PAP.green} />
      </div>
 
      <div className="grid gap-4 2xl:grid-cols-[1fr_330px]">
        <Panel pad={false} className="min-w-0">
          <div className="flex flex-wrap gap-2 p-4 pb-3">
            <div className="relative min-w-[200px] flex-1"><Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-violet-200/60" />
              <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search action, IP or details" className="sf-input pl-9" /></div>
            <input value={uq} onChange={(e) => setUq(e.target.value)} placeholder="User name or email" className="sf-input w-48" />
            <select aria-label="Event type" className="sf-input w-auto" value={type} onChange={(e) => { setType(e.target.value); setPage(1); }}>
              <option value="">All Events</option>{Object.keys(TYPE_COLOR).map((k) => <option key={k} value={k}>{title(k)}</option>)}</select>
            <select aria-label="Status" className="sf-input w-auto" value={status} onChange={(e) => { setStatus(e.target.value); setPage(1); }}>
              <option value="">All Status</option><option value="success">Success</option><option value="failed">Failed</option></select>
            <select aria-label="Date range" className="sf-input w-auto" value={days} onChange={(e) => { setDays(Number(e.target.value)); setPage(1); }}>
              <option value={1}>Last 24 hours</option><option value={7}>Last 7 days</option><option value={30}>Last 30 days</option><option value={90}>Last 90 days</option><option value={0}>All time</option></select>
          </div>
          <div className="overflow-x-auto">
            <table className="sf-table w-full">
              <thead><tr><th>Time</th><th>User</th><th>Event</th><th>Action</th><th>Details</th><th>IP Address</th><th>Status</th></tr></thead>
              <tbody>{d.items.map((l) => (
                <tr key={l.id} className="cursor-pointer" onClick={() => setOpen(l)}>
                  <td className="whitespace-nowrap"><div>{dateText(l.created_at, true)}</div><div className="text-xs text-violet-200/60">{timeAgo(l.created_at)}</div></td>
                  <td><div className="flex items-center gap-2"><Avatar name={l.actor ?? "System"} size={28} />
                    <div className="min-w-0 leading-tight"><div className="truncate">{l.actor ?? "System"}</div><div className="truncate text-xs text-violet-200/60">{l.actor_admin_id ? "Admin" : l.actor_email ?? ""}</div></div></div></td>
                  <td><Badge tone={TYPE_TONE[l.event_type] ?? "slate"}>{title(l.event_type)}</Badge></td>
                  <td>{title(l.action)}</td>
                  <td className="max-w-[260px] truncate text-xs text-violet-200/75">{describe(l) || "—"}</td>
                  <td className="whitespace-nowrap font-mono text-xs">{l.ip ?? "—"}</td>
                  <td><StatusBadge status={l.status} /></td>
                </tr>
              ))}</tbody>
            </table>
            {d.items.length === 0 && <Empty text="No events match these filters." />}
          </div>
          <div className="px-4 pb-4"><Pager page={page} perPage={d.per_page} total={d.total} onPage={setPage} /></div>
        </Panel>
        <div className="space-y-4">
          <Panel title="Event Types"><div className="flex items-center gap-3"><Donut items={dist} size={120} sub="Events" /><Legend items={dist} /></div></Panel>
          <Panel title="Activity Trend"><LineChart labels={d.labels} height={140} series={[{ label: "Events", data: d.trend }]} /></Panel>
          <Panel title="Security Alerts">
            {d.alerts.length === 0 ? <Empty text="No security alerts. 🎉" /> : (
              <ul className="space-y-2 text-sm">{d.alerts.map((a, i) => (
                <li key={i} className={`flex gap-2 rounded-lg px-3 py-2 ${a.level === "critical" ? "bg-red-500/10 text-red-200" : "bg-amber-400/10 text-amber-200"}`}>
                  <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" /><div><div>{a.text}</div><div className="text-xs opacity-75">{a.ip ?? ""} · {timeAgo(a.at)}</div></div>
                </li>
              ))}</ul>
            )}
          </Panel>
          <Panel title="Log Retention">
            <Field label="Keep logs for (days)"><input className="sf-input" type="number" min={30} max={3650} value={retention ?? 365} onChange={(e) => setRetention(Number(e.target.value))} /></Field>
            <div className="mt-3 flex gap-2">
              <button type="button" onClick={saveRetention} className="sf-btn h-9 flex-1 text-sm">Save</button>
              <button type="button" onClick={cleanup} className="inline-flex h-9 items-center gap-1 rounded-xl border border-red-400/30 px-3 text-sm text-red-200 hover:bg-red-500/10"><Trash2 className="h-4 w-4" /> Clean up</button>
            </div>
          </Panel>
        </div>
      </div>
      {open && (
        <Modal open onClose={() => setOpen(null)} title={title(open.action)}>
          <dl className="grid grid-cols-[120px_1fr] gap-y-2 text-sm">
            <dt className="text-violet-200/70">When</dt><dd>{dateText(open.created_at, true)}</dd>
            <dt className="text-violet-200/70">User</dt><dd>{open.actor ?? "System"} {open.actor_email && <span className="text-violet-200/65">({open.actor_email})</span>}</dd>
            <dt className="text-violet-200/70">Event type</dt><dd>{title(open.event_type)}</dd>
            <dt className="text-violet-200/70">IP address</dt><dd className="font-mono">{open.ip ?? "—"}</dd>
            <dt className="text-violet-200/70">Status</dt><dd><StatusBadge status={open.status} /></dd>
          </dl>
          {open.detail && <pre className="mt-3 max-h-64 overflow-auto rounded-xl bg-black/30 p-3 text-xs">{JSON.stringify(open.detail, null, 2)}</pre>}
        </Modal>
      )}
    </div>
  );
}
 