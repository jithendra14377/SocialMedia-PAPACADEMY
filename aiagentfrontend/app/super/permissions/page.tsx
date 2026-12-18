"use client";
// Super Admin > Permissions. Left: client admins with filters (status, date, search), like Approval Workflows.
// Right: the picked admin's tabs. Tick the locked tabs the client paid for, set the amount and end date, and Approve.
import { useMemo, useState } from "react";
import { Check, Clock, Lock, Search, ShieldCheck, Unlock, X } from "lucide-react";
import { Avatar, Badge, Empty, ErrorNote, Loading, Modal, dateText, money, send, useApi, useFlash } from "@/components/admin/kit";
import { timeAgo } from "@/lib/format";
import { useQueryParam } from "@/lib/useQueryParam";
 
type Row = {
  id: number; name: string; email: string; company: string | null; is_active: boolean; created_at: string;
  last_change: string; tabs: string[]; pending: number; last_amount: number | null;
};
type TabRow = { key: string; label: string; granted: boolean; valid_until: string | null; granted_at: string | null };
type Detail = {
  admin: { id: number; name: string; email: string; company: string | null; phone: string | null; role: string; is_active: boolean; created_at: string; last_login_at: string | null };
  tabs: TabRow[];
  history: { id: number; action: string; labels: string; amount: number; valid_until: string | null; note: string | null; created_at: string; by_name: string | null }[];
  requests: { id: number; tabs: string[]; labels: string; message: string | null; status: string; created_at: string; decided_at: string | null; decision_note: string | null; by_name: string | null }[];
};
 
const STATUS = [["all", "All"], ["pending", "Pending"], ["active", "Active"], ["inactive", "Inactive"]] as const;
const TOTAL_TABS = 14;
 
export default function SuperPermissions() {
  // ?status=pending and ?admin=12 come from the Dashboard links
  const qStatus = useQueryParam("status"), qAdmin = useQueryParam("admin");
  const [statusState, setStatus] = useState<string | null>(null);
  const status = statusState ?? (STATUS.some(([k]) => k === qStatus) ? qStatus! : "all");
  const [q, setQ] = useState("");
  const [df, setDf] = useState("");
  const [dt, setDt] = useState("");
  const [selState, setSel] = useState<number | null>(null);
  const flash = useFlash();
 
  const listPath = `/super/permissions?status=${status}&q=${encodeURIComponent(q.trim())}&date_from=${df}&date_to=${dt}`;
  const list = useApi<Row[]>(listPath, 20000);
  const rows = useMemo(() => list.data ?? [], [list.data]);
  const sel = selState ?? (Number(qAdmin) || rows[0]?.id || null); // nothing picked yet: the first admin
  const detail = useApi<Detail>(sel ? `/super/permissions/${sel}` : null, 20000);
  const filtered = !!(q || df || dt);
 
  const refresh = () => { list.reload(); detail.reload(); };
 
  return (
    <div className="space-y-3 pb-4">
      <div className="sf-panel px-5 py-3">
        <h1 className="text-2xl font-bold leading-tight">Permissions</h1>
        <p className="text-sm text-violet-200/70">Pick a client admin, tick the tabs they paid for, and approve. Only approved tabs open in their Admin Portal.</p>
      </div>
 
      <div className="sf-panel flex flex-wrap items-center gap-2 p-3">
        <div className="flex gap-1 rounded-xl border border-violet-400/25 bg-white/5 p-1 text-sm">
          {STATUS.map(([k, l]) => (
            <button key={k} type="button" onClick={() => setStatus(k)}
              className={`rounded-lg px-3 py-1.5 ${status === k ? "sf-nav-active text-white" : "text-violet-200/80 hover:bg-white/5"}`}>{l}</button>
          ))}
        </div>
        <label className="flex items-center gap-1.5 text-xs text-violet-200/80">From
          <input type="date" value={df} onChange={(e) => setDf(e.target.value)} className="sf-input h-10" />
        </label>
        <label className="flex items-center gap-1.5 text-xs text-violet-200/80">To
          <input type="date" value={dt} onChange={(e) => setDt(e.target.value)} className="sf-input h-10" />
        </label>
        <div className="relative min-w-[200px] flex-1">
          <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-violet-200/60" />
          <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search admin, email or company…" className="sf-input h-10 w-full pl-9" />
        </div>
        {filtered && (
          <button type="button" onClick={() => { setQ(""); setDf(""); setDt(""); }} className="sf-btn-ghost px-3 py-2 text-sm">Clear filters</button>
        )}
      </div>
 
      <div className="grid gap-3 lg:grid-cols-[minmax(290px,360px)_1fr]">
        <section className="sf-panel max-h-[72vh] space-y-2 overflow-y-auto p-3">
          <ErrorNote text={list.error} />
          {list.loading && !list.data ? <Loading /> : rows.length === 0 ? (
            <p className="px-1 py-8 text-center text-sm text-violet-200/70">No admins{filtered || status !== "all" ? " for these filters" : " yet. Create one in Admins"}.</p>
          ) : rows.map((r) => (
            <button key={r.id} type="button" onClick={() => setSel(r.id)}
              className={`flex w-full items-center gap-3 rounded-xl border p-2.5 text-left transition ${sel === r.id ? "border-fuchsia-400/80 bg-white/10" : "border-violet-400/25 bg-white/5 hover:border-violet-400/60"}`}>
              <Avatar name={r.name} size={38} />
              <span className="min-w-0 flex-1">
                <span className="block truncate text-sm font-semibold">{r.name}</span>
                <span className="block truncate text-xs text-violet-200/65">{r.company || r.email}</span>
                <span className="mt-0.5 block text-[11px] text-violet-200/55">{r.tabs.length} of {TOTAL_TABS} tabs · changed {timeAgo(r.last_change)}</span>
              </span>
              <span className="flex shrink-0 flex-col items-end gap-1">
                {r.pending > 0 && <Badge tone="amber">{r.pending} pending</Badge>}
                {!r.is_active && <Badge tone="slate">Inactive</Badge>}
                {r.last_amount != null && r.last_amount > 0 && <span className="text-[11px] text-violet-200/60">{money(r.last_amount)}</span>}
              </span>
            </button>
          ))}
        </section>
 
        <section className="min-w-0">
          {!sel ? <div className="sf-panel"><Empty text="Pick an admin on the left." /></div>
            : detail.loading && !detail.data ? <div className="sf-panel"><Loading /></div>
            : !detail.data ? <div className="sf-panel p-4"><ErrorNote text={detail.error || "Could not load this admin."} /></div>
            : <AdminAccess key={detail.data.admin.id} d={detail.data} onChange={refresh} flash={flash} />}
        </section>
      </div>
      {flash.node}
    </div>
  );
}
 
function AdminAccess({ d, onChange, flash }: { d: Detail; onChange: () => void; flash: ReturnType<typeof useFlash> }) {
  const [pick, setPick] = useState<string[]>([]);
  const [amount, setAmount] = useState("");
  const [until, setUntil] = useState("");
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [requestId, setRequestId] = useState<number | null>(null);
  const [revoke, setRevoke] = useState<TabRow | null>(null);
  const [reject, setReject] = useState<number | null>(null);
  const [rejectNote, setRejectNote] = useState("");
 
  const a = d.admin;
  const isSuper = a.role === "superadmin";
  const granted = d.tabs.filter((t) => t.granted);
  const locked = d.tabs.filter((t) => !t.granted);
  const pending = d.requests.filter((r) => r.status === "pending");
  const today = new Date().toISOString().slice(0, 10);
 
  const toggle = (k: string) => setPick((p) => (p.includes(k) ? p.filter((x) => x !== k) : [...p, k]));
 
  function fromRequest(r: Detail["requests"][number]) {
    setPick(r.tabs.filter((t) => locked.some((l) => l.key === t)));
    setRequestId(r.id);
    document.getElementById("add-tabs")?.scrollIntoView({ behavior: "smooth", block: "start" });
  }
 
  async function approve() {
    if (!pick.length) return flash.fail(new Error("Tick at least one tab to turn on."));
    const amt = amount.trim() === "" ? 0 : Number(amount);
    if (!Number.isFinite(amt) || amt < 0) return flash.fail(new Error("Enter the amount in rupees, or leave it empty for free."));
    setBusy(true);
    try {
      await send(`/super/permissions/${a.id}/grant`, "POST", { tabs: pick, amount: amt, valid_until: until || null, note, request_id: requestId });
      flash.ok(`Turned on ${pick.length} tab${pick.length === 1 ? "" : "s"} for ${a.name}. They can use ${pick.length === 1 ? "it" : "them"} now.`);
      setPick([]); setAmount(""); setUntil(""); setNote(""); setRequestId(null);
      onChange();
    } catch (e) { flash.fail(e); } finally { setBusy(false); }
  }
 
  async function doRevoke() {
    if (!revoke) return;
    try {
      await send(`/super/permissions/${a.id}/revoke`, "POST", { tabs: [revoke.key] });
      flash.ok(`${revoke.label} is locked again for ${a.name}.`);
      setRevoke(null);
      onChange();
    } catch (e) { flash.fail(e); }
  }
 
  async function doReject() {
    if (reject == null) return;
    try {
      await send(`/super/requests/${reject}/reject`, "POST", { note: rejectNote });
      flash.ok("Request rejected. The admin was told.");
      setReject(null); setRejectNote("");
      onChange();
    } catch (e) { flash.fail(e); }
  }
 
  return (
    <div className="space-y-3">
      <div className="sf-panel flex flex-wrap items-center gap-4 p-4">
        <Avatar name={a.name} size={52} />
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="text-xl font-bold">{a.name}</h2>
            {isSuper ? <Badge tone="gold">Super Admin</Badge> : <Badge tone="blue">Admin</Badge>}
            {a.is_active ? <Badge tone="green">Active</Badge> : <Badge tone="slate">Inactive</Badge>}
          </div>
          <div className="text-sm text-violet-200/75">{a.company ? `${a.company} · ` : ""}{a.email}{a.phone ? ` · ${a.phone}` : ""}</div>
          <div className="text-xs text-violet-200/55">Created {dateText(a.created_at)} · Last sign-in {a.last_login_at ? timeAgo(a.last_login_at) : "never"}</div>
        </div>
        <div className="text-right">
          <div className="text-2xl font-bold">{granted.length}<span className="text-base font-normal text-violet-200/60"> / {d.tabs.length}</span></div>
          <div className="text-xs text-violet-200/65">tabs turned on</div>
        </div>
      </div>
 
      {pending.length > 0 && (
        <div className="sf-panel p-4">
          <h3 className="mb-2 flex items-center gap-2 font-semibold"><Clock className="h-4 w-4 text-amber-300" /> Waiting for you</h3>
          <ul className="space-y-2">
            {pending.map((r) => (
              <li key={r.id} className="flex flex-wrap items-center gap-3 rounded-xl border border-amber-400/40 bg-amber-400/10 p-3">
                <div className="min-w-0 flex-1 text-sm">
                  <div><b>{a.name}</b> asked for: <b>{r.labels}</b></div>
                  {r.message && <div className="text-xs text-violet-200/75">“{r.message}”</div>}
                  <div className="text-xs text-violet-200/55">{dateText(r.created_at, true)}</div>
                </div>
                <button type="button" onClick={() => fromRequest(r)} className="sf-btn flex items-center gap-1 px-3 py-1.5 text-sm"><Check className="h-4 w-4" /> Approve…</button>
                <button type="button" onClick={() => { setReject(r.id); setRejectNote(""); }} className="sf-btn-ghost flex items-center gap-1 px-3 py-1.5 text-sm"><X className="h-4 w-4" /> Reject</button>
              </li>
            ))}
          </ul>
        </div>
      )}
 
      <div className="grid gap-3 xl:grid-cols-2">
        <div className="sf-panel p-4">
          <h3 className="mb-3 flex items-center gap-2 font-semibold"><Unlock className="h-4 w-4 text-emerald-300" /> Tabs turned on</h3>
          {granted.length === 0 ? <Empty text="No tabs yet." /> : (
            <ul className="space-y-1.5">
              {granted.map((t) => (
                <li key={t.key} className="flex items-center gap-2 rounded-lg border border-violet-400/20 bg-white/5 px-3 py-2 text-sm">
                  <ShieldCheck className="h-4 w-4 shrink-0 text-emerald-300" />
                  <span className="flex-1">{t.label}</span>
                  <span className="text-xs text-violet-200/60">{t.valid_until ? `until ${dateText(t.valid_until)}` : isSuper ? "always" : "no end date"}</span>
                  {!isSuper && (
                    <button type="button" onClick={() => setRevoke(t)} className="rounded-md px-2 py-0.5 text-xs text-red-300 hover:bg-red-500/15">Remove</button>
                  )}
                </li>
              ))}
            </ul>
          )}
        </div>
 
        <div id="add-tabs" className="sf-panel p-4">
          <h3 className="mb-1 flex items-center gap-2 font-semibold"><Lock className="h-4 w-4 text-amber-300" /> Add permissions</h3>
          {isSuper ? <Empty text="A super admin always has every tab." /> : locked.length === 0 ? <Empty text="Every tab is already turned on." /> : (
            <>
              <p className="mb-3 text-xs text-violet-200/65">Tick the tabs {a.company || a.name} paid for. Until you approve, they see “You have to pay to use this tab”.</p>
              <div className="mb-2 flex gap-3 text-xs">
                <button type="button" onClick={() => setPick(locked.map((t) => t.key))} className="text-cyan-300 hover:underline">Select all</button>
                <button type="button" onClick={() => { setPick([]); setRequestId(null); }} className="text-violet-200/70 hover:underline">Clear</button>
              </div>
              <div className="grid gap-1.5 sm:grid-cols-2">
                {locked.map((t) => (
                  <label key={t.key} className={`flex cursor-pointer items-center gap-2 rounded-lg border px-3 py-2 text-sm ${pick.includes(t.key) ? "border-cyan-300/70 bg-cyan-400/10" : "border-violet-400/20 bg-white/5 hover:border-violet-400/50"}`}>
                    <input type="checkbox" checked={pick.includes(t.key)} onChange={() => toggle(t.key)} className="h-4 w-4 accent-[#1fa9a0]" />
                    {t.label}
                  </label>
                ))}
              </div>
              <div className="mt-3 grid gap-3 sm:grid-cols-2">
                <label className="block text-sm"><span className="mb-1 block text-violet-200/85">Amount per month (₹)</span>
                  <input inputMode="decimal" value={amount} onChange={(e) => setAmount(e.target.value.replace(/[^\d.]/g, ""))} placeholder="500" className="sf-input h-10 w-full" />
                </label>
                <label className="block text-sm"><span className="mb-1 block text-violet-200/85">Valid until (optional)</span>
                  <input type="date" min={today} value={until} onChange={(e) => setUntil(e.target.value)} className="sf-input h-10 w-full" />
                </label>
                <label className="block text-sm sm:col-span-2"><span className="mb-1 block text-violet-200/85">Note (optional)</span>
                  <input value={note} onChange={(e) => setNote(e.target.value)} maxLength={500} placeholder="Paid by UPI, Dec 2026" className="sf-input h-10 w-full" />
                </label>
              </div>
              <button type="button" onClick={approve} disabled={busy || !pick.length} className="sf-btn mt-3 flex w-full items-center justify-center gap-2 py-2.5">
                <Check className="h-4 w-4" /> {busy ? "Approving…" : `Approve ${pick.length || ""} tab${pick.length === 1 ? "" : "s"}`}
              </button>
            </>
          )}
        </div>
      </div>
 
      <div className="sf-panel p-4">
        <h3 className="mb-3 font-semibold">History</h3>
        {d.history.length === 0 && d.requests.filter((r) => r.status !== "pending").length === 0 ? <Empty text="No changes yet." /> : (
          <ul className="space-y-2 text-sm">
            {d.history.map((h) => (
              <li key={`g${h.id}`} className="flex flex-wrap items-start gap-2 border-b border-violet-400/10 pb-2">
                {h.action === "grant" ? <Badge tone="green">Turned on</Badge> : <Badge tone="red">Turned off</Badge>}
                <span className="min-w-0 flex-1">
                  {h.labels}
                  <span className="block text-xs text-violet-200/60">
                    {h.action === "grant" ? `${money(h.amount)}${h.valid_until ? ` · until ${dateText(h.valid_until)}` : ""} · ` : ""}
                    by {h.by_name ?? "system"}{h.note ? ` · ${h.note}` : ""}
                  </span>
                </span>
                <span className="text-xs text-violet-200/55">{dateText(h.created_at, true)}</span>
              </li>
            ))}
            {d.requests.filter((r) => r.status === "rejected").map((r) => (
              <li key={`r${r.id}`} className="flex flex-wrap items-start gap-2 border-b border-violet-400/10 pb-2">
                <Badge tone="slate">Request rejected</Badge>
                <span className="min-w-0 flex-1">{r.labels}{r.decision_note && <span className="block text-xs text-violet-200/60">{r.decision_note}</span>}</span>
                <span className="text-xs text-violet-200/55">{dateText(r.decided_at, true)}</span>
              </li>
            ))}
          </ul>
        )}
      </div>
 
      <Modal open={!!revoke} onClose={() => setRevoke(null)} title="Remove this tab?"
        footer={<>
          <button type="button" onClick={() => setRevoke(null)} className="sf-btn-ghost px-4 py-2 text-sm">Cancel</button>
          <button type="button" onClick={doRevoke} className="sf-btn px-4 py-2 text-sm">Remove tab</button>
        </>}>
        <p className="text-sm">{a.name} will see <b>{revoke?.label}</b> as locked straight away. You can turn it on again later.</p>
      </Modal>
      <Modal open={reject != null} onClose={() => setReject(null)} title="Reject this request?"
        footer={<>
          <button type="button" onClick={() => setReject(null)} className="sf-btn-ghost px-4 py-2 text-sm">Cancel</button>
          <button type="button" onClick={doReject} className="sf-btn px-4 py-2 text-sm">Reject</button>
        </>}>
        <label className="block text-sm"><span className="mb-1 block">Reason (the admin sees it)</span>
          <input value={rejectNote} onChange={(e) => setRejectNote(e.target.value)} maxLength={500} placeholder="Payment not received yet" className="sf-input h-10 w-full" />
        </label>
      </Modal>
    </div>
  );
}
 