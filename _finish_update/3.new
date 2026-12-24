"use client";
// Integrations Management (design image 10). Social accounts come from platform_connections; server services from .env.
import { useEffect, useState } from "react";
import { Activity, CheckCircle2, Clock, Link2, PlugZap, RefreshCcw, Search, Trash2, Unplug } from "lucide-react";
import {
  Badge, Donut, Empty, ErrorNote, Kpi, Legend, Loading, PAP, PLATFORM_LABEL, PageHeader, Pager, Panel, StatusBadge, Tabs,
  compact, dateText, num, send, title, useApi, useFlash,
} from "@/components/admin/kit";
import { BrandLogo } from "@/components/BrandLogo";
import { timeAgo } from "@/lib/format";
 
type Social = { key: string; accounts: number; live: number; users: number; last_connected: string | null; posts_30d: number; failed_30d: number; last_post: string | null; oauth_ready: boolean; status: string };
type Server = { key: string; name: string; category: string; status: string; description: string; env: string[]; key_label?: string };
type Conn = { id: number; platform: string; account_name: string; mode: string; connected_at: string; expires_at: string | null; user_id: number; user_name: string; business: string | null };
type Data = {
  social: Social[]; server: Server[]; categories: Record<string, number>;
  kpi: { total: number; connected: number; pending: number; disconnected: number; syncs: number; syncs_delta: number | null; last_sync: string | null; media_30d: number; api_30d: number };
  logs: { id: number; action: string; created_at: string; status: string; actor: string | null; detail: Record<string, unknown> | null }[];
  connections: { items: Conn[]; total: number; page: number; per_page: number };
  env: { public_base_url: boolean; token_key: boolean; publish_mode: string };
};
const CAT_LABEL: Record<string, string> = { social: "Social Media", ai: "AI Services", storage: "Storage", automation: "Automation" };
 
export default function IntegrationsPage() {
  const flash = useFlash();
  const [cat, setCat] = useState("all");
  const [q, setQ] = useState(""); const [query, setQuery] = useState(""); const [page, setPage] = useState(1);
  useEffect(() => { const t = setTimeout(() => { setQuery(q.trim()); setPage(1); }, 350); return () => clearTimeout(t); }, [q]);
  const { data: d, error, reload } = useApi<Data>(`/admin/integrations?${new URLSearchParams({ q: query, page: String(page), per_page: "8" })}`);
 
  async function remove(c: Conn) {
    if (!window.confirm(`Disconnect ${c.account_name} (${PLATFORM_LABEL[c.platform] ?? c.platform}) for ${c.user_name}? They will be told.`)) return;
    try { await send(`/admin/integrations/connections/${c.id}`, "DELETE"); await reload(); flash.ok("Account disconnected."); } catch (e) { flash.fail(e); }
  }
  if (!d) return <>{error ? <ErrorNote text={error} /> : <Loading />}</>;
 
  const cards = [
    ...d.social.map((s) => ({ key: s.key, cat: "social", name: PLATFORM_LABEL[s.key] ?? s.key, status: s.status, brand: s.key,
      line: s.accounts ? `${num(s.accounts)} account${s.accounts === 1 ? "" : "s"} · ${num(s.users)} user${s.users === 1 ? "" : "s"}` : s.oauth_ready ? "Sign-in keys ready, no account yet" : "App keys not in .env",
      foot: s.last_post ? `Last post ${timeAgo(s.last_post)}` : s.last_connected ? `Connected ${timeAgo(s.last_connected)}` : "", posts: s.posts_30d, failed: s.failed_30d })),
    ...d.server.map((s) => ({ key: s.key, cat: s.category, name: s.name, status: s.status, brand: "", line: s.description,
      foot: s.env.length ? `.env: ${s.env.join(", ")}` : "", posts: null as number | null, failed: null as number | null })),
  ].filter((c) => cat === "all" || c.cat === cat);
  const health = [
    { label: "Connected", value: d.kpi.connected, color: PAP.green },
    { label: "Ready to connect", value: d.kpi.pending, color: PAP.amber },
    { label: "Not set up", value: d.kpi.disconnected, color: PAP.muted },
  ];
 
  return (
    <div className="space-y-4 pb-4">
      {flash.node}
      <PageHeader title="Integrations Management" subtitle="Social platforms, AI services, storage and automation used by the platform."
        actions={<button type="button" onClick={reload} className="sf-btn-ghost inline-flex h-10 items-center gap-2 px-3 text-sm"><RefreshCcw className="h-4 w-4" /> Refresh</button>} />
      <ErrorNote text={error} />
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-5">
        <Kpi icon={PlugZap} label="Total Integrations" value={num(d.kpi.total)} sub={<span className="text-xs text-violet-200/65">{Object.entries(d.categories).map(([k, v]) => `${v} ${CAT_LABEL[k] ?? k}`).join(" · ")}</span>} />
        <Kpi icon={CheckCircle2} label="Connected" value={num(d.kpi.connected)} color={PAP.green} sub={<span className="text-xs text-violet-200/65">{d.kpi.total ? Math.round((d.kpi.connected / d.kpi.total) * 100) : 0}% of all</span>} />
        <Kpi icon={Unplug} label="Not Connected" value={num(d.kpi.disconnected + d.kpi.pending)} color={PAP.red} sub={<span className="text-xs text-violet-200/65">{num(d.kpi.pending)} ready, {num(d.kpi.disconnected)} need keys</span>} />
        <Kpi icon={RefreshCcw} label="Publishes (30 days)" href="/admin/moderation" value={num(d.kpi.syncs)} delta={d.kpi.syncs_delta} color={PAP.blue} />
        <Kpi icon={Clock} label="Last Publish" value={d.kpi.last_sync ? timeAgo(d.kpi.last_sync) : "—"} color={PAP.gold}
          sub={<span className="text-xs text-violet-200/65">{compact(d.kpi.media_30d)} media · {compact(d.kpi.api_30d)} API calls (30d)</span>} />
      </div>
 
      <div className="grid gap-4 2xl:grid-cols-[1fr_330px]">
        <Panel className="min-w-0">
          <Tabs value={cat} onChange={setCat} tabs={[{ key: "all", label: "All" }, ...Object.keys(CAT_LABEL).map((k) => ({ key: k, label: CAT_LABEL[k]!, count: d.categories[k] }))]} />
          <div className="mt-4 grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
            {cards.map((c) => (
              <div key={`${c.cat}-${c.key}`} className="flex flex-col gap-2 rounded-xl border border-violet-400/20 bg-white/5 p-4">
                <div className="flex items-center gap-3">
                  {c.brand ? <BrandLogo brand={c.brand} size={36} /> : <span className="grid h-9 w-9 place-items-center rounded-xl bg-purple-500/15 text-purple-300"><Link2 className="h-5 w-5" /></span>}
                  <div className="min-w-0 flex-1"><div className="truncate font-semibold">{c.name}</div><div className="text-xs text-violet-200/60">{CAT_LABEL[c.cat] ?? title(c.cat)}</div></div>
                  <StatusBadge status={c.status === "ready" ? "pending" : c.status === "not_set_up" || c.status === "planned" ? "not_connected" : c.status} />
                </div>
                <p className="text-sm text-violet-100/85">{c.line}</p>
                {c.posts != null && <p className="text-xs text-violet-200/70">30 days: {num(c.posts)} posted{c.failed ? `, ${num(c.failed)} failed` : ""}</p>}
                {c.foot && <p className="mt-auto truncate text-[11px] text-violet-200/55" title={c.foot}>{c.foot}</p>}
              </div>
            ))}
          </div>
        </Panel>
        <div className="space-y-4">
          <Panel title="Integration Health"><div className="flex items-center gap-3"><Donut items={health} size={120} sub="Total" /><Legend items={health} /></div></Panel>
          <Panel title="Publishing setup">
            <ul className="space-y-2 text-sm">
              <li className="flex justify-between"><span>Publish mode</span><Badge tone={d.env.publish_mode === "live" ? "green" : "amber"}>{d.env.publish_mode === "live" ? "Live" : "Dry run (test)"}</Badge></li>
              <li className="flex justify-between"><span>Public media URL</span><Badge tone={d.env.public_base_url ? "green" : "slate"}>{d.env.public_base_url ? "Set" : "Not set"}</Badge></li>
              <li className="flex justify-between"><span>Token encryption key</span><Badge tone={d.env.token_key ? "green" : "red"}>{d.env.token_key ? "Set" : "Missing"}</Badge></li>
            </ul>
          </Panel>
          <Panel title={<span className="flex items-center gap-2"><Activity className="h-4 w-4" /> Recent activity</span>}>
            {d.logs.length === 0 ? <Empty text="No connection activity yet." /> : (
              <ul className="space-y-2 text-sm">{d.logs.map((l) => (
                <li key={l.id} className="flex justify-between gap-2"><span className="truncate">{l.actor ?? "System"} · {title(l.action)}</span><span className="shrink-0 text-xs text-violet-200/60">{timeAgo(l.created_at)}</span></li>
              ))}</ul>
            )}
          </Panel>
        </div>
      </div>
 
      <Panel pad={false} title="Connected Accounts">
        <div className="px-4 pb-3"><div className="relative max-w-sm"><Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-violet-200/60" />
          <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search user, account or platform" className="sf-input pl-9" /></div></div>
        <div className="overflow-x-auto">
          <table className="sf-table w-full">
            <thead><tr><th>Platform</th><th>Account</th><th>User</th><th>Business</th><th>Mode</th><th>Connected</th><th>Token expires</th><th className="text-right">Actions</th></tr></thead>
            <tbody>{d.connections.items.map((c) => (
              <tr key={c.id}>
                <td><span className="flex items-center gap-2"><BrandLogo brand={c.platform} size={22} />{PLATFORM_LABEL[c.platform] ?? c.platform}</span></td>
                <td>{c.account_name}</td><td>{c.user_name}</td><td>{c.business ?? "—"}</td>
                <td><Badge tone={c.mode === "live" ? "green" : "amber"}>{c.mode === "live" ? "Live" : "Test"}</Badge></td>
                <td className="whitespace-nowrap">{dateText(c.connected_at)}</td><td className="whitespace-nowrap">{dateText(c.expires_at)}</td>
                <td className="text-right"><button type="button" onClick={() => remove(c)} className="inline-flex items-center gap-1 rounded-lg border border-red-400/30 px-2 py-1 text-xs text-red-200 hover:bg-red-500/10"><Trash2 className="h-3.5 w-3.5" /> Disconnect</button></td>
              </tr>
            ))}</tbody>
          </table>
          {d.connections.items.length === 0 && <Empty text="No user has connected a social account yet." />}
        </div>
        <div className="px-4 pb-4"><Pager page={page} perPage={d.connections.per_page} total={d.connections.total} onPage={setPage} /></div>
      </Panel>
    </div>
  );
}
 