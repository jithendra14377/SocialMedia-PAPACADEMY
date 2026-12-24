"use client";
// Super Admin > Business Control
//   Requests:  users (and admins) asking to use another business. Approve or reject.
//   Warnings:  every blocked attempt to use another business, and automatic restrictions.
//   Users:     every admin > business > user, with restrict / suspend / move / edit / delete.
//   Daily report: today's activity, Excel download and the daily email.
import { useMemo, useState } from "react";
import { Building2, CheckCircle2, Download, Mail, Search, ShieldAlert, Trash2, UserCog, X } from "lucide-react";
import {
  Badge, Empty, ErrorNote, Field, Loading, Modal, Panel, Tabs, Toggle, dateText, send, useApi, useFlash,
} from "@/components/admin/kit";
import { BusinessTypeField, typeOk } from "@/components/BusinessTypeField";
import { timeAgo } from "@/lib/format";

type Biz = { id: number; name: string; type: string; label: string; status: string; user_limit: number; users: number; admin_id: number };
type Req = {
  id: number; kind: string; user_id: number | null; user_name: string | null; user_email: string | null; admin_id: number;
  admin_name: string; business_id: number | null; business_name: string | null; business_type: string | null; requested_type: string; requested_label: string; requested_type_name: string; business_label: string;
  requested_name: string; platform: string | null; user_limit: number | null; reason: string; excerpt: string; status: string;
  decision_note: string; created_at: string; decided_at: string | null; decided_by_name: string | null; strikes: number | null;
};
type ReqRes = { items: Req[]; businesses: Record<string, Biz[]> };
type Ev = {
  id: number; user_id: number | null; user_name: string; admin_id: number | null; admin_name: string | null; business_name: string | null;
  kind: string; detail: Record<string, string>; strikes: number; auto_restricted: boolean; reviewed_at: string | null; created_at: string;
};
type TUser = {
  id: number; name: string; email: string; phone: string; status: string; admin_id: number | null; business_id: number | null;
  restrict_integrate: boolean; restrict_generate: boolean; restrict_publish: boolean; strikes: number; grants: number[];
  accounts: number; posts: number; last_active_at: string | null;
};
type Tree = { admins: { id: number; name: string; email: string; is_active: boolean }[]; businesses: Biz[]; users: TUser[]; strike_limit: number };
type Overview = { pending: number; warnings_today: number; unreviewed: number; restricted: number; suspended: number; businesses: number; unassigned: number; strike_limit: number; today: string };
type Report = {
  day: string; kpi: Record<string, number>;
  admins: { id: number; name: string; businesses: string; users: number; actions: number; warnings: number }[];
  top_users: { id: number; name: string; admin: string | null; business: string | null; actions: number; posts: number; warnings: number }[];
  warnings: { created_at: string; user_name: string; adminfullname: string | null; kind: string; detected: string | null; strikes: number; auto_restricted: boolean }[];
  email: { sent_at: string | null; to: string[]; hour: string };
};

const KIND: Record<string, string> = {
  integration: "Add social accounts for another business", content: "Make posts for another business",
  new_business: "Admin asks for a new business", unrestrict: "Switch the account on again",
};
const EVENT: Record<string, string> = {
  content_mismatch: "Post for another business", integration_other_business: "Account for another business",
  business_create: "Tried to add a business",
};

export default function BusinessControl() {
  const [tab, setTab] = useState("requests");
  const [only, setOnly] = useState("all");
  const ov = useApi<Overview>("/super/business/overview", 20000);
  const o = ov.data;
  return (
    <div className="space-y-3 pb-4">
      <div className="sf-panel flex flex-wrap items-center gap-3 px-5 py-3">
        <ShieldAlert className="h-9 w-9 text-amber-300" />
        <div className="mr-auto">
          <h1 className="text-2xl font-bold leading-tight">Business Control</h1>
          <p className="text-sm text-violet-200/70">Every user works for one business of their admin. Approve or reject requests for another business,
            look at warnings, and restrict, suspend, edit or delete users. After {o?.strike_limit ?? 3} wrong attempts the Content tab is frozen, or connecting accounts is switched off, until you approve the request.</p>
        </div>
      </div>
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4 xl:grid-cols-7">
        {([["Requests waiting", o?.pending, "amber", "requests"], ["Warnings today", o?.warnings_today, "red", "warnings"], ["Not reviewed", o?.unreviewed, "red", "warnings"],
          ["Restricted users", o?.restricted, "amber", "users"], ["Suspended users", o?.suspended, "slate", "users"], ["Businesses", o?.businesses, "teal", "users"],
          ["Users without business", o?.unassigned, "amber", "users"]] as [string, number | undefined, string, string][]).map(([l, v, t, open]) => (
          <button key={l} type="button" onClick={() => { setTab(open); setOnly(l.startsWith("Restricted") || l.startsWith("Suspended") ? "restricted" : "all"); }}
            className="sf-panel px-4 py-3 text-left transition hover:-translate-y-0.5 hover:border-purple-400/60">
            <div className={`text-2xl font-bold ${t === "red" && v ? "text-red-300" : t === "amber" && v ? "text-amber-300" : ""}`}>{v ?? "…"}</div>
            <div className="text-xs text-violet-200/70">{l}</div>
          </button>
        ))}
      </div>
      <div className="sf-panel p-1.5">
        <Tabs value={tab} onChange={setTab} tabs={[
          { key: "requests", label: "Requests", count: o?.pending || undefined },
          { key: "warnings", label: "Warnings", count: o?.unreviewed || undefined },
          { key: "users", label: "Users & restrictions" },
          { key: "report", label: "Daily report" },
        ]} />
      </div>
      {tab === "requests" && <Requests onChange={ov.reload} />}
      {tab === "warnings" && <Warnings onChange={ov.reload} />}
      {tab === "users" && <UsersTree key={only} start={only} onChange={ov.reload} />}
      {tab === "report" && <DailyReport />}
    </div>
  );
}

// ---------------- Requests ----------------
function Requests({ onChange }: { onChange: () => void }) {
  const [status, setStatus] = useState("pending");
  const { data, error, loading, reload } = useApi<ReqRes>(`/super/business/requests?status=${status}`, 20000);
  const flash = useFlash();
  const [approve, setApprove] = useState<Req | null>(null);
  const [reject, setReject] = useState<Req | null>(null);
  const [note, setNote] = useState("");
  const [mode, setMode] = useState<"existing" | "new">("existing");
  const [bizId, setBizId] = useState("");
  const [nb, setNb] = useState({ name: "", business_type: "other", type_name: "", user_limit: 5 });
  const [reset, setReset] = useState(true);
  const [err, setErr] = useState("");
  const items = data?.items ?? [];
  const bizOf = (r: Req) => (data?.businesses[String(r.admin_id)] ?? []);

  function openApprove(r: Req) {
    const list = bizOf(r);
    const same = list.find((b) => b.type === r.requested_type && b.id !== r.business_id);
    setApprove(r); setNote(""); setErr(""); setReset(true);
    setMode(r.kind === "new_business" || !same ? "new" : "existing");
    setBizId(String(same?.id ?? list.find((b) => b.id !== r.business_id)?.id ?? ""));
    setNb({ name: r.requested_name || "", business_type: r.requested_type || "other", type_name: r.requested_type_name ?? "", user_limit: r.user_limit ?? 5 });
  }
  async function doApprove() {
    if (!approve) return;
    setErr("");
    const body: Record<string, unknown> = { note, reset_strikes: reset };
    if (approve.kind !== "unrestrict") {
      if (mode === "existing" && approve.kind !== "new_business") body.business_id = Number(bizId);
      else Object.assign(body, nb);
    }
    try {
      await send(`/super/business/requests/${approve.id}/approve`, "POST", body);
      flash.ok("Approved. The user and their admin were notified.");
      setApprove(null); reload(); onChange();
    } catch (e) { setErr((e as Error).message); }
  }
  async function doReject() {
    if (!reject) return;
    try {
      await send(`/super/business/requests/${reject.id}/reject`, "POST", { note });
      flash.ok("Rejected. The user and their admin were notified.");
      setReject(null); reload(); onChange();
    } catch (e) { flash.fail(e); }
  }

  return (
    <Panel title="Permission requests" actions={<Tabs value={status} onChange={setStatus} tabs={[{ key: "pending", label: "Waiting" }, { key: "all", label: "All" }]} />}>
      <ErrorNote text={error} />
      {loading && !data ? <Loading /> : items.length === 0 ? <Empty text={status === "pending" ? "No requests waiting." : "No requests yet."} /> : (
        <div className="space-y-2">
          {items.map((r) => (
            <div key={r.id} className="rounded-xl border border-violet-400/25 bg-white/5 p-3 text-sm">
              <div className="flex flex-wrap items-start gap-2">
                <div className="min-w-0 flex-1">
                  <div className="font-semibold">{KIND[r.kind] ?? r.kind}{r.kind !== "unrestrict" && <> · <span className="text-amber-200">{r.requested_label}</span></>}
                    {r.requested_name && <span className="font-normal text-violet-200/80"> · {r.requested_name}</span>}
                    {r.platform && <span className="font-normal text-violet-200/80"> · {r.platform}</span>}</div>
                  <div className="text-xs text-violet-200/75">
                    {r.user_id ? <>User <b>{r.user_name}</b> (ID {r.user_id}{r.user_email ? `, ${r.user_email}` : ""}) · </> : null}
                    Admin <b>{r.admin_name}</b> (ID {r.admin_id}){r.business_name && <> · works for <b>{r.business_name}</b> ({r.business_label})</>}
                    {r.strikes != null && r.user_id && <> · attempts: {r.strikes}</>}
                  </div>
                  {r.reason && <p className="mt-1 text-xs text-violet-100/90">“{r.reason}”</p>}
                  {r.excerpt && <p className="mt-1 truncate text-[11px] text-violet-200/60">Blocked text: {r.excerpt}</p>}
                  <div className="mt-1 text-[11px] text-violet-200/55">{dateText(r.created_at, true)} ({timeAgo(r.created_at)})
                    {r.status !== "pending" && <> · {r.status} by {r.decided_by_name ?? "Super Admin"} {r.decided_at ? timeAgo(r.decided_at) : ""}{r.decision_note ? `: ${r.decision_note}` : ""}</>}</div>
                </div>
                {r.status === "pending" ? (
                  <div className="flex gap-1.5">
                    <button type="button" onClick={() => openApprove(r)} className="sf-btn flex items-center gap-1 px-3 py-1.5 text-xs"><CheckCircle2 className="h-3.5 w-3.5" /> Approve</button>
                    <button type="button" onClick={() => { setReject(r); setNote(""); }} className="sf-btn-ghost flex items-center gap-1 px-3 py-1.5 text-xs text-red-300"><X className="h-3.5 w-3.5" /> Reject</button>
                  </div>
                ) : <Badge tone={r.status === "approved" ? "green" : "red"}>{r.status === "approved" ? "Approved" : "Rejected"}</Badge>}
              </div>
            </div>
          ))}
        </div>
      )}

      <Modal open={!!approve} onClose={() => setApprove(null)} title="Approve request" wide footer={<>
        <button type="button" onClick={() => setApprove(null)} className="sf-btn-ghost px-4 py-2 text-sm">Cancel</button>
        <button type="button" onClick={doApprove} disabled={approve?.kind !== "unrestrict" && approve?.kind !== "new_business" && mode === "existing" ? !bizId : approve?.kind !== "unrestrict" && !typeOk(nb.business_type, nb.type_name)}
          className="sf-btn px-4 py-2 text-sm">Approve</button>
      </>}>
        {approve && (
          <div className="space-y-3 text-sm">
            <p className="text-violet-200/85">{KIND[approve.kind]}{approve.user_name ? ` for ${approve.user_name}` : ""} (admin {approve.admin_name}).</p>
            {approve.kind === "unrestrict" ? (
              <p className="rounded-lg bg-white/5 px-3 py-2 text-xs text-violet-200/80">Approving switches adding accounts and making posts on again for this user.</p>
            ) : (
              <>
                {approve.kind !== "new_business" && (
                  <div className="flex flex-wrap gap-3">
                    <label className="flex items-center gap-2"><input type="radio" checked={mode === "existing"} onChange={() => setMode("existing")} /> Give one of the admin&apos;s businesses</label>
                    <label className="flex items-center gap-2"><input type="radio" checked={mode === "new"} onChange={() => setMode("new")} /> Add a new business to the admin</label>
                  </div>
                )}
                {mode === "existing" && approve.kind !== "new_business" ? (
                  <Field label="Business">
                    <select value={bizId} onChange={(e) => setBizId(e.target.value)} className="sf-input h-10 w-full">
                      <option value="">Choose…</option>
                      {bizOf(approve).filter((b) => b.id !== approve.business_id).map((b) => <option key={b.id} value={b.id}>{b.name} ({b.label})</option>)}
                    </select>
                  </Field>
                ) : (
                  <div className="grid gap-3 sm:grid-cols-3">
                    <Field label="Business name"><input value={nb.name} onChange={(e) => setNb({ ...nb, name: e.target.value })} className="sf-input h-10 w-full" placeholder="Suresh Restaurant" /></Field>
                    <Field label="Business type"><BusinessTypeField type={nb.business_type} own={nb.type_name} onChange={(business_type, type_name) => setNb({ ...nb, business_type, type_name })} /></Field>
                    <Field label="Users allowed"><input type="number" min={0} value={nb.user_limit} onChange={(e) => setNb({ ...nb, user_limit: Number(e.target.value) })} className="sf-input h-10 w-full" /></Field>
                  </div>
                )}
                {approve.user_id && <p className="text-xs text-violet-200/70">The user keeps their own business and can also use this one.</p>}
              </>
            )}
            {approve.user_id && <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={reset} onChange={(e) => setReset(e.target.checked)} /> Reset this user&apos;s attempts to 0</label>}
            <Field label="Note to the user and admin (optional)"><input value={note} onChange={(e) => setNote(e.target.value)} className="sf-input h-10 w-full" placeholder="Approved with the Restaurant add-on" /></Field>
            {err && <p role="alert" className="rounded-lg bg-red-500/15 px-3 py-2 text-sm text-red-300">{err}</p>}
          </div>
        )}
      </Modal>
      <Modal open={!!reject} onClose={() => setReject(null)} title="Reject request" footer={<>
        <button type="button" onClick={() => setReject(null)} className="sf-btn-ghost px-4 py-2 text-sm">Cancel</button>
        <button type="button" onClick={doReject} className="sf-btn px-4 py-2 text-sm">Reject</button>
      </>}>
        <Field label="Reason (sent to the user and admin)"><input value={note} onChange={(e) => setNote(e.target.value)} className="sf-input h-10 w-full" placeholder="This business needs its own subscription." /></Field>
      </Modal>
      {flash.node}
    </Panel>
  );
}

// ---------------- Warnings ----------------
function Warnings({ onChange }: { onChange: () => void }) {
  const [days, setDays] = useState("30");
  const { data, error, loading, reload } = useApi<Ev[]>(`/super/business/events?days=${days}`, 20000);
  const flash = useFlash();
  const rows = data ?? [];
  return (
    <Panel title="Warnings: attempts to use another business" actions={<div className="flex items-center gap-2">
      <select value={days} onChange={(e) => setDays(e.target.value)} className="sf-input h-9"><option value="1">Today</option><option value="7">7 days</option><option value="30">30 days</option><option value="90">90 days</option></select>
      <button type="button" className="sf-btn-ghost px-3 py-1.5 text-xs" onClick={async () => {
        try { await send("/super/business/events/reviewed", "POST"); flash.ok("Marked as reviewed."); reload(); onChange(); } catch (e) { flash.fail(e); }
      }}>Mark all reviewed</button></div>}>
      <ErrorNote text={error} />
      {loading && !data ? <Loading /> : rows.length === 0 ? <Empty text="No warnings. Nobody tried to use another business." /> : (
        <div className="overflow-x-auto">
          <table className="sf-table w-full text-sm">
            <thead><tr className="text-left"><th className="px-3 py-2">When</th><th className="px-3 py-2">User</th><th className="px-3 py-2">Admin · business</th>
              <th className="px-3 py-2">What</th><th className="px-3 py-2">Tried</th><th className="px-3 py-2">Attempt</th><th className="px-3 py-2">Result</th></tr></thead>
            <tbody>
              {rows.map((e) => (
                <tr key={e.id} className={e.reviewed_at ? "opacity-70" : ""}>
                  <td className="whitespace-nowrap px-3 py-2">{dateText(e.created_at, true)}</td>
                  <td className="px-3 py-2">{e.user_name} <span className="text-xs text-violet-200/60">ID {e.user_id}</span></td>
                  <td className="px-3 py-2">{e.admin_name ?? "—"}<div className="text-xs text-violet-200/60">{e.business_name ?? "no business"}</div></td>
                  <td className="px-3 py-2">{EVENT[e.kind] ?? e.kind.replace(/_/g, " ")}{e.detail?.stage === "submit" && <div className="text-xs text-violet-200/60">before approval</div>}</td>
                  <td className="px-3 py-2">{e.detail?.detected_label ?? "—"}<div className="max-w-xs truncate text-xs text-violet-200/60">{e.detail?.why ?? e.detail?.platform ?? e.detail?.excerpt ?? ""}</div></td>
                  <td className="px-3 py-2">{e.strikes}</td>
                  <td className="px-3 py-2">{e.auto_restricted ? <Badge tone="red">Restricted automatically</Badge> : <Badge tone="amber">Blocked</Badge>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {flash.node}
    </Panel>
  );
}

// ---------------- Users & restrictions ----------------
function UsersTree({ start, onChange }: { start: string; onChange: () => void }) {
  const { data, error, loading, reload } = useApi<Tree>("/super/business/tree", 30000);
  const flash = useFlash();
  const [q, setQ] = useState("");
  const [only, setOnly] = useState(start);
  const [edit, setEdit] = useState<TUser | null>(null);
  const [ef, setEf] = useState({ name: "", email: "", phone: "" });
  const [del, setDel] = useState<TUser | null>(null);
  const t = data;
  const bizName = useMemo(() => Object.fromEntries((t?.businesses ?? []).map((b) => [b.id, b])), [t]);
  const users = (t?.users ?? []).filter((u) => {
    const hay = `${u.name} ${u.email} ${u.id}`.toLowerCase();
    if (q.trim() && !hay.includes(q.trim().toLowerCase())) return false;
    if (only === "restricted") return u.restrict_integrate || u.restrict_generate || u.restrict_publish || u.status !== "active";
    if (only === "attempts") return u.strikes > 0;
    return true;
  });
  async function act(u: TUser, body: Record<string, unknown>, ok: string) {
    try { await send(`/super/business/users/${u.id}`, "PATCH", body); flash.ok(ok); reload(); onChange(); } catch (e) { flash.fail(e); }
  }
  async function saveEdit() {
    if (!edit) return;
    try { await send(`/admin/users/${edit.id}`, "PATCH", ef); flash.ok(`Saved ${ef.name}.`); setEdit(null); reload(); } catch (e) { flash.fail(e); }
  }
  async function remove() {
    if (!del) return;
    try { await send(`/admin/users/${del.id}`, "DELETE"); flash.ok(`Deleted ${del.name}.`); setDel(null); reload(); onChange(); } catch (e) { flash.fail(e); }
  }

  const groups: { key: string; title: string; sub: string; users: TUser[] }[] = [];
  for (const a of t?.admins ?? []) {
    for (const b of (t?.businesses ?? []).filter((x) => x.admin_id === a.id)) {
      const us = users.filter((u) => u.business_id === b.id);
      groups.push({ key: `b${b.id}`, title: `${a.name} · ${b.name}`, sub: `${b.label} · ${b.users} of ${b.user_limit} users${b.status !== "active" ? " · SUSPENDED" : ""}`, users: us });
    }
    const none = users.filter((u) => u.admin_id === a.id && !u.business_id);
    if (none.length) groups.push({ key: `n${a.id}`, title: `${a.name} · no business yet`, sub: "These users can't post or connect accounts until they get a business", users: none });
  }
  const alone = users.filter((u) => !u.admin_id);
  if (alone.length) groups.push({ key: "alone", title: "Users without an admin", sub: "Give them to an admin on the Users page", users: alone });

  return (
    <Panel title="Users & restrictions" actions={<div className="flex flex-wrap items-center gap-2">
      <Tabs value={only} onChange={setOnly} tabs={[{ key: "all", label: "All" }, { key: "attempts", label: "With attempts" }, { key: "restricted", label: "Restricted" }]} />
      <div className="relative"><Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-violet-200/60" />
        <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search user…" className="sf-input h-9 w-56 pl-9" /></div></div>}>
      <ErrorNote text={error} />
      {loading && !data ? <Loading /> : groups.every((g) => g.users.length === 0) ? <Empty text="No users match." /> : (
        <div className="space-y-3">
          {groups.filter((g) => g.users.length > 0).map((g) => (
            <div key={g.key} className="rounded-xl border border-violet-400/25">
              <div className="flex flex-wrap items-center gap-2 border-b border-violet-400/20 bg-white/5 px-3 py-2">
                <Building2 className="h-4 w-4 text-purple-300" /><b>{g.title}</b><span className="text-xs text-violet-200/65">{g.sub}</span>
              </div>
              <div className="divide-y divide-violet-400/10">
                {g.users.map((u) => {
                  const own = t?.businesses.filter((b) => b.admin_id === u.admin_id) ?? [];
                  return (
                    <div key={u.id} className="flex flex-wrap items-center gap-x-4 gap-y-2 px-3 py-2 text-sm">
                      <div className="min-w-[14rem] flex-1">
                        <div className="font-semibold">{u.name} <span className="text-xs font-normal text-violet-200/55">ID {u.id}</span>
                          {u.status !== "active" && <span className="ml-1"><Badge tone="red">{u.status}</Badge></span>}
                          {u.strikes > 0 && <span className="ml-1"><Badge tone={u.strikes >= (t?.strike_limit ?? 3) ? "red" : "amber"}>{u.strikes} attempt{u.strikes === 1 ? "" : "s"}</Badge></span>}</div>
                        <div className="text-xs text-violet-200/65">{u.email} · {u.accounts} accounts · {u.posts} posts · active {u.last_active_at ? timeAgo(u.last_active_at) : "never"}</div>
                        {u.grants.length > 0 && <div className="mt-1 flex flex-wrap gap-1">{u.grants.map((gid) => (
                          <span key={gid} className="flex items-center gap-1 rounded bg-emerald-500/15 px-1.5 py-0.5 text-[11px] text-emerald-300">+ {bizName[gid]?.name ?? gid}
                            <button type="button" aria-label="Remove this extra business" onClick={async () => {
                              try { await send(`/super/business/users/${u.id}/grants/${gid}`, "DELETE"); flash.ok("Removed."); reload(); } catch (e) { flash.fail(e); }
                            }}><X className="h-3 w-3" /></button></span>))}</div>}
                      </div>
                      <div className="flex items-start gap-3 text-xs">
                        {([["restrict_integrate", "Add accounts", "Adding accounts"], ["restrict_generate", "Make posts", "Making posts"], ["restrict_publish", "Post", "Posting"]] as const).map(([key, lbl, what]) => (
                          <div key={key} className="flex w-[4.5rem] flex-col items-center gap-1">
                            <Toggle checked={!u[key]} onChange={(v) => act(u, { [key]: !v }, `${what} is ${v ? "on" : "off"}.`)} label={lbl} />
                            <span className="text-[10px] text-violet-200/70">{lbl}</span>
                          </div>
                        ))}
                      </div>
                      <div className="flex flex-wrap items-center gap-1.5 lg:w-[30rem] lg:justify-end">
                        {u.admin_id && (
                          <select aria-label={`Business of ${u.name}`} value={u.business_id ?? ""} onChange={(e) => act(u, { business_id: Number(e.target.value) || 0 }, "Business changed.")} className="sf-input h-8 text-xs">
                            <option value="">No business</option>
                            {own.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}
                          </select>
                        )}
                        {u.strikes > 0 && <button type="button" onClick={() => act(u, { reset_strikes: true }, "Attempts reset.")} className="sf-btn-ghost px-2 py-1 text-xs">Reset attempts</button>}
                        <button type="button" onClick={() => act(u, { status: u.status === "active" ? "suspended" : "active" }, u.status === "active" ? `${u.name} is suspended and can't sign in.` : `${u.name} is active again.`)}
                          className="sf-btn-ghost px-2 py-1 text-xs">{u.status === "active" ? "Suspend" : "Activate"}</button>
                        <button type="button" onClick={() => { setEdit(u); setEf({ name: u.name, email: u.email, phone: u.phone ?? "" }); }} className="sf-btn-ghost flex items-center gap-1 px-2 py-1 text-xs"><UserCog className="h-3.5 w-3.5" /> Edit</button>
                        <button type="button" aria-label={`Delete ${u.name}`} onClick={() => setDel(u)} className="rounded p-1 text-red-300 hover:bg-red-500/15"><Trash2 className="h-4 w-4" /></button>
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
          ))}
        </div>
      )}
      <Modal open={!!edit} onClose={() => setEdit(null)} title={`Edit ${edit?.name ?? ""}`} footer={<>
        <button type="button" onClick={() => setEdit(null)} className="sf-btn-ghost px-4 py-2 text-sm">Cancel</button>
        <button type="button" onClick={saveEdit} className="sf-btn px-4 py-2 text-sm">Save</button></>}>
        <div className="grid gap-3">
          <Field label="Name"><input value={ef.name} onChange={(e) => setEf({ ...ef, name: e.target.value })} className="sf-input h-10 w-full" /></Field>
          <Field label="Email"><input value={ef.email} onChange={(e) => setEf({ ...ef, email: e.target.value })} className="sf-input h-10 w-full" /></Field>
          <Field label="Phone"><input value={ef.phone} onChange={(e) => setEf({ ...ef, phone: e.target.value })} className="sf-input h-10 w-full" /></Field>
        </div>
      </Modal>
      <Modal open={!!del} onClose={() => setDel(null)} title={`Delete ${del?.name ?? ""}`} footer={<>
        <button type="button" onClick={() => setDel(null)} className="sf-btn-ghost px-4 py-2 text-sm">Cancel</button>
        <button type="button" onClick={remove} className="sf-btn px-4 py-2 text-sm">Delete for ever</button></>}>
        <p className="text-sm text-violet-200/85">This deletes <b>{del?.name}</b> with all their posts, connected accounts and tickets. It cannot be undone. To stop them for now, use Suspend instead.</p>
      </Modal>
      {flash.node}
    </Panel>
  );
}

// ---------------- Daily report ----------------
function DailyReport() {
  const [day, setDay] = useState("");
  const { data, error, loading, reload } = useApi<Report>(`/super/reports/daily${day ? `?day=${day}` : ""}`, 60000);
  const flash = useFlash();
  const [busy, setBusy] = useState(false);
  const d = data;
  const k = d?.kpi ?? {};
  return (
    <Panel title="Daily report" actions={<div className="flex flex-wrap items-center gap-2">
      <input type="date" value={day || d?.day || ""} onChange={(e) => setDay(e.target.value)} className="sf-input h-9" aria-label="Report day" />
      <a href={`/api/super/reports/daily.xlsx${d?.day ? `?day=${d.day}` : ""}`} className="sf-btn flex items-center gap-1.5 px-3 py-1.5 text-xs"><Download className="h-3.5 w-3.5" /> Download Excel</a>
      <button type="button" disabled={busy} className="sf-btn-ghost flex items-center gap-1.5 px-3 py-1.5 text-xs" onClick={async () => {
        setBusy(true);
        try { await send(`/super/reports/daily/email${d?.day ? `?day=${d.day}` : ""}`, "POST"); flash.ok("The report was emailed to the Super Admin."); reload(); }
        catch (e) { flash.fail(e); } finally { setBusy(false); }
      }}><Mail className="h-3.5 w-3.5" /> Email now</button></div>}>
      <ErrorNote text={error} />
      {loading && !d ? <Loading /> : d && (
        <div className="space-y-3">
          <p className="text-xs text-violet-200/70">The Excel file starts with the Daily Report (one row for each post) and has a sheet each for: Summary, Admin Summary, Businesses, User Activity, Content Activity, Integration Activity,
            Publishing Activity, Warnings, Requests, Support and All Actions. {Number(d.email.hour) < 0 ? "The automatic daily email is switched off (REPORT_EMAIL_HOUR)." : <>Yesterday&apos;s report is emailed to every Super Admin each morning at {d.email.hour}:00
            {d.email.sent_at ? ` (sent today ${timeAgo(d.email.sent_at)} to ${d.email.to.join(", ")})` : " once email (SMTP) is set up in System Settings"}.</>}</p>
          <div className="grid grid-cols-2 gap-2 md:grid-cols-4 xl:grid-cols-6">
            {([["Admins", k.admins], ["Businesses", k.businesses], ["Users", k.users], ["Active users", k.active_users], ["Posts made", k.posts],
              ["Posted", k.published], ["Failed posts", k.failed], ["Warnings", k.warnings], ["Requests", k.requests], ["Support", k.support],
              ["All actions", k.actions]] as [string, number][]).map(([l, v]) => (
              <div key={l} className="rounded-xl border border-violet-400/25 bg-white/5 px-3 py-2"><div className="text-xl font-bold">{v ?? 0}</div><div className="text-xs text-violet-200/70">{l}</div></div>
            ))}
          </div>
          <div className="grid gap-3 lg:grid-cols-2">
            <div className="overflow-x-auto rounded-xl border border-violet-400/25">
              <table className="sf-table w-full text-sm"><thead><tr className="text-left"><th className="px-3 py-2">Admin</th><th className="px-3 py-2">Businesses</th><th className="px-3 py-2">Users</th><th className="px-3 py-2">Actions</th><th className="px-3 py-2">Warnings</th></tr></thead>
                <tbody>{d.admins.map((a) => (<tr key={a.id}><td className="px-3 py-2">{a.name} <span className="text-xs text-violet-200/55">ID {a.id}</span></td>
                  <td className="px-3 py-2 text-xs">{a.businesses}</td><td className="px-3 py-2">{a.users}</td><td className="px-3 py-2">{a.actions}</td>
                  <td className={`px-3 py-2 ${a.warnings ? "text-red-300" : ""}`}>{a.warnings}</td></tr>))}</tbody></table>
            </div>
            <div className="overflow-x-auto rounded-xl border border-violet-400/25">
              <table className="sf-table w-full text-sm"><thead><tr className="text-left"><th className="px-3 py-2">Most active users</th><th className="px-3 py-2">Business</th><th className="px-3 py-2">Actions</th><th className="px-3 py-2">Posts</th><th className="px-3 py-2">Warnings</th></tr></thead>
                <tbody>{d.top_users.length === 0 ? <tr><td colSpan={5} className="px-3 py-4 text-center text-violet-200/60">No user activity on this day.</td></tr> :
                  d.top_users.map((u) => (<tr key={u.id}><td className="px-3 py-2">{u.name}<div className="text-xs text-violet-200/55">{u.admin}</div></td>
                    <td className="px-3 py-2 text-xs">{u.business ?? "—"}</td><td className="px-3 py-2">{u.actions}</td><td className="px-3 py-2">{u.posts}</td>
                    <td className={`px-3 py-2 ${u.warnings ? "text-red-300" : ""}`}>{u.warnings}</td></tr>))}</tbody></table>
            </div>
          </div>
        </div>
      )}
      {flash.node}
    </Panel>
  );
}
