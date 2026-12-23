"use client";
import Link from "next/link";
import { BadgeIndianRupee, Clock, KeyRound, UserCheck, UserCog, Users } from "lucide-react";
import { Avatar, Badge, BarList, Bars, Empty, ErrorNote, Loading, PAP, Panel, dateText, money, num, useApi } from "@/components/admin/kit";
import { timeAgo } from "@/lib/format";
 
type Overview = {
  kpi: { admins: number; active: number; inactive: number; superadmins: number; new_month: number; users: number;
         users_active: number; users_new_month: number; users_with_admin: number;
         pending: number; open_tabs: number; revenue_month: number; revenue_total: number };
  revenue: { month: string; amount: number; grants: number }[];
  by_tab: { tab: string; label: string; admins: number }[];
  recent: { id: number; action: string; labels: string; amount: number; valid_until: string | null; created_at: string; name: string; company: string; by_name: string | null }[];
  requests: { id: number; labels: string; message: string; created_at: string; admin_id: number; name: string; company: string }[];
  top: { id: number; name: string; company: string; email: string; is_active: boolean; tabs: number; paid: number }[];
};
 
const monthLabel = (m: string) => new Date(m + "-01T00:00:00").toLocaleDateString("en-IN", { month: "short", year: "2-digit" });
 
export default function SuperDashboard() {
  const { data: d, error, loading } = useApi<Overview>("/super/overview", 30000);
  if (loading && !d) return <Loading />;
  if (!d) return <div className="p-4"><ErrorNote text={error || "Could not load the dashboard."} /></div>;
  const k = d.kpi;
  const cards = [
    { href: "/super/admins", label: "Client Admins", value: num(k.admins), note: `${num(k.new_month)} new this month`, Icon: UserCog, cls: "sf-kpi sf-kpi-navy from-blue-600/40 to-blue-950/40 border-blue-400/60" },
    { href: "/super/admins", label: "Active Admins", value: num(k.active), note: `${num(k.inactive)} switched off`, Icon: UserCheck, cls: "sf-kpi sf-kpi-teal from-purple-600/45 to-purple-950/40 border-purple-400/60" },
    { href: "/super/permissions?status=pending", label: "Pending Requests", value: num(k.pending), note: "Tabs admins asked for", Icon: Clock, cls: "sf-kpi sf-kpi-gold from-fuchsia-600/40 to-fuchsia-950/40 border-fuchsia-400/60" },
    { href: "/super/permissions", label: "Revenue This Month", value: money(k.revenue_month), note: `${money(k.revenue_total)} in total`, Icon: BadgeIndianRupee, cls: "sf-kpi sf-kpi-green from-emerald-600/35 to-emerald-950/40 border-emerald-400/60" },
    { href: "/super/users", label: "Users", value: num(k.users), note: `${num(k.users_active ?? 0)} active · ${num(k.users_with_admin ?? 0)} linked to an admin`, Icon: Users, cls: "sf-kpi sf-kpi-blue from-sky-600/40 to-sky-950/40 border-sky-400/60" },
  ];
 
  return (
    <div className="space-y-3 pb-4">
      <div className="sf-panel flex flex-wrap items-center justify-between gap-3 px-5 py-3">
        <div>
          <h1 className="text-2xl font-bold leading-tight">Super Admin Dashboard</h1>
          <p className="text-sm text-violet-200/70">How many users and admins use PAPACADEMY Social Media, the tabs clients pay for, and the requests waiting for you.</p>
        </div>
        <div className="flex gap-2">
          <a href="/api/admin/exports/posts.xlsx" className="sf-btn-ghost px-4 py-2.5 text-sm">Yesterday&apos;s Excel</a>
          <a href="/api/admin/exports/users.xlsx" className="sf-btn-ghost px-4 py-2.5 text-sm">Users Excel</a>
          <Link href="/super/admins?new=1" className="sf-btn-ghost px-4 py-2.5 text-sm">+ Create Admin</Link>
          <Link href="/super/permissions" className="sf-btn flex items-center gap-2 px-4 py-2.5 text-sm"><KeyRound className="h-4 w-4" /> Permissions</Link>
        </div>
      </div>
 
      <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-5">
        {cards.map((c) => (
          <Link key={c.label} href={c.href} className={`block rounded-2xl border bg-gradient-to-br p-4 transition hover:brightness-110 ${c.cls}`}>
            <div className="flex items-center gap-3">
              <c.Icon className="h-9 w-9 shrink-0" />
              <div>
                <div className="text-sm text-white/85">{c.label}</div>
                <div className="text-2xl font-bold leading-tight">{c.value}</div>
              </div>
            </div>
            <div className="mt-3 text-xs text-white/70">{c.note}</div>
          </Link>
        ))}
      </div>
 
      <div className="grid gap-3 xl:grid-cols-[1.4fr_1fr]">
        <Panel title="Revenue from tab permissions (last 6 months)">
          <Bars labels={d.revenue.map((r) => monthLabel(r.month))} series={[{ label: "Revenue (₹)", color: PAP.teal, data: d.revenue.map((r) => r.amount) }]} format={(n) => money(n)} />
        </Panel>
        <Panel title="Pending requests" actions={<Link href="/super/permissions?status=pending" className="text-sm text-cyan-300 hover:underline">Open all</Link>}>
          {d.requests.length === 0 ? <Empty text="No admin is waiting for a tab." /> : (
            <ul className="space-y-2">
              {d.requests.map((r) => (
                <li key={r.id}>
                  <Link href={`/super/permissions?admin=${r.admin_id}`} className="flex items-start gap-3 rounded-xl border border-violet-400/25 bg-white/5 p-3 hover:border-violet-400/60">
                    <Avatar name={r.name} />
                    <span className="min-w-0 flex-1">
                      <span className="block text-sm font-semibold">{r.name}{r.company ? ` · ${r.company}` : ""}</span>
                      <span className="block text-xs text-violet-200/75">Asked for: {r.labels}</span>
                      {r.message && <span className="mt-0.5 line-clamp-2 block text-xs text-violet-200/60">“{r.message}”</span>}
                    </span>
                    <span className="shrink-0 text-xs text-violet-200/60">{timeAgo(r.created_at)}</span>
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </Panel>
      </div>
 
      <div className="grid gap-3 xl:grid-cols-3">
        <Panel title="Tabs turned on (number of admins)">
          <BarList items={d.by_tab.map((t) => ({ label: t.label, value: t.admins }))} />
        </Panel>
        <Panel title="Top clients">
          {d.top.length === 0 ? <Empty text="No client admins yet. Create one in Admins." /> : (
            <ul className="space-y-2">
              {d.top.map((a) => (
                <li key={a.id}>
                  <Link href={`/super/permissions?admin=${a.id}`} className="flex items-center gap-3 rounded-lg px-2 py-1.5 hover:bg-white/5">
                    <Avatar name={a.name} size={32} />
                    <span className="min-w-0 flex-1">
                      <span className="block truncate text-sm font-semibold">{a.name}</span>
                      <span className="block truncate text-xs text-violet-200/65">{a.company || a.email}</span>
                    </span>
                    <span className="text-right text-xs">
                      <span className="block font-semibold">{money(a.paid)}</span>
                      <span className="text-violet-200/65">{a.tabs} tabs</span>
                    </span>
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </Panel>
        <Panel title="Recent permission changes">
          {d.recent.length === 0 ? <Empty text="No changes yet." /> : (
            <ul className="space-y-2.5">
              {d.recent.map((g) => (
                <li key={g.id} className="text-sm">
                  <div className="flex items-center justify-between gap-2">
                    <span className="truncate font-semibold">{g.name}</span>
                    {g.action === "grant" ? <Badge tone="green">Turned on</Badge> : <Badge tone="red">Turned off</Badge>}
                  </div>
                  <div className="text-xs text-violet-200/70">{g.labels}</div>
                  <div className="text-xs text-violet-200/55">
                    {g.action === "grant" && `${money(g.amount)} · `}{g.valid_until ? `until ${dateText(g.valid_until)} · ` : ""}{timeAgo(g.created_at)}
                  </div>
                </li>
              ))}
            </ul>
          )}
        </Panel>
      </div>
    </div>
  );
}
 