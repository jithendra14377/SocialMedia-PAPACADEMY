"use client";
// Help & Support for normal users: open a ticket, talk to the support team, rate the help.
import { useEffect, useState } from "react";
import { LifeBuoy, Plus, Send, Star } from "lucide-react";
import {
  Empty, ErrorNote, Field, Modal, PageHeader, StatusBadge, dateText, send, title, useApi, useFlash,
} from "@/components/admin/kit";
import { timeAgo } from "@/lib/format";
 
type Ticket = { id: number; code: string; subject: string; category: string; priority: string; status: string; rating: number | null; created_at: string; updated_at: string; messages: number };
type Detail = Ticket & { messages: { id: number; author_kind: "user" | "admin"; body: string; created_at: string; author: string }[] };
const CATEGORIES = ["general", "technical", "billing", "account", "content", "integration", "feature_request"];
 
export default function SupportPage() {
  const flash = useFlash();
  const list = useApi<Ticket[]>("/support/tickets", 20000);
  const [open, setOpen] = useState<number | null>(null);
  const detail = useApi<Detail>(open ? `/support/tickets/${open}` : null, 15000);
  const [creating, setCreating] = useState(false);
  const [form, setForm] = useState({ subject: "", category: "general", priority: "medium", message: "" });
  const [reply, setReply] = useState("");
  const [busy, setBusy] = useState(false);
 
  useEffect(() => {
    if (new URLSearchParams(window.location.search).get("new") === "upgrade") {
      setForm({ subject: "I want to upgrade my plan", category: "billing", priority: "medium", message: "Please upgrade my plan to: " });
      setCreating(true);
    }
  }, []);
  useEffect(() => { if (!open && list.data?.length) setOpen(list.data[0]!.id); }, [list.data, open]);
 
  async function create() {
    setBusy(true);
    try {
      const r = await send<{ id: number }>("/support/tickets", "POST", form);
      setCreating(false); setForm({ subject: "", category: "general", priority: "medium", message: "" });
      await list.reload(); setOpen(r.id); flash.ok("Ticket sent. We will reply here.");
    } catch (e) { flash.fail(e); } finally { setBusy(false); }
  }
  async function act(path: string, body?: unknown, msg?: string) {
    if (!open) return;
    setBusy(true);
    try { await send(`/support/tickets/${open}${path}`, "POST", body); await Promise.all([detail.reload(), list.reload()]); if (msg) flash.ok(msg); }
    catch (e) { flash.fail(e); } finally { setBusy(false); }
  }
 
  const d = detail.data;
  return (
    <div className="pb-4">
      {flash.node}
      <PageHeader title="Help & Support" subtitle="Ask the PAPACADEMY Social Media team anything. Replies show up here and in the bell."
        actions={<button type="button" onClick={() => setCreating(true)} className="sf-btn inline-flex h-10 items-center gap-2 px-4 text-sm"><Plus className="h-4 w-4" /> New Ticket</button>} />
      <ErrorNote text={list.error} />
      <div className="grid gap-4 lg:grid-cols-[360px_1fr]">
        <section className="sf-panel p-2">
          {list.data?.length === 0 && <Empty text="No tickets yet. Click New Ticket if you need help." />}
          <ul className="space-y-1">
            {list.data?.map((t) => (
              <li key={t.id}>
                <button type="button" onClick={() => setOpen(t.id)}
                  className={`w-full rounded-xl px-3 py-2.5 text-left transition ${open === t.id ? "bg-purple-500/15 ring-1 ring-purple-400/40" : "hover:bg-white/5"}`}>
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs text-violet-200/70">{t.code}</span><StatusBadge status={t.status} />
                  </div>
                  <div className="mt-1 truncate text-sm font-medium">{t.subject}</div>
                  <div className="mt-0.5 text-xs text-violet-200/60">{title(t.category)} · updated {timeAgo(t.updated_at)}</div>
                </button>
              </li>
            ))}
          </ul>
        </section>
 
        <section className="sf-panel flex min-h-[420px] flex-col p-4">
          {!d ? <Empty text={open ? "Loading…" : "Pick a ticket to see the conversation."} /> : (
            <>
              <div className="mb-3 flex flex-wrap items-start justify-between gap-2 border-b border-violet-400/15 pb-3">
                <div>
                  <div className="text-xs text-violet-200/70">{d.code} · {title(d.category)} · {title(d.priority)} priority</div>
                  <h2 className="text-lg font-semibold">{d.subject}</h2>
                  <div className="text-xs text-violet-200/60">Opened {dateText(d.created_at, true)}</div>
                </div>
                <div className="flex items-center gap-2">
                  <StatusBadge status={d.status} />
                  {d.status !== "closed" && <button type="button" disabled={busy} onClick={() => act("/close", undefined, "Ticket closed.")} className="sf-btn-ghost h-8 px-3 text-xs">Close ticket</button>}
                </div>
              </div>
              <div className="flex-1 space-y-3 overflow-y-auto pr-1">
                {d.messages.map((m) => (
                  <div key={m.id} className={`flex ${m.author_kind === "user" ? "justify-end" : "justify-start"}`}>
                    <div className={`max-w-[80%] rounded-2xl px-4 py-2.5 text-sm ${m.author_kind === "user" ? "bg-purple-500/20" : "border border-violet-400/20 bg-white/5"}`}>
                      <div className="mb-1 text-xs text-violet-200/70">{m.author_kind === "admin" ? `${m.author} · Support team` : "You"} · {timeAgo(m.created_at)}</div>
                      <p className="whitespace-pre-wrap">{m.body}</p>
                    </div>
                  </div>
                ))}
              </div>
              {(d.status === "resolved" || d.status === "closed") && (
                <div className="mt-3 flex flex-wrap items-center gap-2 rounded-xl border border-fuchsia-400/30 bg-fuchsia-400/10 px-3 py-2 text-sm">
                  <span>{d.rating ? "Thanks for rating:" : "How was our help?"}</span>
                  {[1, 2, 3, 4, 5].map((n) => (
                    <button key={n} type="button" aria-label={`${n} star${n > 1 ? "s" : ""}`} disabled={busy}
                      onClick={() => act("/rate", { rating: n }, "Thanks for the rating!")}>
                      <Star className={`h-5 w-5 ${n <= (d.rating ?? 0) ? "fill-fuchsia-400 text-fuchsia-400" : "text-violet-200/50"}`} />
                    </button>
                  ))}
                </div>
              )}
              {d.status !== "closed" && (
                <form className="mt-3 flex gap-2" onSubmit={(e) => { e.preventDefault(); if (reply.trim()) act("/messages", { body: reply.trim() }).then(() => setReply("")); }}>
                  <input value={reply} onChange={(e) => setReply(e.target.value)} placeholder="Write a reply…" className="sf-input h-11" maxLength={5000} />
                  <button type="submit" disabled={busy || !reply.trim()} className="sf-btn inline-flex h-11 items-center gap-2 px-4 text-sm"><Send className="h-4 w-4" /> Send</button>
                </form>
              )}
            </>
          )}
        </section>
      </div>
 
      <Modal open={creating} onClose={() => setCreating(false)} title="New support ticket"
        footer={<>
          <button type="button" onClick={() => setCreating(false)} className="sf-btn-ghost h-10 px-4 text-sm">Cancel</button>
          <button type="button" disabled={busy || form.subject.trim().length < 3 || form.message.trim().length < 5} onClick={create} className="sf-btn h-10 px-4 text-sm">Send ticket</button>
        </>}>
        <div className="space-y-3">
          <Field label="Subject"><input className="sf-input" value={form.subject} maxLength={200} onChange={(e) => setForm({ ...form, subject: e.target.value })} /></Field>
          <div className="grid grid-cols-2 gap-3">
            <Field label="Category">
              <select className="sf-input" value={form.category} onChange={(e) => setForm({ ...form, category: e.target.value })}>
                {CATEGORIES.map((c) => <option key={c} value={c}>{title(c)}</option>)}
              </select>
            </Field>
            <Field label="Priority">
              <select className="sf-input" value={form.priority} onChange={(e) => setForm({ ...form, priority: e.target.value })}>
                {["low", "medium", "high", "critical"].map((c) => <option key={c} value={c}>{title(c)}</option>)}
              </select>
            </Field>
          </div>
          <Field label="Describe the problem"><textarea className="sf-input" rows={5} maxLength={5000} value={form.message} onChange={(e) => setForm({ ...form, message: e.target.value })} /></Field>
          <p className="flex items-center gap-2 text-xs text-violet-200/65"><LifeBuoy className="h-4 w-4" /> The support team gets a notification right away.</p>
        </div>
      </Modal>
    </div>
  );
}
 