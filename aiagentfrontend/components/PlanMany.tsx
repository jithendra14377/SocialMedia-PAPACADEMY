"use client";
// Two calendar tools: "Bulk schedule" gives many posts a date at once, "AI plan" fills the coming days with ideas.
import { useState } from "react";
import { api } from "@/lib/api";
import { newPostForm, useIdeas, type Kit } from "./ContentExtras";
import { Dialog } from "./Dialog";
import { Ticking } from "./MakingPost";
import { PLACES, dayKey, goodTime } from "./PlanDialog";

const Err = ({ text }: { text: string }) => (text ? <p role="alert" className="mt-3 rounded-lg bg-red-500/15 px-3 py-2 text-sm text-red-300">{text}</p> : null);

export function BulkDialog({ posts, onClose, onDone }: { posts: { id: number; title: string; status: string }[]; onClose: () => void; onDone: (t: string) => void }) {
  const [day] = useState(() => { const d = new Date(); d.setDate(d.getDate() + 1); return d; });
  const [ids, setIds] = useState<number[]>([]);
  const [date, setDate] = useState(dayKey(day));
  const [time, setTime] = useState(goodTime(day));
  const [every, setEvery] = useState(24);
  const [place, setPlace] = useState("all");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  async function save() {
    setBusy(true); setErr("");
    try {
      const r = await api<{ count: number }>("/calendar/bulk", { method: "POST", body: JSON.stringify({ job_ids: ids, first_at: new Date(`${date}T${time}`).toISOString(), every_hours: every, platform: place }) });
      onDone(`${r.count} post${r.count === 1 ? "" : "s"} planned. Each one goes out at its time when your admin has approved it.`);
    } catch (e) { setErr((e as Error).message); }
    finally { setBusy(false); }
  }
  return (
    <Dialog title="Bulk schedule" wide onClose={onClose}>
      <p className="mb-2 text-sm text-violet-200/80">Tick the posts in the order they should go out.</p>
      <div className="max-h-64 space-y-1.5 overflow-y-auto">
        {!posts.length && <p className="py-6 text-center text-sm">You have no post without a date.</p>}
        {posts.map((p) => (
          <label key={p.id} className="flex cursor-pointer items-center gap-3 rounded-lg border border-violet-400/20 bg-white/5 px-3 py-2 text-sm">
            <input type="checkbox" checked={ids.includes(p.id)} onChange={(e) => setIds(e.target.checked ? [...ids, p.id] : ids.filter((x) => x !== p.id))} className="h-4 w-4 accent-cyan-400" />
            <span className="min-w-0 flex-1 truncate">{p.title}</span>
            <span className="text-xs text-violet-200/70">{ids.includes(p.id) ? `number ${ids.indexOf(p.id) + 1}` : p.status}</span>
          </label>
        ))}
      </div>
      <div className="mt-4 grid gap-3 sm:grid-cols-4">
        <label className="block text-xs text-violet-200/80">First date<input type="date" value={date} min={dayKey(new Date())} onChange={(e) => setDate(e.target.value)} className="sf-input mt-1 h-10 w-full" /></label>
        <label className="block text-xs text-violet-200/80">Time<input type="time" value={time} onChange={(e) => setTime(e.target.value)} className="sf-input mt-1 h-10 w-full" /></label>
        <label className="block text-xs text-violet-200/80">Then one every
          <select value={every} onChange={(e) => setEvery(Number(e.target.value))} className="sf-input mt-1 h-10 w-full">{[[3, "3 hours"], [6, "6 hours"], [12, "12 hours"], [24, "day"], [48, "2 days"], [168, "week"]].map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select>
        </label>
        <label className="block text-xs text-violet-200/80">Post on
          <select value={place} onChange={(e) => setPlace(e.target.value)} className="sf-input mt-1 h-10 w-full">{PLACES.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select>
        </label>
      </div>
      <Err text={err} />
      <button type="button" onClick={save} disabled={busy || !ids.length || !date || !time} className="sf-btn mt-4 w-full py-2.5 text-sm">{busy ? "Saving…" : `Schedule ${ids.length} post${ids.length === 1 ? "" : "s"}`}</button>
    </Dialog>
  );
}

export function AiPlanDialog({ kit, onClose, onDone }: { kit: Kit | null; onClose: () => void; onDone: (t: string) => void }) {
  const { ideas, busy, err, find } = useIdeas();
  const [topic, setTopic] = useState("");
  const [count, setCount] = useState(5);
  const [skip, setSkip] = useState<string[]>([]);
  const [when, setWhen] = useState<Record<string, string>>({});
  const [saving, setSaving] = useState(false);
  const [bad, setBad] = useState("");
  const chosen = ideas.filter((i) => !skip.includes(i.prompt));
  const at = (i: { prompt: string; date: string; time: string }) => when[i.prompt] ?? `${i.date}T${i.time}`;
  async function make() {
    setSaving(true); setBad("");
    let n = 0;
    try {
      for (const i of chosen) {
        await api("/jobs", { method: "POST", body: newPostForm(i.prompt, i.format, kit, new Date(at(i)).toISOString()) });
        n += 1;
        setSkip((s) => [...s, i.prompt]);
      }
      onDone(`${n} posts are being made and have their dates. Check each one and send it for approval.`);
    } catch (e) { setBad(`${n ? `${n} started. ` : ""}${(e as Error).message}`); }
    finally { setSaving(false); }
  }
  return (
    <Dialog title="AI content plan" wide onClose={onClose}>
      <p className="mb-3 text-sm text-violet-200/80">The agent suggests one post a day for your business. Nothing is made until you press the last button.</p>
      <div className="flex flex-wrap gap-2">
        <input value={topic} onChange={(e) => setTopic(e.target.value)} placeholder="Topic (optional)" maxLength={300} className="sf-input h-10 min-w-48 flex-1" />
        <select aria-label="Days" value={count} onChange={(e) => setCount(Number(e.target.value))} className="sf-input h-10 w-auto">{[3, 5, 7, 10].map((n) => <option key={n} value={n}>{n} days</option>)}</select>
        <button type="button" onClick={() => { setSkip([]); setWhen({}); find(topic, count); }} disabled={busy} className="sf-btn px-5 text-sm">{busy ? <>Thinking… <Ticking /></> : "Suggest a plan"}</button>
      </div>
      <div className="mt-3 max-h-80 space-y-2 overflow-y-auto">
        {ideas.map((i) => (
          <label key={i.prompt} className="flex items-start gap-3 rounded-lg border border-violet-400/20 bg-white/5 p-3 text-sm">
            <input type="checkbox" checked={!skip.includes(i.prompt)} onChange={(e) => setSkip(e.target.checked ? skip.filter((x) => x !== i.prompt) : [...skip, i.prompt])} className="mt-1 h-4 w-4 accent-cyan-400" />
            <span className="min-w-0 flex-1"><b>{i.title}</b><br /><span className="text-violet-100/85">{i.prompt}</span></span>
            <input type="datetime-local" aria-label={`Date for ${i.title}`} value={at(i)} onChange={(e) => setWhen({ ...when, [i.prompt]: e.target.value })} className="sf-input h-9 w-48 px-2 text-xs" />
          </label>
        ))}
      </div>
      <Err text={err || bad} />
      {ideas.length > 0 && <button type="button" onClick={make} disabled={saving || !chosen.length} className="sf-btn mt-4 w-full py-2.5 text-sm">{saving ? "Starting…" : `Make and schedule ${chosen.length} post${chosen.length === 1 ? "" : "s"} (uses today's credits)`}</button>}
    </Dialog>
  );
}
