
"use client";
import { useCallback, useEffect, useMemo, useState } from "react";
import { createPortal } from "react-dom";
import {
  Box, Brain, Building2, CircleCheck, CircleX, Clock, Cloud, Cpu, Database, Film, HardDrive, KeyRound, Layers, Link2,
  Lock, Pencil, Plus, Search, Send, Settings, Share2, ShieldCheck, Sparkles, Star, Trash2, X, Zap, type LucideIcon,
} from "lucide-react";
import { BrandLogo } from "@/components/BrandLogo";
import { api, showBusinessBlock } from "@/lib/api";

type Item = {
  key: string; name: string; category: string; status: "connected" | "not_connected" | "planned";
  description: string; env: string[]; key_label?: string | null;
};
type Conn = {
  id: number; platform: string; account_name: string; mode: "test" | "live"; connected_at: string;
  brand_id: number | null; brand_name: string | null; locked?: boolean;
};
type Biz = { id: number; name: string; category: string; keywords: string; is_default: boolean; accounts: number; business_id?: number | null };
// A user under an admin: the businesses are set by the Super Admin and cannot be changed here
type Managed = {
  admin_name: string | null; restrict_integrate: boolean; strikes: number; strike_limit: number;
  primary: { id: number; name: string; label: string } | null;
  active: { id: number; name: string; type: string; label: string }[];
  types: { key: string; label: string }[];
};
type Cat = { key: string; label: string };
type BizForm = { id: number | null; name: string; category: string; keywords: string; is_default: boolean };
type Act = { tool_name: string; status: string; created_at: string; title: string };

const CATS: { key: string; label: string; Icon: LucideIcon }[] = [
  { key: "all", label: "All Integrations", Icon: Link2 },
  { key: "social", label: "Social Media", Icon: Share2 },
  { key: "ai", label: "AI Models", Icon: Brain },
  { key: "storage", label: "Storage", Icon: Cloud },
  { key: "automation", label: "Automation", Icon: Zap },
];
const BRAND = new Set(["instagram", "facebook", "youtube", "linkedin", "x", "tiktok"]);
const PNAME: Record<string, string> = { instagram: "Instagram", facebook: "Facebook", youtube: "YouTube", linkedin: "LinkedIn", x: "X (Twitter)" };
const META = new Set(["facebook", "instagram"]);
const field = "h-10 w-full rounded-lg border border-violet-400/40 bg-[#0e1f3d] px-3 text-sm text-white outline-none focus:border-cyan-300";
const TILES: Record<string, { Icon: LucideIcon; cls: string }> = {
  brain: { Icon: Sparkles, cls: "from-blue-500 to-purple-600" },
  cloudflare: { Icon: Cloud, cls: "from-orange-400 to-orange-600" },
  magichour: { Icon: Film, cls: "from-pink-500 to-fuchsia-600" },
  postgres: { Icon: Database, cls: "from-sky-500 to-blue-700" },
  files: { Icon: HardDrive, cls: "from-slate-500 to-slate-700" },
  ffmpeg: { Icon: Zap, cls: "from-emerald-500 to-teal-600" },
  pinterest: { Icon: Share2, cls: "from-red-500 to-red-700" },
  telegram: { Icon: Send, cls: "from-sky-400 to-blue-500" },
};
const ACT_TEXT: Record<string, string> = {
  plan_content: "Request understood", write_copy: "Copy and hashtags written", generate_image: "Image generated",
  generate_video: "AI video generated", submit_for_approval: "Draft ready", agent_error: "Post stopped",
};
const NOT_DONE: Record<string, string> = {
  plan_content: "Request not understood", write_copy: "Copy not written", generate_image: "Image not made", generate_video: "AI video not made", submit_for_approval: "Draft not finished",
};

function Tile({ item, size = 48 }: { item: Item; size?: number }) {
  if (BRAND.has(item.key)) return <BrandLogo brand={item.key} size={size} />;
  const t = TILES[item.key.startsWith("brain") ? "brain" : item.key] ?? { Icon: Box, cls: "from-slate-500 to-slate-700" };
  const I = t.Icon;
  return (
    <span className={`grid shrink-0 place-items-center rounded-xl bg-gradient-to-br ${t.cls}`} style={{ width: size, height: size }}>
      <I className="h-1/2 w-1/2 text-white" />
    </span>
  );
}

function Chip({ status }: { status: Item["status"] }) {
  if (status === "connected") return <span className="rounded-md bg-emerald-500/20 px-1.5 py-0.5 text-[11px] text-emerald-300">↑ Connected</span>;
  if (status === "planned") return <span className="rounded-md bg-amber-400/15 px-1.5 py-0.5 text-[11px] text-amber-300">Planned</span>;
  return <span className="rounded-md bg-slate-400/15 px-1.5 py-0.5 text-[11px] text-slate-300">Not connected</span>;
}

export default function IntegrationsPage() {
  const [base, setBase] = useState<Item[]>([]);
  const [conns, setConns] = useState<Conn[]>([]);
  const [mode, setMode] = useState("dry_run");
  const [acts, setActs] = useState<Act[]>([]);
  const [cat, setCat] = useState("all");
  const [q, setQ] = useState("");
  const [selected, setSelected] = useState<Item | null>(null);
  const [target, setTarget] = useState<Item | null>(null);
  const [account, setAccount] = useState("");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState("");
  const [oauth, setOauth] = useState<string[]>([]);
  const [okNote, setOkNote] = useState("");
  const [biz, setBiz] = useState<Biz[]>([]);
  const [cats, setCats] = useState<Cat[]>([]);
  const [form, setForm] = useState<BizForm | null>(null);
  const [formErr, setFormErr] = useState("");
  const [addFor, setAddFor] = useState<Item | null>(null);   // "Add account": which business is it for?
  const [addBiz, setAddBiz] = useState("");
  const [targetBiz, setTargetBiz] = useState<number | null>(null);
  const [metaMode, setMetaMode] = useState("development");          // "live" once Meta approved the app
  const [prep, setPrep] = useState<{ item: Item; brandId: number | null } | null>(null);  // "Before you connect" for Facebook/Instagram
  const [managed, setManaged] = useState<Managed | null>(null);
  const [otherType, setOtherType] = useState("");
  const [confirmOwn, setConfirmOwn] = useState(false);

  const loadConns = useCallback(() => {
    api<{ connections: Conn[]; mode: string; oauth?: string[]; meta_mode?: string }>("/connections")
      .then((r) => { setConns(r.connections); setMode(r.mode); setOauth(r.oauth ?? []); setMetaMode(r.meta_mode ?? "development"); }).catch(() => {});
    api<{ brands: Biz[]; categories: Cat[]; managed?: boolean; business?: Managed | null }>("/brands")
      .then((r) => { setBiz(r.brands); setCats(r.categories); setManaged(r.managed && r.business ? r.business : null); }).catch(() => {});
  }, []);
  // Coming back from Facebook / Google / LinkedIn / X sign-in: show the result, then clean the address bar.
  useEffect(() => {
    const qs = new URLSearchParams(window.location.search);
    const done = qs.get("connected"), bad = qs.get("error");
    const found = Number(qs.get("found") ?? "1"), fresh = Number(qs.get("new") ?? "0");
    if (done) {
      const n = PNAME[done] ?? done;
      setOkNote(found > 1
        ? `${n}: found ${found} accounts${fresh ? ` (${fresh} new)` : ""}. Open Manage on ${n} and pick the business for each new account.`
        : `${n} is connected. Approved posts will now go there for real.`);
      setPendingManage(done);
    }
    if (bad) setNote(`Could not connect ${PNAME[qs.get("platform") ?? ""] ?? qs.get("platform") ?? ""}. ${bad}`);
    if (done || bad) window.history.replaceState(null, "", window.location.pathname);
  }, []);
  // After a sign-in that found several accounts, open Manage for that platform
  const [pendingManage, setPendingManage] = useState<string | null>(null);
  useEffect(() => {
    if (!pendingManage || base.length === 0) return;
    const it = base.find((i) => i.key === pendingManage);
    if (it) setSelected(it);
    setPendingManage(null);
  }, [pendingManage, base]);
  useEffect(() => {
    api<Item[]>("/integrations").then(setBase).catch((e) => setNote(e.message));
    api<Act[]>("/activity").then(setActs).catch(() => {});
    loadConns();
  }, [loadConns]);

  // Social platforms are connected per user. Everything else is a server setting.
  const items = useMemo(() => base.map((i) => {
    if (i.category !== "social" || i.status === "planned") return i;
    const cs = conns.filter((x) => x.platform === i.key);
    if (cs.length === 0) return { ...i, status: "not_connected" as const };
    const test = cs.some((c) => c.mode === "test") ? " (test only)" : "";
    return { ...i, status: "connected" as const,
      description: cs.length === 1 ? `Connected as ${cs[0].account_name}${test}` : `${cs.length} accounts: ${cs.map((c) => c.account_name).join(", ")}${test}` };
  }), [base, conns]);

  const shown = useMemo(() => items.filter((i) => (cat === "all" || i.category === cat) &&
    `${i.name} ${i.description}`.toLowerCase().includes(q.toLowerCase())), [items, cat, q]);
  const count = (c: string) => items.filter((i) => c === "all" || i.category === c).length;
  const on = (c: string) => items.filter((i) => i.category === c && i.status === "connected").length;
  const unlinked = !managed && biz.length > 1 ? conns.filter((c) => c.brand_id === null) : [];
  const locked = conns.filter((c) => c.locked);
  const keys = items.filter((i) => i.key_label);

  async function connect() {
    if (!target) return;
    setBusy(true); setErr("");
    try {
      await api(`/connections/${target.key}`, { method: "PUT", body: JSON.stringify({ account_name: account, brand_id: targetBiz }) });
      setTarget(null); setAccount(""); loadConns();
    } catch (e) { setErr((e as Error).message); }
    finally { setBusy(false); }
  }
  // "Connect" / "+ Add account". With 2+ businesses, first ask which business the account is for.
  function startAdd(i: Item) {
    if (managed) {   // always ask: the account must belong to the user's own business
      if (managed.restrict_integrate) { askMore("unrestrict", i.key); return; }
      setAddFor(i); setOtherType(""); setConfirmOwn(false);
      setAddBiz(String(biz.find((b) => b.is_default)?.id ?? biz[0]?.id ?? "")); return;
    }
    if (biz.length > 1) { setAddFor(i); setAddBiz(String(biz.find((b) => b.is_default)?.id ?? biz[0].id)); return; }
    signIn(i, biz[0]?.id ?? null);
  }
  // "Another business type" in the Add account popup: the backend counts the attempt and opens the permission popup
  async function tryOther(i: Item) {
    try { await api("/business/attempt", { method: "POST", body: JSON.stringify({ business_type: otherType, platform: i.key }) }); }
    catch { /* the popup is already open */ }
    finally { setAddFor(null); loadConns(); }
  }
  // A plain request (no attempt counted): "Ask for another business" or "Ask to switch it on"
  function askMore(kind: "integration" | "unrestrict", platform: string | null = null) {
    if (!managed) return;
    showBusinessBlock({
      code: "business_blocked", kind, request_kind: kind, platform, excerpt: "", detected_type: null, detected_label: null,
      message: kind === "unrestrict"
        ? "Adding social accounts is switched off for your account by the Super Admin. You can ask to switch it on again."
        : `Your account is for ${managed.active.map((b) => b.name).join(", ") || "no business yet"}. Tell the Super Admin which other business you need.`,
      assigned: managed.active, strikes: managed.strikes, strike_limit: managed.strike_limit,
      restricted: managed.restrict_integrate, can_request: true, types: managed.types,
    });
  }
  async function signIn(i: Item, brandId: number | null, ready = false) {
    if (i.key === "tiktok") { setNote("TikTok is not available in India, so it can't be connected."); return; }
    if (!oauth.includes(i.key)) {
      if (mode === "live") { setNote(`${i.name} is not switched on for this app yet. Please ask your admin; you don't need to create anything yourself.`); return; }
      setTarget(i); setTargetBiz(brandId); setAccount(""); setErr(""); return;  // test mode: type a name
    }
    // Facebook and Instagram: first show what the person needs, so the Meta page doesn't surprise them
    if (META.has(i.key) && !ready) { setPrep({ item: i, brandId }); return; }
    setBusy(true); setNote("");
    try {
      const r = await api<{ url: string }>(`/oauth/${i.key}/start${brandId ? `?brand_id=${brandId}` : ""}`);
      window.location.href = r.url;  // opens the platform's own sign-in page
    } catch (e) { setNote((e as Error).message); setBusy(false); }
  }
  async function disconnect(c: Conn) {
    try { await api(`/connections/account/${c.id}`, { method: "DELETE" }); loadConns(); }
    catch (e) { setNote((e as Error).message); }
  }
  async function assign(c: Conn, brandId: string) {
    try {
      await api(`/connections/account/${c.id}/brand`, { method: "PUT", body: JSON.stringify({ brand_id: brandId ? Number(brandId) : null }) });
      loadConns();
    } catch (e) { setNote((e as Error).message); }
  }
  async function saveBiz() {
    if (!form) return;
    setBusy(true); setFormErr("");
    try {
      const body = JSON.stringify({ name: form.name, category: form.category, keywords: form.keywords, is_default: form.is_default });
      if (form.id) await api(`/brands/${form.id}`, { method: "PUT", body });
      else await api("/brands", { method: "POST", body });
      setForm(null); loadConns();
    } catch (e) { setFormErr((e as Error).message); }
    finally { setBusy(false); }
  }
  async function deleteBiz(b: Biz) {
    if (!window.confirm(`Delete the business "${b.name}"? Its ${b.accounts} account(s) stay connected but get no posts until you link them to another business.`)) return;
    try { await api(`/brands/${b.id}`, { method: "DELETE" }); loadConns(); }
    catch (e) { setNote((e as Error).message); }
  }
  const catLabel = (k: string) => managed?.types.find((t) => t.key === k)?.label ?? cats.find((c) => c.key === k)?.label ?? k;

  const stats: [LucideIcon, string, string][] = [
    [Link2, String(items.filter((i) => i.status === "connected").length), "Connected Integrations"],
    [Layers, String(conns.length), "Social Media Accounts"],
    [Cpu, String(on("ai")), "AI Models"],
    [Box, String(on("storage")), "Storage Services"],
  ];

  return (
    <div className="space-y-3 pb-4">
      <div className="sf-panel flex items-center gap-3 px-5 py-3">
        <Link2 className="h-9 w-9 text-purple-300" />
        <div>
          <h1 className="text-2xl font-bold leading-tight">Integrations</h1>
          <p className="text-sm text-violet-200/70">Connect your social media accounts so the AI agent can post your approved content.</p>
        </div>
      </div>

      {oauth.length > 0 ? (
        <p className="flex items-start gap-2 rounded-xl border border-emerald-400/30 bg-emerald-400/10 px-4 py-2 text-sm text-emerald-300">
          <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0" />
          <span>One click: press Connect, sign in on the platform&apos;s own page and allow access. You don&apos;t need any developer account or keys. You never type your password here, and you can disconnect at any time.</span>
        </p>
      ) : mode === "dry_run" && (
        <p className="rounded-xl border border-cyan-400/30 bg-cyan-400/10 px-4 py-2 text-sm text-cyan-100">
          <b>Test mode:</b> connecting saves your account name only, and posts are only simulated. You never type a password here.
        </p>
      )}
      {okNote && (
        <div className="flex items-start justify-between gap-3 rounded-xl border border-emerald-400/30 bg-emerald-400/10 px-4 py-2 text-sm text-emerald-300">
          <span>{okNote}</span><button type="button" aria-label="Dismiss" onClick={() => setOkNote("")}><X className="h-4 w-4" /></button>
        </div>
      )}
      {note && (
        <div className="flex items-start justify-between gap-3 rounded-xl border border-amber-400/30 bg-amber-400/10 px-4 py-2 text-sm text-amber-200">
          <span>{note}</span><button type="button" aria-label="Dismiss" onClick={() => setNote("")}><X className="h-4 w-4" /></button>
        </div>
      )}

      <section className="sf-panel p-4">
        <div className="mb-2 flex flex-wrap items-center gap-2">
          <h2 className="mr-auto flex items-center gap-2 text-lg font-bold"><Building2 className="h-5 w-5 text-purple-300" /> {managed ? "Your assigned business" : "Your businesses"}</h2>
          {managed ? (
            <button type="button" onClick={() => askMore("integration")} className="flex items-center gap-1.5 rounded-xl border border-violet-400/40 px-3 py-1.5 text-xs hover:bg-white/10">
              <Lock className="h-3.5 w-3.5" /> Ask for another business</button>
          ) : (
            <button type="button" onClick={() => { setForm({ id: null, name: "", category: cats[0]?.key ?? "other", keywords: "", is_default: biz.length === 0 }); setFormErr(""); }}
              className="sf-btn flex items-center gap-1.5 px-3 py-1.5 text-xs"><Plus className="h-3.5 w-3.5" /> Add business</button>
          )}
        </div>
        {managed && (
          <p className="mb-2 flex items-start gap-2 rounded-lg bg-white/5 px-3 py-2 text-xs text-violet-200/80">
            <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0 text-emerald-300" />
            <span>Your admin{managed.admin_name ? ` (${managed.admin_name})` : ""} and the Super Admin chose your business. You can connect accounts and make posts only for it. Another business needs the Super Admin&apos;s permission.</span>
          </p>
        )}
        {managed?.restrict_integrate && (
          <div className="mb-2 flex flex-wrap items-center justify-between gap-2 rounded-lg border border-red-400/40 bg-red-500/10 px-3 py-2 text-xs text-red-300">
            <span>Adding social accounts is switched off for your account by the Super Admin.</span>
            <button type="button" onClick={() => askMore("unrestrict")} className="rounded-lg border border-red-300/50 px-2.5 py-1 hover:bg-red-500/20">Ask to switch it on</button>
          </div>
        )}
        {managed && managed.active.length === 0 && (
          <p className="mb-2 rounded-lg bg-amber-400/10 px-3 py-2 text-xs text-amber-200">Your admin has not chosen your business yet. Ask your admin, then come back here.</p>
        )}
        {biz.length === 0 ? (
          <p className="text-sm text-violet-200/70">
            Run more than one business (for example real estate, a restaurant and an academy)? Add each one here and link its own
            Instagram, Facebook, YouTube and LinkedIn accounts to it. Each post then goes only to the accounts of its business.
            With no businesses, every post goes to all your connected accounts.
          </p>
        ) : (
          <div className="grid gap-2 sm:grid-cols-2 xl:grid-cols-3">
            {biz.map((b) => (
              <div key={b.id} className="rounded-xl border border-violet-400/30 bg-white/5 p-3">
                <div className="flex items-start gap-2">
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center gap-1.5 font-semibold">
                      <span className="truncate">{b.name}</span>
                      {b.is_default && <span title="Used when the agent can't tell" className="flex items-center gap-0.5 rounded bg-amber-400/15 px-1.5 text-[10px] text-amber-200"><Star className="h-3 w-3" /> default</span>}
                    </div>
                    <div className="text-xs text-violet-200/70">{catLabel(b.category)} · {b.accounts} account{b.accounts === 1 ? "" : "s"}</div>
                    {b.keywords && <div className="truncate text-[11px] text-violet-200/60">Keywords: {b.keywords}</div>}
                  </div>
                  <button type="button" aria-label={`Edit ${b.name}`} title={managed ? "Edit keywords" : "Edit"} onClick={() => { setForm({ ...b }); setFormErr(""); }} className="rounded p-1 hover:bg-white/10"><Pencil className="h-4 w-4" /></button>
                  {!managed && <button type="button" aria-label={`Delete ${b.name}`} onClick={() => deleteBiz(b)} className="rounded p-1 text-red-300 hover:bg-red-500/15"><Trash2 className="h-4 w-4" /></button>}
                </div>
                <div className="mt-2 flex flex-wrap gap-1">
                  {conns.filter((c) => c.brand_id === b.id).map((c) => (
                    <span key={c.id} className="flex items-center gap-1 rounded-md bg-black/25 px-1.5 py-0.5 text-[11px]"><BrandLogo brand={c.platform} size={14} /> {c.account_name}</span>
                  ))}
                </div>
              </div>
            ))}
          </div>
        )}
        {biz.length > 1 && (
          <p className="mt-2 text-[11px] text-violet-200/60">
            The agent picks the business from your idea: the business name, the content type, its keywords, then the AI reads the post. You can also pick it yourself on the Content page, and the admin can change it before approving.
          </p>
        )}
        {locked.length > 0 && (
          <p className="mt-2 flex items-start gap-1.5 rounded-lg bg-red-500/10 px-3 py-2 text-xs text-red-300">
            <Lock className="mt-0.5 h-3.5 w-3.5 shrink-0" />
            <span>{locked.length} account{locked.length === 1 ? " belongs" : "s belong"} to a business that is not yours, so {locked.length === 1 ? "it gets" : "they get"} no posts: {locked.map((c) => `${PNAME[c.platform] ?? c.platform} ${c.account_name}`).join(", ")}. Disconnect {locked.length === 1 ? "it" : "them"}, or ask the Super Admin for that business.</span>
          </p>
        )}
        {unlinked.length > 0 && (
          <p className="mt-2 rounded-lg bg-amber-400/10 px-3 py-2 text-xs text-amber-200">
            {unlinked.length} account{unlinked.length === 1 ? " is" : "s are"} not linked to a business, so {unlinked.length === 1 ? "it gets" : "they get"} no posts: {unlinked.map((c) => `${PNAME[c.platform] ?? c.platform} ${c.account_name}`).join(", ")}. Open Manage on the platform to link {unlinked.length === 1 ? "it" : "them"}.
          </p>
        )}
      </section>

      <div className="sf-panel flex flex-wrap gap-1 p-1.5">
        {CATS.map(({ key, label, Icon }) => (
          <button key={key} type="button" onClick={() => setCat(key)}
            className={`flex items-center gap-2 rounded-xl px-4 py-2 text-sm transition ${cat === key ? "sf-nav-active text-white" : "text-violet-200/80 hover:bg-white/5"}`}>
            <Icon className="h-4 w-4" /> {label}{key !== "all" && ` (${count(key)})`}
          </button>
        ))}
      </div>

      <div className="grid grid-cols-2 gap-3 xl:grid-cols-4">
        {stats.map(([Icon, n, label]) => (
          <div key={label} className="sf-panel flex items-center gap-3 px-4 py-3">
            <Icon className="h-9 w-9 shrink-0 text-purple-300" />
            <div><div className="text-2xl font-bold leading-tight">{n}</div><div className="text-xs text-violet-200/70">{label}</div></div>
          </div>
        ))}
      </div>

      <section className="sf-panel p-4">
        <div className="mb-3 flex flex-wrap items-center gap-2">
          <h2 className="mr-auto text-lg font-bold">Integrations <span className="font-normal text-violet-200/70">({count("all")})</span></h2>
          <div className="relative min-w-[200px]">
            <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-violet-200/60" />
            <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search integrations…"
              className="h-9 w-full rounded-lg border border-violet-400/40 bg-white/5 pl-9 pr-3 text-sm outline-none focus:border-cyan-300" />
          </div>
        </div>
        <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
          {shown.map((i) => (
            <div key={i.key} className="flex items-center gap-3 rounded-xl border border-violet-400/30 bg-white/5 p-3">
              <Tile item={i} />
              <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-center gap-2"><span className="font-semibold">{i.name}</span><Chip status={i.status} />
                  {META.has(i.key) && metaMode !== "live" && i.status !== "connected" && oauth.includes(i.key) &&
                    <span title="Meta is still approving this app. Until then only invited accounts can connect." className="rounded-md bg-amber-400/15 px-1.5 py-0.5 text-[11px] text-amber-300">Early access</span>}</div>
                <p className="truncate text-xs text-violet-200/70">{i.description}</p>
              </div>
              {i.category === "social" && i.status !== "planned" && (
                i.status === "connected"
                  ? <button type="button" onClick={() => setSelected(i)} className="rounded-lg border border-violet-400/40 px-2.5 py-1 text-xs hover:bg-white/10">Manage</button>
                  : <button type="button" onClick={() => startAdd(i)} disabled={busy} className="sf-btn px-3 py-1 text-xs">Connect</button>
              )}
              {i.category !== "social" && (
                <button type="button" aria-label={`Settings for ${i.name}`} onClick={() => setSelected(i)} className="grid h-8 w-8 shrink-0 place-items-center rounded-lg hover:bg-white/10"><Settings className="h-4 w-4" /></button>
              )}
            </div>
          ))}
        </div>

        {selected && (
          <div className="mt-3 rounded-xl border border-violet-400/30 bg-white/5 p-4 text-sm">
            <div className="mb-2 flex items-center justify-between">
              <div className="flex items-center gap-2 font-semibold"><Tile item={selected} size={28} /> {selected.name}</div>
              <button type="button" aria-label="Close" onClick={() => setSelected(null)}><X className="h-4 w-4" /></button>
            </div>
            {selected.category === "social" ? (
              <>
                <div className="space-y-2">
                  {conns.filter((c) => c.platform === selected.key).map((c) => (
                    <div key={c.id} className="flex flex-wrap items-center gap-2 rounded-lg border border-violet-400/20 bg-black/20 p-2">
                      <span className="min-w-[10rem] flex-1 truncate font-medium">{c.account_name}{c.mode === "test" ? " (test only)" : ""}
                        {c.locked && <span className="ml-2 inline-flex items-center gap-1 rounded bg-red-500/20 px-1.5 text-[11px] text-red-300"><Lock className="h-3 w-3" /> Not your business{c.brand_name ? `: ${c.brand_name}` : ""}</span>}</span>
                      {managed ? (biz.length > 1 && !c.locked && (
                        <select aria-label={`Business for ${c.account_name}`} value={c.brand_id ?? ""} onChange={(e) => assign(c, e.target.value)} className={`${field} !h-8 !w-auto`}>
                          {biz.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}
                        </select>
                      )) : biz.length > 0 && (
                        <select aria-label={`Business for ${c.account_name}`} value={c.brand_id ?? ""} onChange={(e) => assign(c, e.target.value)}
                          className={`${field} !h-8 !w-auto ${c.brand_id === null && biz.length > 1 ? "!border-amber-400" : ""}`}>
                          <option value="">No business (gets no posts)</option>
                          {biz.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}
                        </select>
                      )}
                      <button type="button" onClick={() => disconnect(c)}
                        className="rounded-lg border border-red-400/60 bg-red-500/15 px-3 py-1 text-xs text-red-300 hover:bg-red-500/25">Disconnect</button>
                    </div>
                  ))}
                </div>
                <button type="button" onClick={() => startAdd(selected)} disabled={busy}
                  className="mt-3 flex items-center gap-1.5 rounded-xl border border-violet-400/40 px-3 py-1.5 text-xs hover:bg-white/10">
                  <Plus className="h-3.5 w-3.5" /> Add another {selected.name} account
                </button>
                {selected.key === "instagram" && (
                  <p className="mt-2 text-[11px] text-violet-200/60">
                    Use an Instagram Business or Creator account (free to switch in the Instagram app: Settings, Account type).
                  </p>
                )}
                {selected.key === "facebook" && (
                  <p className="mt-2 text-[11px] text-violet-200/60">
                    Facebook shows a list of your Pages when you sign in. Tick every Page (and its Instagram) you want here. If it does not ask, choose &quot;Edit previous settings&quot; on the Facebook screen.
                  </p>
                )}
                {selected.key === "youtube" && (
                  <p className="mt-2 text-[11px] text-violet-200/60">One sign-in adds one channel. For another channel, press Add again and pick that channel on Google&apos;s screen.</p>
                )}
              </>
            ) : <p className="text-violet-200/80">{selected.status === "connected"
              ? "This is ready and managed by PAPACADEMY. Nothing to set up on your side."
              : "This service is not switched on yet. Your admin can ask PAPACADEMY to turn it on."}</p>}
          </div>
        )}
      </section>

      <div className="grid gap-3 lg:grid-cols-2">
        <section className="sf-panel p-4">
          <h2 className="flex items-center gap-2 text-lg font-bold"><KeyRound className="h-5 w-5 text-purple-300" /> AI Services</h2>
          <p className="mb-3 text-xs text-violet-200/70">Managed by PAPACADEMY for you. Nothing to set up on your side.</p>
          {keys.map((i) => (
            <div key={i.key} className="flex items-center gap-2 rounded-lg px-2 py-1.5 hover:bg-white/5">
              <Tile item={i} size={24} /><span className="flex-1 truncate text-sm">{i.key_label}</span>
              <span className={`rounded-md px-1.5 py-0.5 text-[11px] ${i.status === "connected" ? "bg-emerald-500/20 text-emerald-300" : "bg-red-500/20 text-red-300"}`}>
                {i.status === "connected" ? "Active" : "Not available"}
              </span>
            </div>
          ))}
          <p className="mt-2 flex items-center gap-1.5 text-[11px] text-violet-200/60"><Lock className="h-3 w-3" /> Keys stay on our server and are never sent to your browser.</p>
        </section>

        <section className="sf-panel p-4">
          <h2 className="flex items-center gap-2 text-lg font-bold"><Clock className="h-5 w-5 text-purple-300" /> Integration Activity</h2>
          <p className="mb-3 text-xs text-violet-200/70">Recent agent activity.</p>
          <div className="space-y-2">
            {acts.length === 0 && <p className="text-sm text-violet-200/70">No activity yet.</p>}
            {acts.slice(0, 6).map((a, n) => (
              <div key={n} className="flex items-center gap-2 border-b border-violet-400/10 pb-2 text-sm last:border-0">
                {a.status === "done" ? <CircleCheck className="h-5 w-5 shrink-0 text-emerald-400" /> : <CircleX className="h-5 w-5 shrink-0 text-red-400" />}
                <div className="min-w-0 flex-1"><div className="truncate">{(a.status === "done" ? "" : NOT_DONE[a.tool_name]) || (ACT_TEXT[a.tool_name] ?? a.tool_name)}</div><div className="truncate text-xs text-violet-200/60">{a.title}</div></div>
                <span className="shrink-0 text-[11px] text-violet-200/60">{new Date(a.created_at).toLocaleString("en-GB", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })}</span>
              </div>
            ))}
          </div>
        </section>
      </div>

      {addFor && createPortal(
        <div className="sf-bg fixed inset-0 z-[100] grid place-items-center p-4" style={{ background: "rgba(0,0,0,0.70)" }} onMouseDown={(e) => { if (e.target === e.currentTarget) setAddFor(null); }}>
          <div role="dialog" aria-modal="true" className="sf-panel w-full max-w-md p-6 text-white">
            <div className="mb-3 flex items-center gap-3"><Tile item={addFor} size={40} /><h2 className="text-lg font-bold">Add a {addFor.name} account</h2></div>
            <label className="mb-1 block text-xs text-violet-200/80">Which business is this account for?</label>
            <select value={addBiz} onChange={(e) => setAddBiz(e.target.value)} className={field}>
              {biz.map((b) => <option key={b.id} value={b.id}>{b.name}{managed ? ` (${catLabel(b.category)})` : ""}</option>)}
              {managed && <option value="__other">Another business type (needs Super Admin permission)</option>}
            </select>
            {managed && addBiz === "__other" ? (
              <>
                <label className="mb-1 mt-3 block text-xs text-violet-200/80">Which business type?</label>
                <select value={otherType} onChange={(e) => setOtherType(e.target.value)} className={field}>
                  <option value="">Choose…</option>
                  {managed.types.filter((t) => !managed.active.some((b) => b.type === t.key)).map((t) => <option key={t.key} value={t.key}>{t.label}</option>)}
                </select>
                <p className="mt-2 rounded-lg bg-amber-400/10 px-3 py-2 text-xs text-amber-200">
                  Your plan covers only {managed.active.map((b) => b.name).join(", ") || "your assigned business"}. Accounts for another business need the Super Admin&apos;s permission, and every attempt is recorded
                  (attempt {managed.strikes + 1} of {managed.strike_limit}).
                </p>
              </>
            ) : (
              <>
                <p className="mt-2 text-xs text-violet-200/70">If the sign-in finds several accounts (for example 3 Facebook Pages), you pick the business for each one afterwards.</p>
                {managed && (
                  <label className="mt-3 flex items-start gap-2 text-sm">
                    <input type="checkbox" className="mt-1" checked={confirmOwn} onChange={(e) => setConfirmOwn(e.target.checked)} />
                    <span>I confirm this {addFor.name} account belongs to <b>{biz.find((b) => String(b.id) === addBiz)?.name ?? "my business"}</b> and I am allowed to manage it.</span>
                  </label>
                )}
              </>
            )}
            <div className="mt-4 flex justify-end gap-2">
              <button type="button" onClick={() => setAddFor(null)} className="rounded-xl border border-violet-400/40 px-4 py-2 text-sm hover:bg-white/10">Cancel</button>
              {managed && addBiz === "__other" ? (
                <button type="button" disabled={!otherType} onClick={() => tryOther(addFor)} className="sf-btn px-6 py-2 text-sm">Ask Super Admin</button>
              ) : (
                <button type="button" disabled={!!managed && (!confirmOwn || !addBiz)} onClick={() => { const i = addFor; setAddFor(null); signIn(i, Number(addBiz)); }} className="sf-btn px-6 py-2 text-sm">Continue</button>
              )}
            </div>
          </div>
        </div>, document.body)}

      {prep && createPortal(
        <div className="sf-bg fixed inset-0 z-[100] grid place-items-center p-4" style={{ background: "rgba(0,0,0,0.70)" }} onMouseDown={(e) => { if (e.target === e.currentTarget) setPrep(null); }}>
          <div role="dialog" aria-modal="true" aria-labelledby="prep-title" className="sf-panel w-full max-w-lg p-6 text-white">
            <div className="mb-3 flex items-center gap-3"><Tile item={prep.item} size={40} /><h2 id="prep-title" className="text-lg font-bold">Before you connect {prep.item.name}</h2></div>
            <p className="mb-2 text-sm text-violet-100">You need:</p>
            {prep.item.key === "facebook" ? (
              <ul className="list-disc space-y-1.5 pl-5 text-sm text-violet-100/90">
                <li>A <b>Facebook Page</b> where you are an admin. Meta lets apps post only to Pages, not to personal profiles.</li>
                <li>No Page yet? Create one free in two minutes at <a href="https://www.facebook.com/pages/create" target="_blank" rel="noreferrer" className="text-cyan-300 underline">facebook.com/pages/create</a>.</li>
                <li>On the next screen: sign in, tick the Pages you want to post to, then press <b>Continue</b> / <b>Save</b>.</li>
              </ul>
            ) : (
              <ul className="list-disc space-y-1.5 pl-5 text-sm text-violet-100/90">
                <li>An Instagram <b>Business or Creator</b> account. Personal accounts can&apos;t be posted to by any app.</li>
                <li>Switching is free and takes a minute: Instagram app → <b>Settings and privacy</b> → <b>Account type and tools</b> → <b>Switch to professional account</b>.</li>
                <li>If you are asked to sign in with Facebook, the Instagram account must be linked to your Facebook Page (Page settings → <b>Linked accounts</b> → Instagram).</li>
              </ul>
            )}
            {metaMode !== "live" && (
              <p className="mt-3 rounded-xl border border-amber-400/30 bg-amber-400/10 px-3 py-2 text-sm text-amber-200">
                <b>Early access:</b> Meta is still approving this app. Until then only invited accounts can connect. If Meta shows an error, ask your admin to invite you, accept the invite on Facebook, and press Connect again.
              </p>
            )}
            <p className="mt-3 text-xs text-violet-200/70">You sign in on {prep.item.name}&apos;s own page. We never see your password, and you can disconnect at any time.</p>
            <div className="mt-4 flex justify-end gap-2">
              <button type="button" onClick={() => setPrep(null)} className="rounded-xl border border-violet-400/40 px-4 py-2 text-sm hover:bg-white/10">Cancel</button>
              <button type="button" onClick={() => { const p = prep; setPrep(null); signIn(p.item, p.brandId, true); }} className="sf-btn px-6 py-2 text-sm">Continue to {prep.item.key === "instagram" ? "Instagram" : "Facebook"}</button>
            </div>
          </div>
        </div>, document.body)}

      {form && createPortal(
        <div className="sf-bg fixed inset-0 z-[100] grid place-items-center p-4" style={{ background: "rgba(0,0,0,0.70)" }} onMouseDown={(e) => { if (e.target === e.currentTarget) setForm(null); }}>
          <div role="dialog" aria-modal="true" className="sf-panel w-full max-w-md p-6 text-white">
            <h2 className="mb-3 flex items-center gap-2 text-lg font-bold"><Building2 className="h-5 w-5 text-purple-300" /> {form.id ? "Edit business" : "Add a business"}</h2>
            <label className="mb-1 block text-xs text-violet-200/80">Business name</label>
            <input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} autoFocus maxLength={80}
              placeholder="Sri Homes" className={`${field} disabled:opacity-60`} disabled={!!managed} />
            <label className="mb-1 mt-3 block text-xs text-violet-200/80">Type of business</label>
            <select value={form.category} onChange={(e) => setForm({ ...form, category: e.target.value })} className={`${field} disabled:opacity-60`} disabled={!!managed}>
              {cats.map((c) => <option key={c.key} value={c.key}>{c.label}</option>)}
            </select>
            <label className="mb-1 mt-3 block text-xs text-violet-200/80">Keywords <span className="text-violet-200/50">(optional, comma separated: words that mean this business)</span></label>
            <input value={form.keywords} onChange={(e) => setForm({ ...form, keywords: e.target.value })} maxLength={500}
              placeholder="villas, kompally, gated community" className={field} />
            {managed ? (
              <p className="mt-3 text-xs text-violet-200/70">The name and type are set by the Super Admin. You can change the keywords.</p>
            ) : (
              <label className="mt-3 flex items-center gap-2 text-sm">
                <input type="checkbox" checked={form.is_default} onChange={(e) => setForm({ ...form, is_default: e.target.checked })} />
                Default business (used when the agent can&apos;t tell)
              </label>
            )}
            {formErr && <p role="alert" className="mt-3 rounded-lg bg-red-500/15 px-3 py-2 text-sm text-red-300">{formErr}</p>}
            {!form.id && biz.length === 0 && conns.length > 0 && (
              <p className="mt-3 text-xs text-violet-200/70">Your {conns.length} connected account{conns.length === 1 ? "" : "s"} will be linked to this first business. You can move them later.</p>
            )}
            <div className="mt-4 flex justify-end gap-2">
              <button type="button" onClick={() => setForm(null)} className="rounded-xl border border-violet-400/40 px-4 py-2 text-sm hover:bg-white/10">Cancel</button>
              <button type="button" onClick={saveBiz} disabled={busy || form.name.trim().length < 2} className="sf-btn px-6 py-2 text-sm">{busy ? "Saving…" : "Save"}</button>
            </div>
          </div>
        </div>, document.body)}

      {target && createPortal(
        <div className="sf-bg fixed inset-0 z-[100] grid place-items-center p-4" style={{ background: "rgba(0,0,0,0.70)" }} onMouseDown={(e) => { if (e.target === e.currentTarget) setTarget(null); }}>
          <div role="dialog" aria-modal="true" className="sf-panel w-full max-w-md p-6 text-white">
            <div className="mb-3 flex items-center gap-3"><Tile item={target} size={40} /><h2 className="text-lg font-bold">Connect {target.name}</h2></div>
            <p className="mb-3 flex items-start gap-2 text-sm text-violet-200/80"><ShieldCheck className="mt-0.5 h-4 w-4 shrink-0 text-emerald-300" />
              Test mode: we only save the name you type. In live mode this button opens {target.name}&apos;s own sign-in page.</p>
            <label className="mb-1 block text-xs text-violet-200/80">Your {target.name} account or page name</label>
            <input value={account} onChange={(e) => setAccount(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter") connect(); }} autoFocus
              placeholder="@yourbrand" className="h-11 w-full rounded-lg border border-violet-400/40 bg-white/5 px-3 text-sm outline-none focus:border-cyan-300" />
            {err && <p role="alert" className="mt-3 rounded-lg bg-red-500/15 px-3 py-2 text-sm text-red-300">{err}</p>}
            <div className="mt-4 flex justify-end gap-2">
              <button type="button" onClick={() => setTarget(null)} className="rounded-xl border border-violet-400/40 px-4 py-2 text-sm hover:bg-white/10">Cancel</button>
              <button type="button" onClick={connect} disabled={busy || account.trim().length < 2} className="sf-btn px-6 py-2 text-sm">{busy ? "Connecting…" : "Connect"}</button>
            </div>
          </div>
        </div>, document.body)}
    </div>
  );
}
