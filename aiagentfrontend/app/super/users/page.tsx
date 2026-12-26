"use client";
// Super Admin > Users: everyone using the app, and which admin each user belongs to.
// The Super Admin can give a user to an admin, or move them to another admin. Admins create and edit their users
// in the Admin Portal (User Management); the Super Admin can open that page too.
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { Link2, Search, ShieldCheck, UserCheck, UserCog, Users } from "lucide-react";
import {
  Avatar, Badge, Empty, ErrorNote, Field, Loading, Modal, Panel, StatusBadge, Tabs, dateText, num, send, useApi, useFlash,
} from "@/components/admin/kit";
import { timeAgo } from "@/lib/format";
import { useQueryParam } from "@/lib/useQueryParam";

type Row = {
  id: number; name: string; email: string; phone: string | null; plan: string; state: string; google: boolean; posts: number;
  created_at: string; last_active_at: string | null;
  admin: { id: number; name: string; email: string; company: string; is_active: boolean } | null;
};
type AdminOpt = { id: number; name: string; business_type: string | null; is_active: boolean };
type Res = {
  items: Row[];
  kpi: { total: number; active: number; pending: number; off: number; google: number; with_admin: number; admins: number; active_admins: number };
};

// Plain HTML elements under other names (same result in the browser).
const Tbl = "table" as const;
const SearchBox = "input" as const;

export default function SuperUsers() {
  const router = useRouter();
  const flash = useFlash();
  const [q, setQ] = useState("");
  const [status, setStatus] = useState("all");
  const askedAdmin = useQueryParam("admin") ?? "";     // Admins > users count opens this page for one admin
  const [adminState, setAdmin] = useState<string | null>(null);
  const adminF = adminState ?? askedAdmin;
  const { data, error, loading, reload } = useApi<Res>(
    `/super/users?q=${encodeURIComponent(q.trim())}&status=${status === "all" ? "" : status}${adminF !== "" ? `&admin_id=${adminF}` : ""}`, 30000);
  const admins = useApi<AdminOpt[]>("/super/admins", 0);
  const [moving, setMoving] = useState<Row | null>(null);
  const [target, setTarget] = useState("");

  async function move() {
    if (!moving) return;
    try {
      await send(`/super/users/${moving.id}`, "PATCH", { admin_id: target ? Number(target) : 0 });
      const to = admins.data?.find((a) => String(a.id) === target);
      flash.ok(to ? `${moving.name} now belongs to ${to.name}.` : `${moving.name} has no admin now.`);
      setMoving(null);
      reload();
    } catch (e) { flash.fail(e); }
  }
  const k = data?.kpi;
  const rows = data?.items ?? [];

  const cards = k ? [
    { label: "Total Users", open: () => setStatus("all"), value: num(k.total), note: `${num(k.google)} signed up with Google`, Icon: Users, cls: "sf-kpi sf-kpi-blue from-sky-600/40 to-sky-950/40 border-sky-400/60" },
    { label: "Active Users", open: () => setStatus("active"), value: num(k.active), note: `${num(k.pending)} waiting · ${num(k.off)} switched off`, Icon: UserCheck, cls: "sf-kpi sf-kpi-teal from-purple-600/45 to-purple-950/40 border-purple-400/60" },
    { label: "Client Admins", open: () => router.push("/super/admins"), value: num(k.admins), note: `${num(k.active_admins)} active`, Icon: UserCog, cls: "sf-kpi sf-kpi-navy from-blue-600/40 to-blue-950/40 border-blue-400/60" },
    { label: "Users with an Admin", open: () => { setStatus("all"); setAdmin(""); }, value: num(k.with_admin), note: `${num(k.total - k.with_admin)} without an admin`, Icon: Link2, cls: "sf-kpi sf-kpi-green from-emerald-600/35 to-emerald-950/40 border-emerald-400/60" },
  ] : [];

  return (
    <div className="space-y-3 pb-4">
      <div className="sf-panel flex flex-wrap items-center justify-between gap-3 px-5 py-3">
        <div>
          <h1 className="text-2xl font-bold leading-tight">Users</h1>
          <p className="text-sm text-violet-200/70">Everyone using PAPACADEMY Social Media and the admin each user belongs to. Move a user to another admin here.</p>
        </div>
        <div className="flex gap-2">
          <Link href="/admin/users" className="sf-btn-ghost px-4 py-2.5 text-sm">Create / edit users</Link>
          <button type="button" onClick={() => router.push("/super/admins?new=1")} className="sf-btn px-4 py-2.5 text-sm">+ Create Admin</button>
        </div>
      </div>

      {k && (
        <div className="grid grid-cols-2 gap-3 xl:grid-cols-4">
          {cards.map((c) => (
            <button key={c.label} type="button" onClick={c.open} className={`rounded-2xl text-left transition hover:brightness-110 border bg-gradient-to-br p-4 ${c.cls}`}>
              <div className="flex items-center gap-3">
                <c.Icon className="h-9 w-9 shrink-0" />
                <div>
                  <div className="text-sm text-white/85">{c.label}</div>
                  <div className="text-2xl font-bold leading-tight">{c.value}</div>
                </div>
              </div>
              <div className="mt-3 text-xs text-white/70">{c.note}</div>
            </button>
          ))}
        </div>
      )}

      <Panel>
        <div className="mb-3 flex flex-wrap items-center gap-3">
          <Tabs value={status} onChange={setStatus} tabs={[
            { key: "all", label: "All", count: k?.total }, { key: "active", label: "Active" },
            { key: "pending", label: "Waiting approval" }, { key: "suspended", label: "Suspended" },
          ]} />
          <select aria-label="Admin" value={adminF} onChange={(e) => setAdmin(e.target.value)} className="sf-input ml-auto h-10 w-auto">
            <option value="">All admins</option><option value="0">No admin (self sign-up)</option>
            {admins.data?.map((a) => <option key={a.id} value={a.id}>{a.name} (ID {a.id})</option>)}
          </select>
          <div className="relative min-w-[220px]">
            <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-violet-200/60" />
            <SearchBox value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search name, email, phone or User ID…" className="sf-input h-10 w-full pl-9" />
          </div>
        </div>
        <ErrorNote text={error} />
        {loading && !data ? <Loading /> : rows.length === 0 ? <Empty text="No users match." /> : (
          <div className="overflow-x-auto">
            <Tbl className="sf-table w-full text-sm">
              <thead>
                <tr className="text-left">
                  <th className="px-3 py-2">User</th><th className="px-3 py-2">Status</th><th className="px-3 py-2">Plan</th>
                  <th className="px-3 py-2">Joined</th><th className="px-3 py-2">Last active</th>
                  <th className="px-3 py-2">Posts</th><th className="px-3 py-2">Admin</th><th className="px-3 py-2 text-right">Action</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((u) => (
                  <tr key={u.id}>
                    <td className="px-3 py-2.5">
                      <div className="flex items-center gap-3">
                        <Avatar name={u.name} size={34} />
                        <div className="min-w-0">
                          <div className="font-semibold">{u.name} <span className="text-xs font-normal text-violet-200/50">#{u.id}</span></div>
                          <div className="truncate text-xs text-violet-200/65">{u.email}{u.phone ? ` · ${u.phone}` : ""}{u.google ? " · Google" : ""}</div>
                        </div>
                      </div>
                    </td>
                    <td className="px-3 py-2.5"><StatusBadge status={u.state} /></td>
                    <td className="px-3 py-2.5">{u.plan}</td>
                    <td className="px-3 py-2.5 whitespace-nowrap">{dateText(u.created_at)}</td>
                    <td className="px-3 py-2.5 whitespace-nowrap">{u.last_active_at ? timeAgo(u.last_active_at) : "Never"}</td>
                    <td className="px-3 py-2.5">{num(u.posts)}</td>
                    <td className="px-3 py-2.5">
                      {u.admin ? (
                        <div>
                          <div className="flex items-center gap-1.5 font-medium"><ShieldCheck className="h-4 w-4 text-emerald-300" /> {u.admin.name}
                            {!u.admin.is_active && <Badge tone="slate">Switched off</Badge>}</div>
                          <div className="text-xs text-violet-200/65">{u.admin.email}{u.admin.company ? ` · ${u.admin.company}` : ""}</div>
                        </div>
                      ) : <span className="text-violet-200/50">No admin (signed up alone)</span>}
                    </td>
                    <td className="px-3 py-2.5 text-right">
                      <button type="button" onClick={() => { setMoving(u); setTarget(u.admin ? String(u.admin.id) : ""); }}
                        className={`${u.admin ? "sf-btn-ghost" : "sf-btn"} px-2.5 py-1.5 text-xs`}>{u.admin ? "Move to admin" : "Give to an admin"}</button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </Tbl>
          </div>
        )}
      </Panel>

      <Modal open={!!moving} onClose={() => setMoving(null)} title={`Which admin does ${moving?.name ?? ""} belong to?`}
        footer={<>
          <button type="button" onClick={() => setMoving(null)} className="sf-btn-ghost px-4 py-2 text-sm">Cancel</button>
          <button type="button" onClick={move} className="sf-btn px-4 py-2 text-sm">Save</button>
        </>}>
        <Field label="Admin" hint="The user keeps their account, posts and connected accounts. Only the admin who manages them changes.">
          <select value={target} onChange={(e) => setTarget(e.target.value)} className="sf-input h-10 w-full">
            <option value="">No admin</option>
            {admins.data?.map((a) => <option key={a.id} value={a.id}>{a.name} (ID {a.id}){a.business_type ? ` · ${a.business_type}` : ""}{a.is_active ? "" : " · switched off"}</option>)}
          </select>
        </Field>
      </Modal>
      {flash.node}
    </div>
  );
}
