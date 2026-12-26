"use client";
// Plans & Subscriptions (design image 6). Plans, prices and limits live in the `plans` table; subscriptions and payments are real rows.
import { useEffect, useState } from "react";
import { Ban, Check, CreditCard, Crown, IndianRupee, Pencil, Plus, Receipt, Search, Star, TrendingUp, Users } from "lucide-react";
import {
  Bars, Empty, ErrorNote, Field, Kpi, LineChart, Loading, Modal, PAP, PageHeader, Pager, Panel, StatusBadge, Toggle,
  dateText, downloadCsv, limitText, money, num, send, useApi, useFlash,
} from "@/components/admin/kit";
 
type Plan = {
  id: number; name: string; tagline: string; price_month: number; price_year: number; currency: string; features: string[];
  limits: Record<string, number>; is_popular: boolean; is_active: boolean; sort_order: number; users: number; active_subs: number;
};
type Billing = {
  kpi: { subscribers: number; active: number; active_delta: number | null; ended: number; ended_delta: number | null; mrr: number; revenue: number; revenue_delta: number | null };
  series: { revenue: number[]; subscriptions: number[] };
  recent: { id: number; kind: string; description: string; amount: number; status: string; created_at: string; user_name: string; email: string }[];
};
type Sub = { user_id: number; name: string; email: string; plan: string; sub_id: number | null; billing: string | null; amount: number | null; status: string | null; started_at: string | null; next_billing_at: string | null };
type Subs = { items: Sub[]; total: number; page: number; per_page: number };
 
const LIMITS: [string, string][] = [
  ["ai_content", "AI content per month"], ["video", "Videos per month"], ["social_accounts", "Social accounts"],
  ["workflows", "Workflow runs per month"], ["storage_gb", "Storage (GB)"], ["api_requests", "API requests per month"], ["team_members", "Team members"],
];
const PLAN_COLOR = [PAP.muted, PAP.teal, PAP.blue, PAP.gold, PAP.mint];
 
function lastDays(n: number) {
  return Array.from({ length: n }, (_, i) => { const d = new Date(); d.setDate(d.getDate() - (n - 1 - i)); return d.toISOString().slice(0, 10); });
}
 
export default function PlansPage() {
  const flash = useFlash();
  const plans = useApi<Plan[]>("/admin/plans");
  const billing = useApi<Billing>("/admin/billing/summary");
  const [q, setQ] = useState(""); const [query, setQuery] = useState("");
  const [plan, setPlan] = useState(""); const [status, setStatus] = useState(""); const [page, setPage] = useState(1);
  useEffect(() => { const t = setTimeout(() => { setQuery(q.trim()); setPage(1); }, 350); return () => clearTimeout(t); }, [q]);
  const subs = useApi<Subs>(`/admin/subscriptions?${new URLSearchParams({ q: query, plan, status, page: String(page), per_page: "6" })}`);
  const [editing, setEditing] = useState<Plan | "new" | null>(null);
  const [paying, setPaying] = useState<Sub | null>(null);
 
  async function refresh() { await Promise.all([plans.reload(), billing.reload(), subs.reload()]); }
  async function cancel(s: Sub) {
    if (!s.sub_id || !window.confirm(`Cancel ${s.name}'s ${s.plan} subscription? They move to the Free Plan.`)) return;
    try { await send(`/admin/subscriptions/${s.sub_id}/cancel`, "POST"); await refresh(); flash.ok("Subscription cancelled."); } catch (e) { flash.fail(e); }
  }
 
  const b = billing.data;
  const days = lastDays(b?.series.revenue.length ?? 30);
  return (
    <div className="space-y-4 pb-4">
      {flash.node}
      <PageHeader title="Plans & Subscriptions" subtitle="Create plans, set prices and limits, and follow subscriptions and payments."
        actions={<button type="button" onClick={() => setEditing("new")} className="sf-btn inline-flex h-10 items-center gap-2 px-4 text-sm"><Plus className="h-4 w-4" /> Create Plan</button>} />
      <ErrorNote text={plans.error || billing.error || subs.error} />
 
      {!plans.data ? <Loading /> : (
        <div className="grid gap-4 md:grid-cols-2 2xl:grid-cols-4">
          {plans.data.map((p, i) => (
            <div key={p.id} className={`sf-panel relative flex flex-col p-5 ${p.is_popular ? "ring-2 ring-purple-400/70" : ""} ${p.is_active ? "" : "opacity-60"}`}>
              {p.is_popular && <span className="absolute -top-3 left-1/2 -translate-x-1/2 rounded-full bg-purple-500 px-3 py-0.5 text-xs font-semibold">Most Popular</span>}
              <div className="flex items-center justify-between">
                <span className="flex items-center gap-2 font-semibold"><Crown className="h-5 w-5" style={{ color: PLAN_COLOR[i % PLAN_COLOR.length] }} />{p.name}</span>
                <button type="button" aria-label={`Edit ${p.name}`} onClick={() => setEditing(p)} className="rounded-lg p-1.5 hover:bg-white/10"><Pencil className="h-4 w-4" /></button>
              </div>
              <p className="mt-1 min-h-[2.5rem] text-xs text-violet-200/70">{p.tagline}</p>
              <div className="mt-2 text-3xl font-bold">{money(p.price_month)}<span className="text-sm font-normal text-violet-200/70">/month</span></div>
              <div className="text-xs text-violet-200/65">{p.price_year ? `${money(p.price_year)}/year` : "Free forever"}</div>
              <ul className="mt-4 flex-1 space-y-1.5 text-sm">
                {p.features.map((f) => <li key={f} className="flex gap-2"><Check className="mt-0.5 h-4 w-4 shrink-0 text-purple-300" />{f}</li>)}
              </ul>
              <div className="mt-4 grid grid-cols-2 gap-2 border-t border-violet-400/15 pt-3 text-center text-xs">
                <div><div className="text-lg font-bold">{num(p.users)}</div><div className="text-violet-200/65">Users</div></div>
                <div><div className="text-lg font-bold">{num(p.active_subs)}</div><div className="text-violet-200/65">Active subs</div></div>
              </div>
              {!p.is_active && <div className="mt-2 text-center text-xs text-amber-300">Hidden from users</div>}
            </div>
          ))}
        </div>
      )}
 
      {b && (
        <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
          <Kpi icon={Users} label="Active Subscriptions" onClick={() => { setStatus("active"); setPage(1); }} value={num(b.kpi.active)} delta={b.kpi.active_delta} spark={b.series.subscriptions} />
          <Kpi icon={TrendingUp} label="Monthly Recurring Revenue" href="/admin/reports" value={money(b.kpi.mrr)} color={PAP.gold} sub={<span className="text-xs text-violet-200/65">From active subscriptions</span>} />
          <Kpi icon={IndianRupee} label="Revenue (30 days)" href="/admin/reports" value={money(b.kpi.revenue)} delta={b.kpi.revenue_delta} spark={b.series.revenue} color={PAP.green} />
          <Kpi icon={Ban} label="Cancelled / Expired (30 days)" onClick={() => { setStatus("cancelled"); setPage(1); }} value={num(b.kpi.ended)} delta={b.kpi.ended_delta} invert color={PAP.red} />
        </div>
      )}
 
      <div className="grid gap-4 2xl:grid-cols-[1fr_380px]">
        <Panel pad={false} title={<span className="flex items-center gap-2"><CreditCard className="h-4 w-4" /> Subscriptions</span>}
          actions={<button type="button" className="sf-btn-ghost mr-4 h-8 px-3 text-xs" onClick={() => downloadCsv("subscriptions.csv",
            [["Name", "Email", "Plan", "Billing", "Amount", "Status", "Started", "Next billing"], ...(subs.data?.items ?? []).map((s) => [s.name, s.email, s.plan, s.billing, s.amount, s.status, s.started_at, s.next_billing_at])])}>Export</button>}>
          <div className="flex flex-wrap gap-2 px-4 pb-3">
            <div className="relative min-w-[200px] flex-1"><Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-violet-200/60" />
              <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search name or email" className="sf-input pl-9" /></div>
            <select aria-label="Plan" className="sf-input w-auto" value={plan} onChange={(e) => { setPlan(e.target.value); setPage(1); }}>
              <option value="">All Plans</option>{plans.data?.map((p) => <option key={p.id} value={p.name}>{p.name}</option>)}</select>
            <select aria-label="Status" className="sf-input w-auto" value={status} onChange={(e) => { setStatus(e.target.value); setPage(1); }}>
              <option value="">All Status</option><option value="active">Active</option><option value="cancelled">Cancelled</option><option value="expired">Expired</option></select>
          </div>
          <div className="overflow-x-auto">
            <table className="sf-table w-full">
              <thead><tr><th>User</th><th>Plan</th><th>Billing</th><th>Amount</th><th>Status</th><th>Started</th><th>Next Billing</th><th className="text-right">Actions</th></tr></thead>
              <tbody>{subs.data?.items.map((s) => (
                <tr key={`${s.user_id}-${s.sub_id}`}>
                  <td><div className="font-medium">{s.name}</div><div className="text-xs text-violet-200/65">{s.email}</div></td>
                  <td>{s.plan}</td><td>{s.billing ? s.billing[0]!.toUpperCase() + s.billing.slice(1) : "—"}</td>
                  <td>{s.amount != null ? money(s.amount) : "—"}</td>
                  <td>{s.status ? <StatusBadge status={s.status} /> : <span className="text-xs text-violet-200/60">Free</span>}</td>
                  <td className="whitespace-nowrap">{dateText(s.started_at)}</td><td className="whitespace-nowrap">{dateText(s.next_billing_at)}</td>
                  <td><div className="flex justify-end gap-1">
                    <button type="button" onClick={() => setPaying(s)} className="sf-btn-ghost h-8 px-2 text-xs"><Receipt className="mr-1 inline h-3.5 w-3.5" />Payment</button>
                    {s.status === "active" && <button type="button" onClick={() => cancel(s)} className="h-8 rounded-lg border border-red-400/30 px-2 text-xs text-red-200 hover:bg-red-500/10">Cancel</button>}
                  </div></td>
                </tr>
              ))}</tbody>
            </table>
            {subs.data?.items.length === 0 && <Empty text="No subscriptions match." />}
          </div>
          {subs.data && <div className="px-4 pb-4"><Pager page={page} perPage={subs.data.per_page} total={subs.data.total} onPage={setPage} /></div>}
        </Panel>
 
        <div className="space-y-4">
          {b && <Panel title="Revenue (30 days)"><Bars labels={days} height={170} format={(n) => "₹" + num(n)} series={[{ label: "Revenue", data: b.series.revenue, color: PAP.teal }]} /></Panel>}
          {b && <Panel title="Subscriptions started"><LineChart labels={days} height={140} series={[{ label: "New subscriptions", data: b.series.subscriptions, color: PAP.gold }]} /></Panel>}
          <Panel title="Recent Payments">
            {!b?.recent.length ? <Empty text="No payments yet." /> : (
              <ul className="space-y-2 text-sm">{b.recent.map((p) => (
                <li key={p.id} className="flex items-center justify-between gap-2">
                  <div className="min-w-0"><div className="truncate font-medium">{p.user_name}</div><div className="truncate text-xs text-violet-200/65">{p.description || p.kind} · {dateText(p.created_at)}</div></div>
                  <div className="text-right"><div className={p.amount < 0 ? "text-red-300" : ""}>{money(p.amount)}</div><StatusBadge status={p.status} /></div>
                </li>
              ))}</ul>
            )}
          </Panel>
        </div>
      </div>
 
      {editing && <PlanEditor plan={editing === "new" ? null : editing} onClose={() => setEditing(null)} onSaved={async () => { setEditing(null); await refresh(); flash.ok("Plan saved."); }} flash={flash} />}
      {paying && <PaymentModal sub={paying} onClose={() => setPaying(null)} onSaved={async () => { setPaying(null); await refresh(); flash.ok("Payment recorded."); }} flash={flash} />}
    </div>
  );
}
 
type Flash = ReturnType<typeof useFlash>;
 
function PlanEditor({ plan, onClose, onSaved, flash }: { plan: Plan | null; onClose: () => void; onSaved: () => void; flash: Flash }) {
  const [f, setF] = useState({
    name: plan?.name ?? "", tagline: plan?.tagline ?? "", price_month: plan?.price_month ?? 0, price_year: plan?.price_year ?? 0,
    features: (plan?.features ?? []).join("\n"), is_popular: plan?.is_popular ?? false, is_active: plan?.is_active ?? true,
    limits: Object.fromEntries(LIMITS.map(([k]) => [k, plan?.limits?.[k] ?? 0])) as Record<string, number>,
  });
  const [busy, setBusy] = useState(false);
  async function save() {
    setBusy(true);
    const body = { ...f, features: f.features.split("\n").map((x) => x.trim()).filter(Boolean), price_month: Number(f.price_month), price_year: Number(f.price_year) };
    try { await send(plan ? `/admin/plans/${plan.id}` : "/admin/plans", plan ? "PUT" : "POST", body); onSaved(); } catch (e) { flash.fail(e); } finally { setBusy(false); }
  }
  return (
    <Modal open wide onClose={onClose} title={plan ? `Edit ${plan.name}` : "Create plan"} footer={<>
      <button type="button" onClick={onClose} className="sf-btn-ghost h-10 px-4 text-sm">Cancel</button>
      <button type="button" disabled={busy || f.name.trim().length < 2} onClick={save} className="sf-btn h-10 px-4 text-sm">Save plan</button></>}>
      <div className="grid gap-4 md:grid-cols-2">
        <div className="space-y-3">
          <Field label="Plan name" hint={plan ? "Renaming moves every user on this plan to the new name." : undefined}>
            <input className="sf-input" value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} /></Field>
          <Field label="Short description"><input className="sf-input" value={f.tagline} onChange={(e) => setF({ ...f, tagline: e.target.value })} /></Field>
          <div className="grid grid-cols-2 gap-3">
            <Field label="Price per month (₹)"><input className="sf-input" type="number" min={0} value={f.price_month} onChange={(e) => setF({ ...f, price_month: Number(e.target.value) })} /></Field>
            <Field label="Price per year (₹)"><input className="sf-input" type="number" min={0} value={f.price_year} onChange={(e) => setF({ ...f, price_year: Number(e.target.value) })} /></Field>
          </div>
          <Field label="Features (one per line)"><textarea className="sf-input" rows={6} value={f.features} onChange={(e) => setF({ ...f, features: e.target.value })} /></Field>
          <div className="flex gap-6 text-sm">
            <label className="flex items-center gap-2"><Toggle checked={f.is_popular} onChange={(v) => setF({ ...f, is_popular: v })} label="Most popular" /> <Star className="h-4 w-4 text-fuchsia-300" /> Most popular</label>
            <label className="flex items-center gap-2"><Toggle checked={f.is_active} onChange={(v) => setF({ ...f, is_active: v })} label="Active" /> Visible to users</label>
          </div>
        </div>
        <div className="space-y-2.5">
          <div className="text-sm font-semibold">Limits <span className="font-normal text-violet-200/65">(-1 = unlimited)</span></div>
          {LIMITS.map(([k, label]) => (
            <div key={k} className="flex items-center gap-3 text-sm">
              <span className="flex-1 text-violet-200/85">{label}</span>
              <input className="sf-input w-32" type="number" min={-1} value={f.limits[k]} onChange={(e) => setF({ ...f, limits: { ...f.limits, [k]: Number(e.target.value) } })} />
              <span className="w-20 text-xs text-violet-200/60">{limitText(f.limits[k])}</span>
            </div>
          ))}
        </div>
      </div>
    </Modal>
  );
}
 
function PaymentModal({ sub, onClose, onSaved, flash }: { sub: Sub; onClose: () => void; onSaved: () => void; flash: Flash }) {
  const [amount, setAmount] = useState(sub.amount ?? 0);
  const [kind, setKind] = useState("subscription");
  const [description, setDescription] = useState(`${sub.plan} payment`);
  const [busy, setBusy] = useState(false);
  async function save() {
    setBusy(true);
    try { await send("/admin/payments", "POST", { user_id: sub.user_id, amount: Number(amount), kind, description }); onSaved(); } catch (e) { flash.fail(e); } finally { setBusy(false); }
  }
  return (
    <Modal open onClose={onClose} title={`Record payment · ${sub.name}`} footer={<>
      <button type="button" onClick={onClose} className="sf-btn-ghost h-10 px-4 text-sm">Cancel</button>
      <button type="button" disabled={busy || !amount} onClick={save} className="sf-btn h-10 px-4 text-sm">Save</button></>}>
      <div className="space-y-3">
        <p className="text-xs text-violet-200/70">Use this for payments received outside the app (UPI, bank transfer, cash). A refund is saved as a negative amount.</p>
        <div className="grid grid-cols-2 gap-3">
          <Field label="Type"><select className="sf-input" value={kind} onChange={(e) => setKind(e.target.value)}><option value="subscription">Subscription</option><option value="refund">Refund</option><option value="other">Other</option></select></Field>
          <Field label="Amount (₹)"><input className="sf-input" type="number" min={0} value={amount} onChange={(e) => setAmount(Number(e.target.value))} /></Field>
        </div>
        <Field label="Description"><input className="sf-input" value={description} onChange={(e) => setDescription(e.target.value)} /></Field>
      </div>
    </Modal>
  );
}
 