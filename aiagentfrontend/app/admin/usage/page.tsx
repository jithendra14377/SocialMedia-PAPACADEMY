"use client";
// Usage & Quotas (design image 7). Usage is counted from content jobs, files, API requests and workflow runs.
import { useState } from "react";
import Link from "next/link";
import { AlertTriangle, CheckCircle2, Cpu, Download, HardDrive, Info, Network, Pencil, Video, Webhook } from "lucide-react";
import {
  BarList, Donut, Empty, ErrorNote, Field, Kpi, Legend, LineChart, Loading, Meter, Modal, PAP, PageHeader, Panel, Toggle,
  bytes, compact, downloadCsv, limitText, num, send, useApi, useFlash,
} from "@/components/admin/kit";
 
type Usage = {
  days: number; labels: string[];
  kpi: { content: number; content_delta: number | null; video: number; video_delta: number | null; api: number; api_delta: number | null;
    storage_bytes: number; storage_quota_gb: number; workflows: number; workflows_delta: number | null };
  series: { content: number[]; video: number[]; image: number[]; api: number[]; workflows: number[] };
  by_plan: { plan: string; n: number }[]; users_by_plan: Record<string, number>;
  global: { key: string; label: string; used: number; limit: number }[];
  plans: { id: number; name: string; limits: Record<string, number>; price_month: number }[];
  feature: { key: string; label: string; value: number }[];
  heavy: { id: number; name: string; email: string; plan: string; used: number; lim: number; pct: number }[];
  alerts: { level: "ok" | "info" | "warn" | "danger"; text: string }[];
  policies: { enforce: boolean; auto_suspend: boolean; alerts: boolean };
};
const COLS: [string, string][] = [["ai_content", "AI Content"], ["video", "Videos"], ["social_accounts", "Accounts"], ["workflows", "Workflows"], ["storage_gb", "Storage GB"], ["api_requests", "API Requests"], ["team_members", "Team"]];
 
export default function UsagePage() {
  const flash = useFlash();
  const [days, setDays] = useState(30);
  const { data: d, error, reload } = useApi<Usage>(`/admin/usage?days=${days}`);
  const [editGlobal, setEditGlobal] = useState(false);
 
  async function policy(key: "enforce" | "auto_suspend" | "alerts", v: boolean) {
    try { await send("/admin/usage/policies", "PUT", { [key]: v }); await reload(); flash.ok("Policy saved."); } catch (e) { flash.fail(e); }
  }
  if (!d) return <>{error ? <ErrorNote text={error} /> : <Loading />}</>;
  const storageLimit = d.kpi.storage_quota_gb * 1024 ** 3;
  const planItems = d.by_plan.map((p) => ({ label: p.plan, value: p.n }));
 
  return (
    <div className="space-y-4 pb-4">
      {flash.node}
      <PageHeader title="Usage & Quotas" subtitle="How much of the platform is being used, and the limits for each plan."
        actions={<>
          <select aria-label="Period" className="sf-input w-auto" value={days} onChange={(e) => setDays(Number(e.target.value))}>
            <option value={7}>Last 7 days</option><option value={30}>Last 30 days</option><option value={90}>Last 90 days</option></select>
          <button type="button" className="sf-btn-ghost inline-flex h-10 items-center gap-2 px-3 text-sm" onClick={() => downloadCsv(`usage-${days}d.csv`,
            [["Date", "AI content", "Videos", "Images", "API requests", "Workflow runs"], ...d.labels.map((l, i) => [l, d.series.content[i], d.series.video[i], d.series.image[i], d.series.api[i], d.series.workflows[i]])])}>
            <Download className="h-4 w-4" /> Export</button>
        </>} />
      <ErrorNote text={error} />
 
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-5">
        <Kpi icon={Cpu} label="AI Content Generated" href="/admin/moderation" value={num(d.kpi.content)} delta={d.kpi.content_delta} spark={d.series.content} />
        <Kpi icon={Video} label="Videos Generated" href="/admin/moderation" value={num(d.kpi.video)} delta={d.kpi.video_delta} spark={d.series.video} color={PAP.blue} />
        <Kpi icon={Webhook} label="API Requests" href="/admin/audit" value={compact(d.kpi.api)} delta={d.kpi.api_delta} spark={d.series.api} color={PAP.gold} />
        <Kpi icon={HardDrive} label="Storage Used" href="/admin/settings" value={bytes(d.kpi.storage_bytes)} color={PAP.mint}
          sub={<div className="space-y-1"><Meter used={d.kpi.storage_bytes} limit={storageLimit} /><span className="text-xs text-violet-200/65">of {d.kpi.storage_quota_gb} GB platform storage</span></div>} />
        <Kpi icon={Network} label="Workflow Runs" href="/admin/workflows" value={num(d.kpi.workflows)} delta={d.kpi.workflows_delta} spark={d.series.workflows} color={PAP.amber} />
      </div>
 
      <div className="grid gap-4 xl:grid-cols-[1.5fr_1fr]">
        <Panel title="Usage Overview">
          <LineChart labels={d.labels} height={240} series={[
            { label: "AI content", data: d.series.content, color: PAP.teal }, { label: "Videos", data: d.series.video, color: PAP.blue },
            { label: "Images", data: d.series.image, color: PAP.gold }, { label: "Workflow runs", data: d.series.workflows, color: PAP.amber },
          ]} />
        </Panel>
        <Panel title="Global Quota Usage (this month)" actions={<button type="button" onClick={() => setEditGlobal(true)} className="sf-btn-ghost inline-flex h-8 items-center gap-1 px-3 text-xs"><Pencil className="h-3.5 w-3.5" /> Edit</button>}>
          <div className="space-y-3.5">
            {d.global.map((g) => {
              const fmt = g.key === "storage_gb" ? (n: number) => `${num(Math.round(n * 10) / 10)} GB` : compact;
              return (
                <div key={g.key} className="text-sm">
                  <div className="mb-1 flex justify-between"><span className="text-violet-200/85">{g.label}</span>
                    <span>{fmt(g.used)} / {g.limit < 0 ? "Unlimited" : fmt(g.limit)} <span className="text-xs text-violet-200/60">{g.limit > 0 ? `${Math.round((g.used / g.limit) * 100)}%` : ""}</span></span></div>
                  <Meter used={g.used} limit={g.limit} />
                </div>
              );
            })}
          </div>
        </Panel>
      </div>
 
      <Panel pad={false} title="Plan Quotas" actions={<Link href="/admin/plans" className="sf-btn-ghost mr-4 inline-flex h-8 items-center px-3 text-xs">Edit in Plans</Link>}>
        <div className="overflow-x-auto px-1 pb-3">
          <table className="sf-table w-full">
            <thead><tr><th>Plan</th>{COLS.map(([, l]) => <th key={l}>{l}</th>)}<th>Users</th></tr></thead>
            <tbody>{d.plans.map((p) => (
              <tr key={p.id}><td className="font-medium">{p.name}</td>
                {COLS.map(([k]) => <td key={k}>{limitText(p.limits[k])}</td>)}
                <td>{num(d.users_by_plan[p.name] ?? 0)}</td></tr>
            ))}</tbody>
          </table>
        </div>
      </Panel>
 
      <div className="grid gap-4 lg:grid-cols-2 2xl:grid-cols-4">
        <Panel title="Usage by Plan (AI content)">{planItems.length === 0 ? <Empty text="No content in this period." /> : <div className="flex items-center gap-3"><Donut items={planItems} size={120} sub="Jobs" /><Legend items={planItems} /></div>}</Panel>
        <Panel title="Usage by Feature"><BarList items={d.feature.map((f) => ({ label: f.label, value: f.value }))} /></Panel>
        <Panel title="Top Heavy Users (AI content)">
          {d.heavy.length === 0 ? <Empty text="No usage yet this month." /> : (
            <ul className="space-y-2.5 text-sm">{d.heavy.map((u) => (
              <li key={u.id}><div className="mb-1 flex justify-between gap-2"><span className="truncate">{u.name} <span className="text-xs text-violet-200/60">· {u.plan}</span></span>
                <span className="text-xs">{num(u.used)} / {limitText(u.lim)}</span></div><Meter used={u.used} limit={u.lim} /></li>
            ))}</ul>
          )}
        </Panel>
        <Panel title="Quota Alerts">
          <ul className="space-y-2 text-sm">{d.alerts.map((a, i) => (
            <li key={i} className={`flex gap-2 rounded-lg px-3 py-2 ${a.level === "danger" ? "bg-red-500/10 text-red-200" : a.level === "warn" ? "bg-amber-400/10 text-amber-200" : a.level === "ok" ? "bg-emerald-500/10 text-emerald-200" : "bg-white/5"}`}>
              {a.level === "ok" ? <CheckCircle2 className="h-4 w-4 shrink-0" /> : a.level === "info" ? <Info className="h-4 w-4 shrink-0" /> : <AlertTriangle className="h-4 w-4 shrink-0" />}{a.text}
            </li>
          ))}</ul>
        </Panel>
      </div>
 
      <Panel title="Quota Policies">
        <div className="grid gap-4 md:grid-cols-3">
          {([["enforce", "Enforce plan limits", "New content is blocked when a user's monthly limit is used up."],
            ["alerts", "Usage alerts", "Users get a notification at 80%, 90% and 100% of their limit."],
            ["auto_suspend", "Auto-suspend at 100%", "Suspend the account when a limit is reached (strict)."]] as const).map(([k, l, h]) => (
            <div key={k} className="flex items-start gap-3 rounded-xl border border-violet-400/15 bg-white/5 p-3">
              <Toggle checked={d.policies[k]} onChange={(v) => policy(k, v)} label={l} />
              <div><div className="text-sm font-medium">{l}</div><div className="text-xs text-violet-200/65">{h}</div></div>
            </div>
          ))}
        </div>
      </Panel>
 
      {editGlobal && <GlobalEditor items={d.global} onClose={() => setEditGlobal(false)} onSaved={async () => { setEditGlobal(false); await reload(); flash.ok("Global quotas saved."); }} flash={flash} />}
    </div>
  );
}
 
function GlobalEditor({ items, onClose, onSaved, flash }: { items: Usage["global"]; onClose: () => void; onSaved: () => void; flash: ReturnType<typeof useFlash> }) {
  const [v, setV] = useState<Record<string, number>>(Object.fromEntries(items.map((i) => [i.key, i.limit])));
  const [busy, setBusy] = useState(false);
  async function save() {
    setBusy(true);
    try { await send("/admin/usage/policies", "PUT", { global_limits: v }); onSaved(); } catch (e) { flash.fail(e); } finally { setBusy(false); }
  }
  return (
    <Modal open onClose={onClose} title="Platform-wide monthly quotas" footer={<>
      <button type="button" onClick={onClose} className="sf-btn-ghost h-10 px-4 text-sm">Cancel</button>
      <button type="button" disabled={busy} onClick={save} className="sf-btn h-10 px-4 text-sm">Save</button></>}>
      <div className="space-y-3">{items.map((i) => (
        <Field key={i.key} label={i.label}><input className="sf-input" type="number" min={-1} value={v[i.key]} onChange={(e) => setV({ ...v, [i.key]: Number(e.target.value) })} /></Field>
      ))}<p className="text-xs text-violet-200/65">-1 means unlimited. These totals are for the whole platform; each user is also limited by their plan.</p></div>
    </Modal>
  );
}
 