"use client";
// User Management. An admin creates, edits and deletes his own users here (the User ID is made by the database).
// The Super Admin sees every admin's users and can pick which admin a new user belongs to.
import { useEffect, useMemo, useState } from "react";
import {
  Building2, Download, Eye, KeyRound, Pencil, Plus, Search, Trash2, Upload, UserCheck, UserMinus, UserPlus, Users, Crown,
} from "lucide-react";
import {
  Avatar, BarList, Donut, Empty, ErrorNote, Field, Kpi, Legend, LineChart, Loading, Meter, Modal, PAP, PageHeader, Pager, Panel,
  StatusBadge, Tabs, bytes, dateText, downloadCsv, limitText, num, send, title, useApi, useFlash,
} from "@/components/admin/kit";
import { timeAgo } from "@/lib/format";
import { BusinessTypeField, typeOk } from "@/components/BusinessTypeField";

type Summary = {
  kpi: { total: number; total_delta: number | null; active: number; active_delta: number | null; inactive: number; paid: number; new_month: number; new_delta: number | null };
  series: { total: number[]; new: number[]; active: number[] };
  by_plan: Record<string, number>; by_role: Record<string, number>;
  plans: { id: number; name: string }[];
  admins: { id: number; name: string; company: string | null; users: number }[]; is_super: boolean;
};
type Row = {
  id: number; code: string; name: string; email: string; phone: string | null; plan: string; status: string; created_at: string;
  last_active_at: string | null; last_action_at: string | null; used: number; lim: number; usage_pct: number;
  adminid: number | null; admin_name: string | null;
  business_id: number | null; business_name: string | null; business_label: string | null; strikes: number; restricted: boolean;
};
// The admin's businesses (set by the Super Admin). Every user works for one of them.
type Biz = { id: number; name: string; label: string; status: string; user_limit: number; users: number; seats_left: number };
type BizRes = { businesses: Biz[]; requests?: { id: number; kind: string; status: string; requested_name: string; requested_label: string; user_name: string | null; created_at: string }[] };
type List = { items: Row[]; total: number; page: number; per_page: number };
type Detail = Row & {
  plan_info: { id: number; name: string; limits: Record<string, number>; price_month: number };
  used: Record<string, number>;
  totals: { content: number; workflows: number; published: number; media: number; accounts: number };
  subscription: { id: number; billing: string; amount: number; status: string; started_at: string; next_billing_at: string | null } | null;
  payments: { id: number; description: string; amount: number; status: string; created_at: string }[];
  activity: { id: number; action: string; created_at: string; ip: string | null; status: string }[];
  series: { api: number[]; content: number[] };
  storage_limit_bytes: number;
};
type Plan = { id: number; name: string; price_month: number; price_year: number };

const STATUSES = ["active", "pending", "suspended", "inactive"];

function lastDays(n: number) {
  const out: string[] = [];
  for (let i = n - 1; i >= 0; i--) { const d = new Date(); d.setDate(d.getDate() - i); out.push(d.toISOString().slice(0, 10)); }
  return out;
}

export default function UsersPage() {
  const flash = useFlash();
  const [q, setQ] = useState("");
  const [query, setQuery] = useState("");
  const [plan, setPlan] = useState("");
  const [adminF, setAdminF] = useState("");
  const [status, setStatus] = useState("");
  const [joined, setJoined] = useState("");
  const [page, setPage] = useState(1);
  const [selected, setSelected] = useState<number[]>([]);
  const [view, setView] = useState<number | null>(null);
  const [editing, setEditing] = useState<Row | null>(null);
  const [adding, setAdding] = useState(false);
  const [importing, setImporting] = useState(false);

  useEffect(() => { // header search sends ?q=
    const v = new URLSearchParams(window.location.search).get("q");
    if (v) { setQ(v); setQuery(v); }
  }, []);
  useEffect(() => { const t = setTimeout(() => { setQuery(q.trim()); setPage(1); }, 350); return () => clearTimeout(t); }, [q]);

  const filters: Record<string, string> = { q: query, plan, status, joined, ...(adminF !== "" ? { admin: adminF } : {}) };
  const params = new URLSearchParams({ ...filters, page: String(page), per_page: "8" });
  const summary = useApi<Summary>("/admin/users/summary");
  const list = useApi<List>(`/admin/users?${params}`);
  const plans = useApi<Plan[]>("/admin/plans", 0);
  const mine = useApi<BizRes>("/admin/my-businesses", 60000);
  const [askBiz, setAskBiz] = useState(false);

  const s = summary.data;
  const planItems = useMemo(() => Object.entries(s?.by_plan ?? {}).map(([label, value]) => ({ label, value })), [s]);
  const isSuper = !!s?.is_super;

  async function refresh() { await Promise.all([summary.reload(), list.reload()]); }
  async function remove(u: Row) {
    if (!window.confirm(`Delete ${u.name} (User ID ${u.id}) with all their posts and connected accounts? This cannot be undone.`)) return;
    try { await send(`/admin/users/${u.id}`, "DELETE"); await refresh(); flash.ok(`${u.name} deleted.`); } catch (e) { flash.fail(e); }
  }
  async function bulk(next: string) {
    try {
      for (const id of selected) await send(`/admin/users/${id}`, "PATCH", { status: next });
      setSelected([]); await refresh(); flash.ok(`${selected.length} user(s) set to ${next}.`);
    } catch (e) { flash.fail(e); }
  }
  async function exportAll() {
    try {
      const all = await send<List>(`/admin/users?${new URLSearchParams({ ...filters, page: "1", per_page: "1000" })}`, "GET");
      downloadCsv("users.csv", [["User ID", "Name", "Email", "Phone", "Admin", "Plan", "Status", "Joined", "Last active", "AI content used", "Limit"],
        ...all.items.map((u) => [u.code, u.name, u.email, u.phone ?? "", u.admin_name ?? "", u.plan, u.status, u.created_at, u.last_active_at ?? "", u.used, u.lim])]);
    } catch (e) { flash.fail(e); }
  }

  const days = lastDays(s?.series.total.length ?? 30);
  const rows = list.data?.items ?? [];
  const allChecked = rows.length > 0 && rows.every((r) => selected.includes(r.id));

  return (
    <div className="space-y-4 pb-4">
      {flash.node}
      <PageHeader title="User Management" subtitle={isSuper ? "Every user of every admin. Create, edit or delete users and choose their admin."
        : "Create your users, and edit, suspend or delete them. Every user gets the full User Portal."}
        actions={<>
          <button type="button" onClick={() => setImporting(true)} className="sf-btn-ghost inline-flex h-10 items-center gap-2 px-3 text-sm"><Upload className="h-4 w-4" /> Import Users</button>
          <button type="button" onClick={exportAll} className="sf-btn-ghost inline-flex h-10 items-center gap-2 px-3 text-sm"><Download className="h-4 w-4" /> Export this list</button>
          <a href="/api/admin/exports/users.xlsx" className="sf-btn-ghost inline-flex h-10 items-center gap-2 px-3 text-sm"><Download className="h-4 w-4" /> Users Excel</a>
          <button type="button" onClick={() => setAdding(true)} className="sf-btn inline-flex h-10 items-center gap-2 px-4 text-sm"><Plus className="h-4 w-4" /> Add User</button>
        </>} />
      <ErrorNote text={summary.error || list.error} />

      {!isSuper && (mine.data?.businesses.length ?? 0) > 0 && (
        <Panel title="Your businesses" actions={<button type="button" onClick={() => setAskBiz(true)} className="sf-btn-ghost inline-flex h-9 items-center gap-2 px-3 text-xs"><Plus className="h-4 w-4" /> Ask for another business</button>}>
          <p className="mb-2 text-xs text-violet-200/70">Set by the Super Admin. Every user works for one business and can post and connect accounts only for it.</p>
          <div className="grid gap-2 sm:grid-cols-2 xl:grid-cols-4">
            {mine.data?.businesses.map((b) => (
              <div key={b.id} className="rounded-xl border border-violet-400/25 bg-white/5 p-3">
                <div className="flex items-center gap-2 font-semibold"><Building2 className="h-4 w-4 text-purple-300" /> {b.name}</div>
                <div className="text-xs text-violet-200/70">{b.label} · {b.users} of {b.user_limit} users{b.status !== "active" ? " · suspended" : ""}</div>
                <div className="mt-2"><Meter used={b.users} limit={b.user_limit} /></div>
              </div>
            ))}
          </div>
          {(mine.data?.requests ?? []).filter((r) => r.status === "pending").length > 0 && (
            <p className="mt-2 text-xs text-amber-200">Waiting for the Super Admin: {(mine.data?.requests ?? []).filter((r) => r.status === "pending")
              .map((r) => r.kind === "new_business" ? `new business ${r.requested_name}` : `${r.user_name ?? "a user"} asks for ${r.requested_label}`).join("; ")}</p>
          )}
        </Panel>
      )}

      {!s ? <Loading /> : (
        <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-5">
          <Kpi icon={Users} label="Total Users" onClick={() => { setStatus(""); setJoined(""); setPlan(""); setPage(1); }} value={num(s.kpi.total)} delta={s.kpi.total_delta} spark={s.series.total} />
          <Kpi icon={UserCheck} label="Active Users" onClick={() => { setStatus("active"); setJoined(""); setPage(1); }} value={num(s.kpi.active)} delta={s.kpi.active_delta} spark={s.series.active} color={PAP.green} />
          <Kpi icon={UserMinus} label="Inactive / Suspended" onClick={() => { setStatus("suspended"); setJoined(""); setPage(1); }} value={num(s.kpi.inactive)} color={PAP.red}
            sub={<span className="text-xs text-violet-200/65">{s.kpi.total ? Math.round((s.kpi.inactive / s.kpi.total) * 100) : 0}% of all users</span>} />
          <Kpi icon={Crown} label="Paid Subscriptions" href="/admin/plans" value={num(s.kpi.paid)} color={PAP.gold}
            sub={<span className="text-xs text-violet-200/65">{s.kpi.total ? Math.round((s.kpi.paid / s.kpi.total) * 100) : 0}% conversion</span>} />
          <Kpi icon={UserPlus} label="New This Month" onClick={() => { setStatus(""); setJoined("30"); setPage(1); }} value={num(s.kpi.new_month)} delta={s.kpi.new_delta} spark={s.series.new} color={PAP.blue} />
        </div>
      )}

      <div className="grid gap-4 2xl:grid-cols-[1fr_330px]">
        <Panel pad={false} className="min-w-0">
          <div className="flex flex-wrap items-center gap-2 p-4 pb-3">
            <div className="relative min-w-[220px] flex-1">
              <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-violet-200/60" />
              <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search by name, email, phone or User ID" className="sf-input pl-9" />
            </div>
            <select aria-label="Plan" value={plan} onChange={(e) => { setPlan(e.target.value); setPage(1); }} className="sf-input w-auto">
              <option value="">All Plans</option>{s?.plans.map((p) => <option key={p.id} value={p.name}>{p.name}</option>)}
            </select>
            {isSuper && (
              <select aria-label="Admin" value={adminF} onChange={(e) => { setAdminF(e.target.value); setPage(1); }} className="sf-input w-auto">
                <option value="">All Admins</option><option value="0">No admin (self sign-up)</option>
                {s?.admins.map((a) => <option key={a.id} value={a.id}>{a.name} (ID {a.id})</option>)}
              </select>
            )}
            <select aria-label="Status" value={status} onChange={(e) => { setStatus(e.target.value); setPage(1); }} className="sf-input w-auto">
              <option value="">All Status</option>{STATUSES.map((r) => <option key={r} value={r}>{title(r)}</option>)}
            </select>
            <select aria-label="Joined" value={joined} onChange={(e) => { setJoined(e.target.value); setPage(1); }} className="sf-input w-auto">
              <option value="">Joined: Any time</option><option value="7">Last 7 days</option><option value="30">Last 30 days</option>
              <option value="90">Last 90 days</option><option value="365">Last year</option>
            </select>
          </div>
          {selected.length > 0 && (
            <div className="mx-4 mb-2 flex flex-wrap items-center gap-2 rounded-xl bg-purple-500/10 px-3 py-2 text-sm">
              <b>{selected.length} selected</b>
              <button type="button" onClick={() => bulk("active")} className="sf-btn-ghost h-8 px-3 text-xs">Activate</button>
              <button type="button" onClick={() => bulk("suspended")} className="sf-btn-ghost h-8 px-3 text-xs">Suspend</button>
              <button type="button" onClick={() => setSelected([])} className="ml-auto text-xs text-violet-200/70 hover:text-white">Clear</button>
            </div>
          )}
          <div className="overflow-x-auto">
            <table className="sf-table w-full">
              <thead><tr>
                <th><input type="checkbox" className="sf-check" aria-label="Select all" checked={allChecked}
                  onChange={(e) => setSelected(e.target.checked ? Array.from(new Set([...selected, ...rows.map((r) => r.id)])) : selected.filter((id) => !rows.some((r) => r.id === id)))} /></th>
                <th>User</th><th>User ID</th><th>Phone</th>{isSuper && <th>Admin</th>}<th>Business</th><th>Plan</th><th>Status</th><th>Joined</th><th>Last Active</th><th>Usage</th><th className="text-right">Actions</th>
              </tr></thead>
              <tbody>
                {rows.map((u) => (
                  <tr key={u.id}>
                    <td><input type="checkbox" className="sf-check" aria-label={`Select ${u.name}`} checked={selected.includes(u.id)}
                      onChange={(e) => setSelected(e.target.checked ? [...selected, u.id] : selected.filter((x) => x !== u.id))} /></td>
                    <td><div className="flex items-center gap-2"><Avatar name={u.name} size={32} />
                      <div className="min-w-0 leading-tight"><div className="truncate font-medium">{u.name}</div><div className="truncate text-xs text-violet-200/65">{u.email}</div></div></div></td>
                    <td className="text-violet-200/80">{u.code}</td>
                    <td className="whitespace-nowrap">{u.phone || "—"}</td>
                    {isSuper && <td className="whitespace-nowrap">{u.admin_name ? <>{u.admin_name} <span className="text-xs text-violet-200/60">#{u.adminid}</span></> : <span className="text-violet-200/50">No admin</span>}</td>}
                    <td className="whitespace-nowrap">{u.business_name ? <>{u.business_name}<div className="text-xs text-violet-200/60">{u.business_label}</div></> : <span className="text-amber-300">Not chosen</span>}
                      {u.restricted && <div className="text-[11px] text-red-300">restricted by Super Admin</div>}
                      {!u.restricted && u.strikes > 0 && <div className="text-[11px] text-amber-300">{u.strikes} blocked attempt{u.strikes === 1 ? "" : "s"}</div>}</td>
                    <td>{u.plan}</td>
                    <td><StatusBadge status={u.status} /></td>
                    <td className="whitespace-nowrap">{dateText(u.created_at)}</td>
                    <td className="whitespace-nowrap text-violet-200/80">{u.last_active_at ? timeAgo(u.last_active_at) : "Never"}</td>
                    <td className="min-w-[110px]"><div className="mb-1 text-xs">{u.lim < 0 ? "Unlimited" : `${Math.round(u.usage_pct)}%`}</div><Meter used={u.used} limit={u.lim} /></td>
                    <td><div className="flex justify-end gap-1">
                      <button type="button" aria-label="View" onClick={() => setView(u.id)} className="rounded-lg p-1.5 hover:bg-white/10"><Eye className="h-4 w-4" /></button>
                      <button type="button" aria-label="Edit" onClick={() => setEditing(u)} className="rounded-lg p-1.5 hover:bg-white/10"><Pencil className="h-4 w-4" /></button>
                      <button type="button" aria-label="Delete" onClick={() => remove(u)} className="rounded-lg p-1.5 text-red-300 hover:bg-red-500/15"><Trash2 className="h-4 w-4" /></button>
                    </div></td>
                  </tr>
                ))}
              </tbody>
            </table>
            {list.data && rows.length === 0 && <Empty text="No users match these filters." />}
          </div>
          {list.data && <div className="px-4 pb-4"><Pager page={page} perPage={list.data.per_page} total={list.data.total} onPage={setPage} /></div>}
        </Panel>

        <div className="space-y-4">
          <Panel title="Users by Plan">
            <div className="flex items-center gap-4"><Donut items={planItems} sub="Users" size={130} /><Legend items={planItems} /></div>
          </Panel>
          {isSuper && s && s.admins.length > 0 && (
            <Panel title="Users per Admin"><BarList items={s.admins.slice(0, 8).map((a) => ({ label: a.name, value: a.users }))} /></Panel>
          )}
          {s && <Panel title="User Growth (30 days)"><LineChart labels={days} height={150} series={[{ label: "Total users", data: s.series.total }]} /></Panel>}
        </div>
      </div>

      {view !== null && <UserDrawer id={view} onClose={() => setView(null)} plans={plans.data ?? []} onChanged={refresh} flash={flash} />}
      {editing && <EditUser row={editing} isSuper={isSuper} onClose={() => setEditing(null)} onSaved={async () => { setEditing(null); await refresh(); mine.reload(); flash.ok("User saved."); }} flash={flash} />}
      {adding && <AddUser plans={plans.data ?? []} admins={isSuper ? s?.admins ?? [] : null} onClose={() => setAdding(false)} onSaved={async () => { setAdding(false); await refresh(); mine.reload(); flash.ok("User added."); }} flash={flash} />}
      {askBiz && <AskBusiness onClose={() => setAskBiz(false)} onSent={() => { setAskBiz(false); mine.reload(); flash.ok("Sent to the Super Admin. You will get a notification with the answer."); }} flash={flash} />}
      {importing && <ImportUsers onClose={() => setImporting(false)} onDone={refresh} flash={flash} />}
    </div>
  );
}

type Flash = ReturnType<typeof useFlash>;

function EditUser({ row, isSuper, onClose, onSaved, flash }: { row: Row; isSuper: boolean; onClose: () => void; onSaved: () => void; flash: Flash }) {
  const [f, setF] = useState({ name: row.name, email: row.email, phone: row.phone ?? "", status: row.status });
  const [biz, setBiz] = useState(row.business_id ? String(row.business_id) : "");
  const own = useApi<BizRes>(row.adminid ? `/admin/my-businesses${isSuper ? `?admin_id=${row.adminid}` : ""}` : null, 0);
  const [busy, setBusy] = useState(false);
  async function save() {
    setBusy(true);
    const moved = biz && Number(biz) !== row.business_id;
    try { await send(`/admin/users/${row.id}`, "PATCH", moved ? { ...f, business_id: Number(biz) } : f); onSaved(); } catch (e) { flash.fail(e); } finally { setBusy(false); }
  }
  return (
    <Modal open onClose={onClose} title={`Edit ${row.name}`} footer={<>
      <button type="button" onClick={onClose} className="sf-btn-ghost h-10 px-4 text-sm">Cancel</button>
      <button type="button" disabled={busy} onClick={save} className="sf-btn h-10 px-4 text-sm">Save</button></>}>
      <div className="space-y-3">
        <Field label="Name"><input className="sf-input" value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} /></Field>
        <Field label="Email"><input className="sf-input" value={f.email} onChange={(e) => setF({ ...f, email: e.target.value })} /></Field>
        <div className="grid grid-cols-2 gap-3">
          <Field label="Phone number"><input className="sf-input" value={f.phone} onChange={(e) => setF({ ...f, phone: e.target.value })} placeholder="+91 …" /></Field>
          <Field label="Status"><select className="sf-input" value={f.status} onChange={(e) => setF({ ...f, status: e.target.value })}>{STATUSES.map((r) => <option key={r} value={r}>{title(r)}</option>)}</select></Field>
        </div>
        {(own.data?.businesses.length ?? 0) > 0 && (
          <Field label="Business" hint="Moving a user to another business is recorded and the Super Admin is told.">
            <select className="sf-input" value={biz} onChange={(e) => setBiz(e.target.value)}>
              {!row.business_id && <option value="">Choose…</option>}
              {own.data?.businesses.map((b) => <option key={b.id} value={b.id} disabled={b.id !== row.business_id && (b.seats_left <= 0 || b.status !== "active")}>
                {b.name} ({b.label}) · {b.users}/{b.user_limit}{b.id !== row.business_id && b.seats_left <= 0 ? " · full" : ""}</option>)}
            </select>
          </Field>
        )}
        <p className="text-xs text-violet-200/65">Suspended, pending and inactive users are signed out and cannot sign in.</p>
      </div>
    </Modal>
  );
}

function AskBusiness({ onClose, onSent, flash }: { onClose: () => void; onSent: () => void; flash: Flash }) {
  const [f, setF] = useState({ business_name: "", business_type: "real_estate", type_name: "", user_limit: 5, reason: "" });
  const [busy, setBusy] = useState(false);
  async function save() {
    setBusy(true);
    try { await send("/admin/business-requests", "POST", f); onSent(); } catch (e) { flash.fail(e); } finally { setBusy(false); }
  }
  return (
    <Modal open onClose={onClose} title="Ask the Super Admin for another business" footer={<>
      <button type="button" onClick={onClose} className="sf-btn-ghost h-10 px-4 text-sm">Cancel</button>
      <button type="button" disabled={busy || f.business_name.trim().length < 2 || !typeOk(f.business_type, f.type_name)} onClick={save} className="sf-btn h-10 px-4 text-sm">Send request</button></>}>
      <div className="space-y-3">
        <Field label="Business name"><input className="sf-input" value={f.business_name} onChange={(e) => setF({ ...f, business_name: e.target.value })} placeholder="Suresh Restaurant" /></Field>
        <div className="grid grid-cols-2 gap-3">
          <Field label="Business type"><BusinessTypeField type={f.business_type} own={f.type_name} onChange={(business_type, type_name) => setF({ ...f, business_type, type_name })} /></Field>
          <Field label="Users needed"><input className="sf-input" type="number" min={0} value={f.user_limit} onChange={(e) => setF({ ...f, user_limit: Number(e.target.value) })} /></Field>
        </div>
        <Field label="Why (optional)"><input className="sf-input" value={f.reason} onChange={(e) => setF({ ...f, reason: e.target.value })} placeholder="We opened a new restaurant" /></Field>
      </div>
    </Modal>
  );
}

function AddUser({ plans, admins, onClose, onSaved, flash }: {
  plans: Plan[]; admins: Summary["admins"] | null; onClose: () => void; onSaved: () => void; flash: Flash;
}) {
  const [f, setF] = useState({ name: "", email: "", phone: "", password: "", plan: "Free Plan", status: "active", admin_id: "", business_id: "" });
  const [busy, setBusy] = useState(false);
  // the admin's businesses: his own, or (for the Super Admin) those of the admin picked above
  const bz = useApi<BizRes>(admins ? (f.admin_id ? `/admin/my-businesses?admin_id=${f.admin_id}` : null) : "/admin/my-businesses", 0);
  const list = admins && !f.admin_id ? [] : bz.data?.businesses ?? [];
  async function save() {
    setBusy(true);
    try {
      const { admin_id, business_id, ...rest } = f;
      await send("/admin/users", "POST", { ...rest, email: f.email.trim().toLowerCase(), admin_id: admin_id ? Number(admin_id) : null,
        business_id: business_id ? Number(business_id) : null });
      onSaved();
    } catch (e) { flash.fail(e); } finally { setBusy(false); }
  }
  return (
    <Modal open onClose={onClose} title="Create user" footer={<>
      <button type="button" onClick={onClose} className="sf-btn-ghost h-10 px-4 text-sm">Cancel</button>
      <button type="button" disabled={busy} onClick={save} className="sf-btn h-10 px-4 text-sm">Add user</button></>}>
      <div className="space-y-3">
        <Field label="Full name"><input className="sf-input" value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} /></Field>
        <Field label="Email (they sign in with this)"><input className="sf-input" type="email" value={f.email} onChange={(e) => setF({ ...f, email: e.target.value })} /></Field>
        <Field label="Phone number"><input className="sf-input" value={f.phone} onChange={(e) => setF({ ...f, phone: e.target.value })} placeholder="+91 98765 43210" /></Field>
        {admins && (
          <Field label="Admin this user belongs to">
            <select className="sf-input" value={f.admin_id} onChange={(e) => setF({ ...f, admin_id: e.target.value, business_id: "" })}>
              <option value="">No admin</option>{admins.map((a) => <option key={a.id} value={a.id}>{a.name} (ID {a.id}){a.company ? ` · ${a.company}` : ""}</option>)}
            </select>
          </Field>
        )}
        {list.length > 0 && (
          <Field label="Business this user works for" hint="The user can post and connect accounts only for this business.">
            <select className="sf-input" value={f.business_id} onChange={(e) => setF({ ...f, business_id: e.target.value })}>
              <option value="">Choose a business…</option>
              {list.map((b) => <option key={b.id} value={b.id} disabled={b.seats_left <= 0 || b.status !== "active"}>
                {b.name} ({b.label}) · {b.users}/{b.user_limit} users{b.seats_left <= 0 ? " · full" : b.status !== "active" ? " · suspended" : ""}</option>)}
            </select>
          </Field>
        )}
        <Field label="Password" hint="8+ characters with a letter and a number. Share it with the user privately; they can change it with Forgot password.">
          <input className="sf-input" type="password" autoComplete="new-password" value={f.password} onChange={(e) => setF({ ...f, password: e.target.value })} />
        </Field>
        <div className="grid grid-cols-2 gap-3">
          <Field label="Plan"><select className="sf-input" value={f.plan} onChange={(e) => setF({ ...f, plan: e.target.value })}>{plans.map((p) => <option key={p.id} value={p.name}>{p.name}</option>)}</select></Field>
          <Field label="Status"><select className="sf-input" value={f.status} onChange={(e) => setF({ ...f, status: e.target.value })}>{STATUSES.map((r) => <option key={r} value={r}>{title(r)}</option>)}</select></Field>
        </div>
        <p className="text-xs text-violet-200/65">The User ID is made automatically. The user gets every User Portal feature and a welcome email.</p>
      </div>
    </Modal>
  );
}

function ImportUsers({ onClose, onDone, flash }: { onClose: () => void; onDone: () => void; flash: Flash }) {
  const [csv, setCsv] = useState("name,email,phone,plan,business\n");
  const [result, setResult] = useState<{ created: { email: string; temporary_password: string }[]; skipped: { row: number; reason: string }[] } | null>(null);
  const [busy, setBusy] = useState(false);
  async function run() {
    setBusy(true);
    try { const r = await send<typeof result>("/admin/users/import", "POST", { csv }); setResult(r); onDone(); } catch (e) { flash.fail(e); } finally { setBusy(false); }
  }
  return (
    <Modal open onClose={onClose} title="Import users from CSV" wide footer={result ? (
      <>
        <button type="button" onClick={() => downloadCsv("imported-users.csv", [["email", "temporary password"], ...result.created.map((c) => [c.email, c.temporary_password])])} className="sf-btn-ghost h-10 px-4 text-sm">Download passwords</button>
        <button type="button" onClick={onClose} className="sf-btn h-10 px-4 text-sm">Done</button>
      </>
    ) : (
      <>
        <button type="button" onClick={onClose} className="sf-btn-ghost h-10 px-4 text-sm">Cancel</button>
        <button type="button" disabled={busy} onClick={run} className="sf-btn h-10 px-4 text-sm">Import</button>
      </>)}>
      {result ? (
        <div className="space-y-2 text-sm">
          <p><b>{result.created.length}</b> user(s) created, <b>{result.skipped.length}</b> skipped. Each new user gets a temporary password (download it now, it is not shown again).</p>
          {result.skipped.map((s) => <p key={s.row} className="text-xs text-amber-200">Row {s.row}: {s.reason}</p>)}
        </div>
      ) : (
        <div className="space-y-3">
          <p className="text-sm text-violet-200/80">One user per line: <code>name,email,phone,plan</code>. Plan is optional (Free Plan).</p>
          <input type="file" accept=".csv,text/csv" className="text-sm" onChange={(e) => e.target.files?.[0]?.text().then(setCsv)} />
          <textarea className="sf-input font-mono" rows={9} value={csv} onChange={(e) => setCsv(e.target.value)} />
        </div>
      )}
    </Modal>
  );
}

function UserDrawer({ id, onClose, plans, onChanged, flash }: { id: number; onClose: () => void; plans: Plan[]; onChanged: () => void; flash: Flash }) {
  const { data: d, reload } = useApi<Detail>(`/admin/users/${id}`);
  const [tab, setTab] = useState("overview");
  const [planId, setPlanId] = useState<number | "">("");
  const [billing, setBilling] = useState("monthly");
  const [pay, setPay] = useState(true);
  const [pw, setPw] = useState("");
  const [busy, setBusy] = useState(false);

  async function run(fn: () => Promise<unknown>, msg: string) {
    setBusy(true);
    try { await fn(); await reload(); onChanged(); flash.ok(msg); } catch (e) { flash.fail(e); } finally { setBusy(false); }
  }
  if (!d) return <Modal open onClose={onClose} title="User"><Loading /></Modal>;
  const L = d.plan_info.limits;
  const rows: [string, number, number, (n: number) => string][] = [
    ["AI content (this month)", d.used.ai_content, L.ai_content ?? -1, num],
    ["Videos (this month)", d.used.video, L.video ?? -1, num],
    ["Social accounts", d.used.social_accounts, L.social_accounts ?? -1, num],
    ["Workflows (this month)", d.used.workflows, L.workflows ?? -1, num],
    ["API requests (this month)", d.used.api_requests, L.api_requests ?? -1, num],
    ["Storage", d.used.storage_bytes, d.storage_limit_bytes, bytes],
  ];
  return (
    <Modal open onClose={onClose} title={d.name} wide>
      <div className="mb-3 flex flex-wrap items-center gap-3">
        <Avatar name={d.name} size={48} />
        <div className="min-w-0 flex-1 leading-tight">
          <div className="text-sm text-violet-200/80">{d.email}</div>
          <div className="mt-1 flex flex-wrap gap-2 text-xs"><span className="text-violet-200/70">{d.code}</span><StatusBadge status={d.status} /><span>{d.plan}</span>{d.phone && <span>· {d.phone}</span>}{d.admin_name && <span>· Admin: {d.admin_name}</span>}</div>
        </div>
        <div className="text-right text-xs text-violet-200/70">Joined {dateText(d.created_at)}<br />Last active {d.last_active_at ? timeAgo(d.last_active_at) : "never"}</div>
      </div>
      <Tabs value={tab} onChange={setTab} tabs={[{ key: "overview", label: "Overview" }, { key: "plan", label: "Plan & Billing" }, { key: "activity", label: "Activity" }, { key: "security", label: "Security" }]} />
      <div className="pt-4">
        {tab === "overview" && (
          <div className="space-y-4">
            <div className="grid grid-cols-2 gap-2 sm:grid-cols-5">
              {([["Content", d.totals.content], ["Workflows", d.totals.workflows], ["Published", d.totals.published], ["Media files", d.totals.media], ["Accounts", d.totals.accounts]] as const).map(([k, v]) => (
                <div key={k} className="rounded-xl border border-violet-400/20 bg-white/5 p-3 text-center"><div className="text-lg font-bold">{num(v)}</div><div className="text-xs text-violet-200/70">{k}</div></div>
              ))}
            </div>
            <div className="space-y-3">
              {rows.map(([label, used, limit, fmt]) => (
                <div key={label} className="text-sm">
                  <div className="mb-1 flex justify-between"><span className="text-violet-200/85">{label}</span><span>{fmt(used)} / {limit < 0 ? "Unlimited" : fmt(limit)}</span></div>
                  <Meter used={used} limit={limit} />
                </div>
              ))}
            </div>
            <LineChart labels={lastDays(d.series.api.length)} height={140} series={[{ label: "API requests", data: d.series.api }, { label: "Content", data: d.series.content, color: PAP.gold }]} />
          </div>
        )}
        {tab === "plan" && (
          <div className="space-y-4 text-sm">
            <div className="rounded-xl border border-violet-400/20 bg-white/5 p-3">
              <div className="font-semibold">{d.plan}</div>
              {d.subscription ? (
                <div className="mt-1 text-violet-200/80">{title(d.subscription.billing)} · ₹{num(d.subscription.amount)} · since {dateText(d.subscription.started_at)}
                  {d.subscription.next_billing_at && <> · renews {dateText(d.subscription.next_billing_at)}</>}</div>
              ) : <div className="mt-1 text-violet-200/70">No paid subscription. Limits: {limitText(L.ai_content)} AI content, {limitText(L.video)} videos per month.</div>}
            </div>
            <div className="grid gap-3 sm:grid-cols-3">
              <Field label="Change plan to"><select className="sf-input" value={planId} onChange={(e) => setPlanId(e.target.value ? Number(e.target.value) : "")}>
                <option value="">Choose a plan</option>{plans.map((p) => <option key={p.id} value={p.id}>{p.name} · ₹{num(p.price_month)}/mo</option>)}</select></Field>
              <Field label="Billing"><select className="sf-input" value={billing} onChange={(e) => setBilling(e.target.value)}><option value="monthly">Monthly</option><option value="yearly">Yearly</option></select></Field>
              <label className="flex items-end gap-2 pb-2.5 text-sm"><input type="checkbox" className="sf-check" checked={pay} onChange={(e) => setPay(e.target.checked)} /> Record the payment</label>
            </div>
            <button type="button" disabled={busy || planId === ""} className="sf-btn h-10 px-4 text-sm"
              onClick={() => run(() => send(`/admin/users/${d.id}/plan`, "POST", { plan_id: planId, billing, record_payment: pay }), "Plan changed.")}>Change plan</button>
            <div>
              <div className="mb-2 font-semibold">Payments</div>
              {d.payments.length === 0 ? <p className="text-violet-200/65">No payments recorded.</p> : (
                <table className="sf-table w-full"><tbody>{d.payments.map((p) => (
                  <tr key={p.id}><td>{dateText(p.created_at)}</td><td>{p.description}</td><td>₹{num(p.amount)}</td><td><StatusBadge status={p.status} /></td></tr>
                ))}</tbody></table>
              )}
            </div>
          </div>
        )}
        {tab === "activity" && (d.activity.length === 0 ? <Empty text="No activity yet." /> : (
          <table className="sf-table w-full"><thead><tr><th>When</th><th>Action</th><th>IP</th><th>Status</th></tr></thead><tbody>
            {d.activity.map((a) => <tr key={a.id}><td className="whitespace-nowrap">{dateText(a.created_at, true)}</td><td>{title(a.action)}</td><td>{a.ip ?? "—"}</td><td><StatusBadge status={a.status} /></td></tr>)}
          </tbody></table>
        ))}
        {tab === "security" && (
          <div className="space-y-4 text-sm">
            <div className="flex flex-wrap items-end gap-2">
              <Field label="Set a new password"><input className="sf-input w-64" type="password" autoComplete="new-password" value={pw} onChange={(e) => setPw(e.target.value)} /></Field>
              <button type="button" disabled={busy || pw.length < 8} className="sf-btn h-10 px-4 text-sm" onClick={() => run(() => send(`/admin/users/${d.id}/password`, "POST", { password: pw }).then(() => setPw("")), "Password changed.")}><KeyRound className="mr-1 inline h-4 w-4" />Save password</button>
              <button type="button" disabled={busy} className="sf-btn-ghost h-10 px-4 text-sm" onClick={() => run(() => send(`/admin/users/${d.id}/password`, "POST", { send_email: true }), "Reset link emailed.")}>Email a reset link</button>
            </div>
            <div className="flex flex-wrap gap-2">
              {d.status !== "suspended"
                ? <button type="button" disabled={busy} className="sf-btn-ghost h-10 px-4 text-sm" onClick={() => run(() => send(`/admin/users/${d.id}`, "PATCH", { status: "suspended" }), "User suspended.")}>Suspend user</button>
                : <button type="button" disabled={busy} className="sf-btn-ghost h-10 px-4 text-sm" onClick={() => run(() => send(`/admin/users/${d.id}`, "PATCH", { status: "active" }), "User activated.")}>Activate user</button>}
              <button type="button" disabled={busy} className="inline-flex h-10 items-center gap-2 rounded-xl border border-red-400/40 bg-red-500/10 px-4 text-sm text-red-300 hover:bg-red-500/20"
                onClick={() => { if (window.confirm(`Delete ${d.name} and all their content? This cannot be undone.`)) run(() => send(`/admin/users/${d.id}`, "DELETE").then(onClose), "User deleted."); }}>
                <Trash2 className="h-4 w-4" /> Delete user
              </button>
            </div>
          </div>
        )}
      </div>
    </Modal>
  );
}
