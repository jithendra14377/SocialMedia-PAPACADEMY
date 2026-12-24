"use client";
// Workflows (Templates) (design image 11). Users see active templates on their Home page and start content from them.
// "Runs" are content jobs created from a template (content_jobs.template_id).
import { POST_TYPES } from "@/lib/postTypes";
import { useEffect, useState } from "react";
import { ArrowRight, Clock, Copy, Layers, Pencil, PlayCircle, Plus, Search, Star, Trash2, Users, Workflow } from "lucide-react";
import {
  BarList, Empty, ErrorNote, Field, Kpi, LineChart, Loading, Modal, PAP, PLATFORM_LABEL, PageHeader, Panel, Toggle,
  dateText, duration, num, send, title, useApi, useFlash,
} from "@/components/admin/kit";
import { BrandLogo } from "@/components/BrandLogo";
 
type Tpl = {
  id: number; name: string; description: string; category: string; platforms: string[]; steps: string[]; content_type: string; post_format: string;
  prompt_template: string; tags: string[]; status: "active" | "paused"; is_popular: boolean; created_by: string | null; created_at: string; updated_at: string;
  runs: number; runs_30d: number; users: number; ok: number; done: number; last_run: string | null; success_rate: number | null;
};
type Data = {
  items: Tpl[]; categories: Record<string, number>;
  kpi: { total: number; active: number; runs_30d: number; runs_delta: number | null; users: number; avg_seconds: number | null; success_rate: number | null };
  series: { runs: number[] }; labels: string[];
};
const CATS = ["content", "video", "automation", "social"];
 
export default function TemplatesPage() {
  const flash = useFlash();
  const [q, setQ] = useState(""); const [query, setQuery] = useState("");
  const [category, setCategory] = useState(""); const [status, setStatus] = useState(""); const [platform, setPlatform] = useState("");
  const [selected, setSelected] = useState<number[]>([]);
  const [edit, setEdit] = useState<Tpl | "new" | null>(null);
  useEffect(() => { const t = setTimeout(() => setQuery(q.trim()), 350); return () => clearTimeout(t); }, [q]);
  const { data: d, error, reload } = useApi<Data>(`/admin/templates?${new URLSearchParams({ q: query, category, status, platform })}`);
 
  async function act(fn: () => Promise<unknown>, msg: string) {
    try { await fn(); await reload(); flash.ok(msg); } catch (e) { flash.fail(e); }
  }
  if (!d) return <>{error ? <ErrorNote text={error} /> : <Loading />}</>;
  const top = [...d.items].sort((a, b) => b.runs_30d - a.runs_30d).slice(0, 5).map((t) => ({ label: t.name, value: t.runs_30d }));
 
  return (
    <div className="space-y-4 pb-4">
      {flash.node}
      <PageHeader title="Workflows (Templates)" subtitle="Ready-made workflows users can start from. Paused templates are hidden from users."
        actions={<button type="button" onClick={() => setEdit("new")} className="sf-btn inline-flex h-10 items-center gap-2 px-4 text-sm"><Plus className="h-4 w-4" /> Create Template</button>} />
      <ErrorNote text={error} />
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-5">
        <Kpi icon={Layers} label="Total Templates" value={num(d.kpi.total)} sub={<span className="text-xs text-violet-200/65">{num(d.kpi.active)} active</span>} />
        <Kpi icon={PlayCircle} label="Runs (30 days)" href="/admin/usage" value={num(d.kpi.runs_30d)} delta={d.kpi.runs_delta} spark={d.series.runs} color={PAP.blue} />
        <Kpi icon={Users} label="Users Using Templates" href="/admin/users" value={num(d.kpi.users)} color={PAP.gold} sub={<span className="text-xs text-violet-200/65">All time</span>} />
        <Kpi icon={Clock} label="Avg. Run Time" value={duration(d.kpi.avg_seconds)} color={PAP.mint} sub={<span className="text-xs text-violet-200/65">From start to finished content</span>} />
        <Kpi icon={Workflow} label="Success Rate" value={d.kpi.success_rate == null ? "—" : `${d.kpi.success_rate}%`} color={PAP.green} sub={<span className="text-xs text-violet-200/65">Runs that finished without failing</span>} />
      </div>
 
      <div className="grid gap-4 min-[1800px]:grid-cols-[1fr_320px]">
        <Panel pad={false} className="min-w-0">
          <div className="flex flex-wrap items-center gap-2 p-4 pb-3">
            <div className="relative min-w-[200px] flex-1"><Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-violet-200/60" />
              <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search templates" className="sf-input pl-9" /></div>
            <select aria-label="Category" className="sf-input w-auto" value={category} onChange={(e) => setCategory(e.target.value)}>
              <option value="">All Categories</option>{CATS.map((c) => <option key={c} value={c}>{title(c)} ({d.categories[c] ?? 0})</option>)}</select>
            <select aria-label="Platform" className="sf-input w-auto" value={platform} onChange={(e) => setPlatform(e.target.value)}>
              <option value="">All Platforms</option>{Object.entries(PLATFORM_LABEL).slice(0, 6).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
            <select aria-label="Status" className="sf-input w-auto" value={status} onChange={(e) => setStatus(e.target.value)}>
              <option value="">All Status</option><option value="active">Active</option><option value="paused">Paused</option></select>
          </div>
          {selected.length > 0 && (
            <div className="mx-4 mb-2 flex items-center gap-2 rounded-xl bg-purple-500/10 px-3 py-2 text-sm">
              <b>{selected.length} selected</b>
              <button type="button" className="sf-btn-ghost h-8 px-3 text-xs" onClick={() => act(() => send("/admin/templates/bulk-status", "POST", { ids: selected, status: "active" }).then(() => setSelected([])), "Activated.")}>Activate</button>
              <button type="button" className="sf-btn-ghost h-8 px-3 text-xs" onClick={() => act(() => send("/admin/templates/bulk-status", "POST", { ids: selected, status: "paused" }).then(() => setSelected([])), "Paused.")}>Pause</button>
            </div>
          )}
          <div className="overflow-x-auto">
            <table className="sf-table w-full">
              <thead><tr><th></th><th>Template</th><th>Flow</th><th>Platforms</th><th>Runs (30d)</th><th>Success</th><th>Last run</th><th>Status</th><th className="text-right">Actions</th></tr></thead>
              <tbody>{d.items.map((t) => (
                <tr key={t.id}>
                  <td><input type="checkbox" className="sf-check" aria-label={`Select ${t.name}`} checked={selected.includes(t.id)} onChange={(e) => setSelected(e.target.checked ? [...selected, t.id] : selected.filter((x) => x !== t.id))} /></td>
                  <td className="max-w-[280px]"><div className="flex items-center gap-1.5 font-medium">{t.is_popular && <Star className="h-3.5 w-3.5 fill-fuchsia-400 text-fuchsia-400" />}{t.name}</div>
                    <div className="truncate text-xs text-violet-200/65">{title(t.category)} · {t.description}</div></td>
                  <td className="min-w-[230px]"><div className="flex flex-wrap items-center gap-x-1 gap-y-1 text-[11px]">{t.steps.map((s, i) => (
                    <span key={i} className="flex items-center gap-1 whitespace-nowrap">{i > 0 && <ArrowRight className="h-3 w-3 text-violet-200/50" />}<span className="rounded-md bg-white/10 px-1.5 py-0.5">{s}</span></span>
                  ))}</div></td>
                  <td><div className="flex gap-1">{t.platforms.map((p) => <BrandLogo key={p} brand={p} size={20} />)}</div></td>
                  <td>{num(t.runs_30d)} <span className="text-xs text-violet-200/60">/ {num(t.runs)} all</span></td>
                  <td>{t.success_rate == null ? "—" : `${t.success_rate}%`}</td>
                  <td className="whitespace-nowrap">{dateText(t.last_run)}</td>
                  <td><Toggle checked={t.status === "active"} label={`${t.name} active`} onChange={(v) => act(() => send("/admin/templates/bulk-status", "POST", { ids: [t.id], status: v ? "active" : "paused" }), v ? "Template active." : "Template paused.")} /></td>
                  <td><div className="flex justify-end gap-1">
                    <button type="button" aria-label="Edit" onClick={() => setEdit(t)} className="rounded-lg p-1.5 hover:bg-white/10"><Pencil className="h-4 w-4" /></button>
                    <button type="button" aria-label="Duplicate" onClick={() => act(() => send(`/admin/templates/${t.id}/duplicate`, "POST"), "Template copied.")} className="rounded-lg p-1.5 hover:bg-white/10"><Copy className="h-4 w-4" /></button>
                    <button type="button" aria-label="Delete" onClick={() => window.confirm(`Delete "${t.name}"? Content made from it stays.`) && act(() => send(`/admin/templates/${t.id}`, "DELETE"), "Template deleted.")} className="rounded-lg p-1.5 text-red-300 hover:bg-red-500/10"><Trash2 className="h-4 w-4" /></button>
                  </div></td>
                </tr>
              ))}</tbody>
            </table>
            {d.items.length === 0 && <Empty text="No templates match." />}
          </div>
        </Panel>
        <div className="grid gap-4 lg:grid-cols-3 min-[1800px]:grid-cols-1 min-[1800px]:content-start">
          <Panel title="Runs (30 days)"><LineChart labels={d.labels} height={150} series={[{ label: "Runs", data: d.series.runs }]} /></Panel>
          <Panel title="Most used templates">{top.every((t) => !t.value) ? <Empty text="No template runs yet." /> : <BarList items={top} />}</Panel>
          <Panel title="By category"><BarList items={CATS.map((c) => ({ label: title(c), value: d.categories[c] ?? 0 }))} /></Panel>
        </div>
      </div>
      {edit && <Editor tpl={edit === "new" ? null : edit} onClose={() => setEdit(null)} onSaved={async () => { setEdit(null); await reload(); flash.ok("Template saved."); }} flash={flash} />}
    </div>
  );
}
 
function Editor({ tpl, onClose, onSaved, flash }: { tpl: Tpl | null; onClose: () => void; onSaved: () => void; flash: ReturnType<typeof useFlash> }) {
  const [f, setF] = useState({
    name: tpl?.name ?? "", description: tpl?.description ?? "", category: tpl?.category ?? "content", platforms: tpl?.platforms ?? ["instagram"],
    steps: (tpl?.steps ?? ["Input", "AI Generate", "Schedule", "Publish"]).join(", "), content_type: tpl?.content_type ?? "auto",
    post_format: tpl?.post_format ?? "image", prompt_template: tpl?.prompt_template ?? "", tags: (tpl?.tags ?? []).join(", "),
    status: tpl?.status ?? "active", is_popular: tpl?.is_popular ?? false,
  });
  const [busy, setBusy] = useState(false);
  const split = (s: string) => s.split(",").map((x) => x.trim()).filter(Boolean);
  async function save() {
    setBusy(true);
    const body = { ...f, steps: split(f.steps), tags: split(f.tags) };
    try { await send(tpl ? `/admin/templates/${tpl.id}` : "/admin/templates", tpl ? "PUT" : "POST", body); onSaved(); } catch (e) { flash.fail(e); } finally { setBusy(false); }
  }
  return (
    <Modal open wide onClose={onClose} title={tpl ? `Edit ${tpl.name}` : "Create template"} footer={<>
      <button type="button" onClick={onClose} className="sf-btn-ghost h-10 px-4 text-sm">Cancel</button>
      <button type="button" disabled={busy || f.name.trim().length < 3} onClick={save} className="sf-btn h-10 px-4 text-sm">Save template</button></>}>
      <div className="grid gap-4 md:grid-cols-2">
        <div className="space-y-3">
          <Field label="Name"><input className="sf-input" value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} /></Field>
          <Field label="Description"><textarea className="sf-input" rows={3} value={f.description} onChange={(e) => setF({ ...f, description: e.target.value })} /></Field>
          <div className="grid grid-cols-2 gap-3">
            <Field label="Category"><select className="sf-input" value={f.category} onChange={(e) => setF({ ...f, category: e.target.value })}>{CATS.map((c) => <option key={c} value={c}>{title(c)}</option>)}</select></Field>
            <Field label="Post type"><select className="sf-input" value={f.post_format} onChange={(e) => setF({ ...f, post_format: e.target.value })}>{POST_TYPES.map((c) => <option key={c.key} value={c.key}>{c.label}</option>)}</select></Field>
          </div>
          <Field label="Flow steps" hint="Comma separated, shown as the workflow path."><input className="sf-input" value={f.steps} onChange={(e) => setF({ ...f, steps: e.target.value })} /></Field>
          <Field label="Tags" hint="Comma separated."><input className="sf-input" value={f.tags} onChange={(e) => setF({ ...f, tags: e.target.value })} /></Field>
        </div>
        <div className="space-y-3">
          <Field label="Platforms"><div className="flex flex-wrap gap-2">{Object.entries(PLATFORM_LABEL).slice(0, 6).map(([k, v]) => (
            <label key={k} className={`flex cursor-pointer items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs ${f.platforms.includes(k) ? "border-purple-400 bg-purple-500/15" : "border-violet-400/25"}`}>
              <input type="checkbox" className="sr-only" checked={f.platforms.includes(k)} onChange={(e) => setF({ ...f, platforms: e.target.checked ? [...f.platforms, k] : f.platforms.filter((x) => x !== k) })} />
              <BrandLogo brand={k} size={16} />{v}</label>
          ))}</div></Field>
          <Field label="Prompt the user starts with" hint="Filled into Create Content. Users can change it."><textarea className="sf-input" rows={6} value={f.prompt_template} onChange={(e) => setF({ ...f, prompt_template: e.target.value })} /></Field>
          <div className="flex gap-6 text-sm">
            <label className="flex items-center gap-2"><Toggle checked={f.status === "active"} onChange={(v) => setF({ ...f, status: v ? "active" : "paused" })} label="Active" /> Active</label>
            <label className="flex items-center gap-2"><Toggle checked={f.is_popular} onChange={(v) => setF({ ...f, is_popular: v })} label="Popular" /> Popular</label>
          </div>
        </div>
      </div>
    </Modal>
  );
}
 
 