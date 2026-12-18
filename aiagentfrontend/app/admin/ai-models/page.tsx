"use client";
// AI Model Management (design image 9). Models come from your .env keys (LLM_n_*, Cloudflare, Magic Hour ...).
// Switching a model off hides it from users and the agent skips it, including in Auto.
import { useState } from "react";
import { Activity, AlertTriangle, Bot, Clock, Cpu, IndianRupee, PlayCircle, Search, Settings2 } from "lucide-react";
import {
  Badge, BarList, Empty, ErrorNote, Field, Kpi, LineChart, Loading, Modal, PAP, PageHeader, Panel, Toggle,
  dateText, money, num, send, title, useApi, useFlash,
} from "@/components/admin/kit";
 
type Model = {
  id: string; name: string; model: string; provider: string; type: "text" | "image" | "video"; ready: boolean; note: string;
  usage_30d: number; last_used: string | null; enabled: boolean; monthly_quota: number | null; cost_per_1k: number | null; notes: string; status: string;
};
type Data = {
  items: Model[]; providers: { name: string; models: number; ready: number }[];
  kpi: { total: number; active: number; requests: number; requests_delta: number | null; auto_jobs: number; failed_pct: number | null; avg_step_seconds: number | null; est_cost: number };
  series: { requests: number[] }; labels: string[];
};
const STATUS: Record<string, [string, string]> = {
  active: ["green", "Active"], disabled: ["slate", "Switched off"], not_configured: ["amber", "Key missing"], limited: ["red", "Quota reached"],
};
 
export default function AiModelsPage() {
  const flash = useFlash();
  const { data: d, error, reload } = useApi<Data>("/admin/ai-models");
  const [q, setQ] = useState(""); const [type, setType] = useState(""); const [provider, setProvider] = useState("");
  const [edit, setEdit] = useState<Model | null>(null);
  const [testing, setTesting] = useState<string | null>(null);
 
  async function toggle(m: Model, enabled: boolean) {
    try { await send(`/admin/ai-models/${encodeURIComponent(m.id)}`, "PUT", { enabled }); await reload(); flash.ok(`${m.name} switched ${enabled ? "on" : "off"}.`); } catch (e) { flash.fail(e); }
  }
  async function test(m: Model) {
    setTesting(m.id);
    try {
      const r = await send<{ ok: boolean; reply?: string; error?: string; ms: number }>("/admin/ai-models/test", "POST", { model_id: m.id });
      if (r.ok) flash.ok(`${m.name} answered "${r.reply}" in ${r.ms} ms.`); else flash.fail(new Error(`${m.name} failed: ${r.error}`));
    } catch (e) { flash.fail(e); } finally { setTesting(null); }
  }
 
  if (!d) return <>{error ? <ErrorNote text={error} /> : <Loading />}</>;
  const rows = d.items.filter((m) => (!type || m.type === type) && (!provider || m.provider === provider)
    && (!q || `${m.name} ${m.provider} ${m.model}`.toLowerCase().includes(q.toLowerCase())));
  const byType = (["text", "image", "video"] as const).map((t) => ({ label: `${title(t)} models`, value: d.items.filter((m) => m.type === t).length }));
 
  return (
    <div className="space-y-4 pb-4">
      {flash.node}
      <PageHeader title="AI Model Management" subtitle="Every AI model the platform can use, its usage, quota and cost. Add new models by adding their keys to .env." />
      <ErrorNote text={error} />
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-5">
        <Kpi icon={Cpu} label="Total Models" value={num(d.kpi.total)} sub={<span className="text-xs text-violet-200/65">{num(d.kpi.active)} active</span>} />
        <Kpi icon={Activity} label="AI Requests (30 days)" value={num(d.kpi.requests)} delta={d.kpi.requests_delta} spark={d.series.requests} color={PAP.blue} />
        <Kpi icon={Bot} label="Jobs on Auto model" value={num(d.kpi.auto_jobs)} color={PAP.gold} sub={<span className="text-xs text-violet-200/65">Agent picks the best ready model</span>} />
        <Kpi icon={Clock} label="Avg. Step Time" value={d.kpi.avg_step_seconds == null ? "—" : `${d.kpi.avg_step_seconds}s`} color={PAP.mint}
          sub={<span className="text-xs text-violet-200/65">{d.kpi.failed_pct == null ? "No steps yet" : `${d.kpi.failed_pct}% of steps failed`}</span>} />
        <Kpi icon={IndianRupee} label="Estimated Cost (30 days)" value={money(d.kpi.est_cost, 2)} color={PAP.amber} sub={<span className="text-xs text-violet-200/65">From the cost per 1K you set</span>} />
      </div>
 
      <div className="grid gap-4 2xl:grid-cols-[1fr_320px]">
        <Panel pad={false} className="min-w-0">
          <div className="flex flex-wrap gap-2 p-4 pb-3">
            <div className="relative min-w-[200px] flex-1"><Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-violet-200/60" />
              <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search models" className="sf-input pl-9" /></div>
            <select aria-label="Type" className="sf-input w-auto" value={type} onChange={(e) => setType(e.target.value)}>
              <option value="">All Types</option><option value="text">Text</option><option value="image">Image</option><option value="video">Video</option></select>
            <select aria-label="Provider" className="sf-input w-auto" value={provider} onChange={(e) => setProvider(e.target.value)}>
              <option value="">All Providers</option>{d.providers.map((p) => <option key={p.name} value={p.name}>{p.name}</option>)}</select>
          </div>
          <div className="overflow-x-auto">
            <table className="sf-table w-full">
              <thead><tr><th>Model</th><th>Provider</th><th>Type</th><th>Status</th><th>Requests (30d)</th><th>Monthly quota</th><th>Cost / 1K</th><th>Last used</th><th>On</th><th className="text-right">Actions</th></tr></thead>
              <tbody>{rows.map((m) => {
                const [tone, label] = STATUS[m.status] ?? ["slate", title(m.status)];
                return (
                  <tr key={m.id}>
                    <td><div className="font-medium">{m.name}</div><div className="max-w-[260px] truncate text-xs text-violet-200/60" title={m.note}>{m.note || m.model}</div></td>
                    <td>{m.provider}</td><td>{title(m.type)}</td>
                    <td><Badge tone={tone}>{label}</Badge></td>
                    <td>{num(m.usage_30d)}</td>
                    <td>{m.monthly_quota ? num(m.monthly_quota) : "No limit"}</td>
                    <td>{m.cost_per_1k != null ? money(m.cost_per_1k, 2) : "—"}</td>
                    <td className="whitespace-nowrap">{dateText(m.last_used)}</td>
                    <td><Toggle checked={m.enabled} onChange={(v) => toggle(m, v)} label={`Switch ${m.name}`} /></td>
                    <td><div className="flex justify-end gap-1">
                      {m.type === "text" && <button type="button" disabled={testing === m.id} onClick={() => test(m)} className="sf-btn-ghost inline-flex h-8 items-center gap-1 px-2 text-xs"><PlayCircle className="h-3.5 w-3.5" />{testing === m.id ? "Testing…" : "Test"}</button>}
                      <button type="button" aria-label="Settings" onClick={() => setEdit(m)} className="rounded-lg p-1.5 hover:bg-white/10"><Settings2 className="h-4 w-4" /></button>
                    </div></td>
                  </tr>
                );
              })}</tbody>
            </table>
            {rows.length === 0 && <Empty text="No models match. Add model keys to the backend .env file to see them here." />}
          </div>
        </Panel>
        <div className="space-y-4">
          <Panel title="Providers">
            <ul className="space-y-2 text-sm">{d.providers.map((p) => (
              <li key={p.name} className="flex items-center justify-between rounded-xl bg-white/5 px-3 py-2">
                <span>{p.name}</span><span className="text-xs text-violet-200/75">{p.ready}/{p.models} ready</span>
              </li>
            ))}</ul>
          </Panel>
          <Panel title="Models by type"><BarList items={byType} /></Panel>
          <Panel title="AI requests (30 days)"><LineChart labels={d.labels} height={140} series={[{ label: "Requests", data: d.series.requests }]} /></Panel>
          {d.items.some((m) => m.status === "not_configured") && (
            <p className="flex gap-2 rounded-xl border border-amber-400/30 bg-amber-400/10 p-3 text-xs text-amber-100"><AlertTriangle className="h-4 w-4 shrink-0" />
              Some models have no key in the backend .env yet. They stay hidden from users until the key is added.</p>
          )}
        </div>
      </div>
      {edit && <EditModel m={edit} onClose={() => setEdit(null)} onSaved={async () => { setEdit(null); await reload(); flash.ok("Model settings saved."); }} flash={flash} />}
    </div>
  );
}
 
function EditModel({ m, onClose, onSaved, flash }: { m: Model; onClose: () => void; onSaved: () => void; flash: ReturnType<typeof useFlash> }) {
  const [quota, setQuota] = useState(m.monthly_quota ?? 0);
  const [cost, setCost] = useState(m.cost_per_1k ?? 0);
  const [notes, setNotes] = useState(m.notes);
  const [busy, setBusy] = useState(false);
  async function save() {
    setBusy(true);
    try { await send(`/admin/ai-models/${encodeURIComponent(m.id)}`, "PUT", { monthly_quota: Number(quota), cost_per_1k: Number(cost), notes }); onSaved(); }
    catch (e) { flash.fail(e); } finally { setBusy(false); }
  }
  return (
    <Modal open onClose={onClose} title={`${m.name} settings`} footer={<>
      <button type="button" onClick={onClose} className="sf-btn-ghost h-10 px-4 text-sm">Cancel</button>
      <button type="button" disabled={busy} onClick={save} className="sf-btn h-10 px-4 text-sm">Save</button></>}>
      <div className="space-y-3">
        <Field label="Monthly request quota" hint="0 = no limit. When reached, the model shows 'Quota reached'."><input className="sf-input" type="number" min={0} value={quota} onChange={(e) => setQuota(Number(e.target.value))} /></Field>
        <Field label="Cost per 1,000 requests (₹)" hint="Used for the estimated cost card."><input className="sf-input" type="number" min={0} step="0.01" value={cost} onChange={(e) => setCost(Number(e.target.value))} /></Field>
        <Field label="Notes"><textarea className="sf-input" rows={3} value={notes} onChange={(e) => setNotes(e.target.value)} /></Field>
      </div>
    </Modal>
  );
}
 