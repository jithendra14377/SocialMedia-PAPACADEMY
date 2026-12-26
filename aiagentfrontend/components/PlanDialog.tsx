"use client";
// Opened by a click on a calendar day: give a post you already made this date and time, or make a new one for it.
import { useState } from "react";
import { CalendarDays, Plus } from "lucide-react";
import { api } from "@/lib/api";
import type { PostType } from "@/lib/postTypes";
import { newPostForm, type Kit } from "./ContentExtras";
import { Dialog } from "./Dialog";
import { GoodTimes } from "./GoodTimes";
import { MediaPlan, needsVoiceLanguage, type Plan } from "./MediaPlan";
import { PostTypePicker } from "./PostTypePicker";

export const PLACES = [["all", "All my accounts"], ["instagram", "Instagram"], ["facebook", "Facebook"], ["youtube", "YouTube"], ["linkedin", "LinkedIn"], ["x", "X (Twitter)"], ["tiktok", "TikTok"]] as const;
const pad = (n: number) => String(n).padStart(2, "0");
export const dayKey = (d: Date) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;

/** 10:00, or the next full hour when the day is today and 10:00 has passed. */
export function goodTime(day: Date) {
  const now = new Date();
  if (dayKey(day) !== dayKey(now) || now.getHours() < 9) return "10:00";
  return now.getHours() >= 23 ? "23:59" : `${pad(now.getHours() + 1)}:00`;
}

export function PlanDialog({ day, posts, kit, first, onClose, onDone }: {
  day: Date; posts: { id: number; title: string; status: string }[]; kit: Kit | null; first?: number;
  onClose: () => void; onDone: (text: string) => void;
}) {
  const [mode, setMode] = useState<"old" | "new">(posts.length ? "old" : "new");
  const [id, setId] = useState(first ?? posts[0]?.id ?? 0);
  const [date, setDate] = useState(dayKey(day));
  const [time, setTime] = useState(goodTime(day));
  const [place, setPlace] = useState("all");
  const [prompt, setPrompt] = useState("");
  const [format, setFormat] = useState<PostType | "">("");
  const [plan, setPlan] = useState<Plan | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");

  async function save() {
    const at = new Date(`${date}T${time}`);
    if (isNaN(at.getTime()) || at.getTime() < Date.now() + 30_000) { setErr("Choose a time in the future."); return; }
    setBusy(true); setErr("");
    try {
      if (mode === "old") {
        const r = await api<{ waiting_for_approval: boolean }>(`/jobs/${id}/schedule`, { method: "PUT", body: JSON.stringify({ scheduled_at: at.toISOString(), platform: place }) });
        onDone(r.waiting_for_approval ? "Planned. It goes out at that time when your admin has approved it." : "Scheduled. It goes out at that time.");
      } else {
        const fd = newPostForm(prompt, format, kit, at.toISOString());
        if (plan) fd.append("options", JSON.stringify(plan));
        const j = await api<{ id: number }>("/jobs", { method: "POST", body: fd });
        if (place !== "all") await api(`/jobs/${j.id}/schedule`, { method: "PUT", body: JSON.stringify({ scheduled_at: at.toISOString(), platform: place }) }).catch(() => {});
        onDone("The agent is making your post for that day. When it is ready, check it and send it for approval.");
      }
    } catch (e) { setErr((e as Error).message); }
    finally { setBusy(false); }
  }

  const tab = (m: "old" | "new", label: string) => (
    <button type="button" aria-pressed={mode === m} onClick={() => { setMode(m); setErr(""); }} className={`flex-1 rounded-lg px-3 py-2 text-sm ${mode === m ? "sf-nav-active text-white" : "bg-white/5 hover:bg-white/10"}`}>{label}</button>
  );
  return (
    <Dialog title={`Schedule a post for ${day.toLocaleDateString("en-GB", { weekday: "long", day: "numeric", month: "long" })}`} wide onClose={onClose}>
      <div className="mb-4 flex gap-2">{tab("old", `A post I already made (${posts.length})`)}{tab("new", "Make a new post")}</div>
      {mode === "old" ? (
        posts.length ? (
          <label className="block text-xs text-violet-200/80">Post
            <select value={id} onChange={(e) => setId(Number(e.target.value))} className="sf-input mt-1 h-10 w-full">
              {posts.map((p) => <option key={p.id} value={p.id}>POST-{100000 + p.id} · {p.title.slice(0, 70)} ({p.status})</option>)}
            </select>
          </label>
        ) : <p className="rounded-lg bg-white/5 px-3 py-4 text-center text-sm">You have no post without a date. Choose “Make a new post”.</p>
      ) : (
        <>
          <label className="block text-xs text-violet-200/80">What should the post be about?
            <textarea autoFocus value={prompt} onChange={(e) => setPrompt(e.target.value)} rows={3} maxLength={4000} placeholder="Example: our weekend offer on villas" className="sf-input mt-1 w-full" />
          </label>
          <div className="mt-3"><PostTypePicker value={format} onChange={setFormat} /></div>
          <MediaPlan prompt={prompt} format={format} contentType="auto" plan={plan} onPlan={setPlan} />
        </>
      )}
      <div className="mt-4 grid gap-3 sm:grid-cols-3">
        <label className="block text-xs text-violet-200/80">Date<input type="date" min={dayKey(new Date())} value={date} onChange={(e) => setDate(e.target.value)} className="sf-input mt-1 h-10 w-full" /></label>
        <label className="block text-xs text-violet-200/80">Time<input type="time" value={time} onChange={(e) => setTime(e.target.value)} className="sf-input mt-1 h-10 w-full" /></label>
        <label className="block text-xs text-violet-200/80">Post on
          <select value={place} onChange={(e) => setPlace(e.target.value)} className="sf-input mt-1 h-10 w-full">{PLACES.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select>
        </label>
      </div>
      <GoodTimes jobId={mode === "old" ? id : 0} day={date > dayKey(new Date()) ? date : ""} onPick={(d) => { setDate(dayKey(d)); setTime(`${pad(d.getHours())}:${pad(d.getMinutes())}`); }} />
      {err && <p role="alert" className="mt-3 rounded-lg bg-red-500/15 px-3 py-2 text-sm text-red-300">{err}</p>}
      <div className="mt-5 flex justify-end gap-2">
        <button type="button" onClick={onClose} className="rounded-xl border border-violet-400/40 px-4 py-2 text-sm hover:bg-white/10">Cancel</button>
        <button type="button" onClick={save} disabled={busy || (mode === "old" ? !id : !format || prompt.trim().length < 5 || needsVoiceLanguage(plan))} className="sf-btn flex items-center gap-2 px-5 py-2 text-sm">
          {mode === "old" ? <CalendarDays className="h-4 w-4" /> : <Plus className="h-4 w-4" />} {busy ? "Saving…" : mode === "old" ? "Schedule this post" : needsVoiceLanguage(plan) ? "Choose the voice language" : "Make and schedule"}
        </button>
      </div>
    </Dialog>
  );
}
