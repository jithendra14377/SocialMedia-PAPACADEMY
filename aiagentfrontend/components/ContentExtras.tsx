"use client";
// The four extra tabs of the Content page: Templates, Brand Kit, AI Ideas and Bulk Create.
import { useCallback, useEffect, useState } from "react";
import { CheckCircle2, Lightbulb, Sparkles } from "lucide-react";
import { api } from "@/lib/api";
import { postTypeLabel, type PostType } from "@/lib/postTypes";
import { Ticking } from "./MakingPost";
import { PostTypePicker } from "./PostTypePicker";

export const TONES = ["Professional", "Friendly", "Playful", "Inspirational", "Bold", "Formal", "Warm"];
export const LANGS = ["English", "Hindi", "Telugu", "Tamil", "Kannada", "Malayalam", "Marathi", "Bengali", "Gujarati"];
const Bad = ({ text }: { text: string }) => (text ? <p role="alert" className="mt-3 rounded-lg bg-red-500/15 px-3 py-2 text-sm text-red-300">{text}</p> : null);

export type Kit = { phone: string; website: string; address: string; tone: string; language: string; note: string };

/** The lines a new post gets from the Brand Kit. */
export function kitLines(k: Kit | null): string[] {
  if (!k) return [];
  const facts = [k.phone && `phone ${k.phone}`, k.website && `website ${k.website}`, k.address && `address ${k.address}`].filter(Boolean);
  return [facts.length ? `Contact details, use them exactly as written: ${facts.join(", ")}.` : "", k.note ? `Brand note: ${k.note}` : ""].filter(Boolean);
}

type Template = { id: number; name: string; description?: string; category?: string; content_type?: string; post_format?: string };

export function TemplatesTab({ onUse }: { onUse: (id: number) => void }) {
  const [rows, setRows] = useState<Template[] | null>(null);
  const [err, setErr] = useState("");
  useEffect(() => { api<Template[]>("/templates").then(setRows).catch((e) => setErr((e as Error).message)); }, []);
  return (
    <section className="sf-panel p-5">
      <h2 className="text-lg font-bold">Templates</h2>
      <p className="mb-4 text-sm text-violet-200/70">Ready ideas from your admin. Press Use, change the words, then generate.</p>
      <Bad text={err} />
      {rows?.length === 0 && <p className="py-8 text-center text-sm text-violet-200/70">There are no templates yet. Your admin makes them in Workflows (Templates).</p>}
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
        {rows?.map((t) => (
          <div key={t.id} className="flex flex-col rounded-xl border border-violet-400/30 bg-white/5 p-4">
            <h3 className="font-semibold">{t.name}</h3>
            <p className="mt-1 flex-1 text-sm text-violet-200/75">{t.description || t.category}</p>
            <button type="button" onClick={() => onUse(t.id)} className="sf-btn mt-3 py-2 text-sm">Use this template</button>
          </div>
        ))}
      </div>
    </section>
  );
}

export function BrandTab({ kit, onSaved }: { kit: Kit | null; onSaved: (k: Kit) => void }) {
  const [k, setK] = useState<Kit | null>(kit);
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");
  const [seen, setSeen] = useState(kit);
  if (kit !== seen) { setSeen(kit); setK(kit); }
  if (!k) return <section className="sf-panel p-8 text-center text-sm">Loading…</section>;
  async function save() {
    if (!k) return;
    setErr(""); setMsg("");
    try { await api("/me/brand-kit", { method: "PUT", body: JSON.stringify(k) }); setMsg("Saved. Every new post uses these details."); onSaved(k); }
    catch (e) { setErr((e as Error).message); }
  }
  const text = (key: keyof Kit, label: string, hint: string) => (
    <label className="block text-xs text-violet-200/80">{label}
      <input value={k[key]} maxLength={300} placeholder={hint} onChange={(e) => setK({ ...k, [key]: e.target.value })} className="sf-input mt-1 h-10 w-full" />
    </label>
  );
  return (
    <section className="sf-panel max-w-3xl p-5">
      <h2 className="text-lg font-bold">Brand Kit</h2>
      <p className="mb-4 text-sm text-violet-200/70">These details go into every new post, so you never type them again.</p>
      <div className="grid gap-4 sm:grid-cols-2">
        {text("phone", "Phone number", "+91 98765 43210")}
        {text("website", "Website", "https://…")}
        {text("address", "Address", "Shop, street, city")}
        {text("note", "Anything the agent should always know", "Example: always mention free site visits")}
        <label className="block text-xs text-violet-200/80">Usual tone
          <select value={k.tone} onChange={(e) => setK({ ...k, tone: e.target.value })} className="sf-input mt-1 h-10 w-full">{TONES.map((t) => <option key={t}>{t}</option>)}</select>
        </label>
        <label className="block text-xs text-violet-200/80">Usual language
          <select value={k.language} onChange={(e) => setK({ ...k, language: e.target.value })} className="sf-input mt-1 h-10 w-full">{LANGS.map((t) => <option key={t}>{t}</option>)}</select>
        </label>
      </div>
      <Bad text={err} />
      {msg && <p role="status" className="mt-3 text-sm text-emerald-300">{msg}</p>}
      <button type="button" onClick={save} className="sf-btn mt-4 px-6 py-2.5 text-sm">Save brand kit</button>
    </section>
  );
}

export type Idea = { title: string; prompt: string; format: string; time: string; date: string };

export function useIdeas() {
  const [ideas, setIdeas] = useState<Idea[]>([]);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const find = useCallback(async (topic: string, count: number) => {
    setBusy(true); setErr("");
    try { setIdeas((await api<{ ideas: Idea[] }>("/content-ideas", { method: "POST", body: JSON.stringify({ topic, count }) })).ideas); }
    catch (e) { setErr((e as Error).message); }
    finally { setBusy(false); }
  }, []);
  return { ideas, busy, err, find };
}

export function IdeasTab({ onUse }: { onUse: (i: Idea) => void }) {
  const { ideas, busy, err, find } = useIdeas();
  const [topic, setTopic] = useState("");
  return (
    <section className="sf-panel p-5">
      <h2 className="flex items-center gap-2 text-lg font-bold"><Lightbulb className="h-5 w-5 text-amber-300" /> AI Ideas</h2>
      <p className="mb-4 text-sm text-violet-200/70">Ideas for your own business. Nothing is made until you choose one.</p>
      <form onSubmit={(e) => { e.preventDefault(); find(topic, 6); }} className="flex flex-wrap gap-2">
        <input value={topic} onChange={(e) => setTopic(e.target.value)} maxLength={300} placeholder="Topic (optional), for example: weekend offers" className="sf-input h-10 min-w-60 flex-1" />
        <button disabled={busy} className="sf-btn flex items-center gap-2 px-5 text-sm"><Sparkles className="h-4 w-4" /> {busy ? <>Thinking… <Ticking /></> : ideas.length ? "Other ideas" : "Give me ideas"}</button>
      </form>
      <Bad text={err} />
      <div className="mt-4 grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
        {ideas.map((i) => (
          <div key={i.prompt} className="flex flex-col rounded-xl border border-violet-400/30 bg-white/5 p-4">
            <h3 className="font-semibold">{i.title}</h3>
            <p className="mt-1 flex-1 text-sm text-violet-100/85">{i.prompt}</p>
            <button type="button" onClick={() => onUse(i)} className="sf-btn mt-3 py-2 text-sm">Use this idea</button>
          </div>
        ))}
      </div>
    </section>
  );
}

// The languages a voice-over can speak (the same keys as VOICE_LANGS in aiagentbackend/studio_tools.py)
export const VOICES: Record<string, string> = { Telugu: "te", Hindi: "hi", Tamil: "ta", Kannada: "kn", English: "en" };

/** voice: the voice language the user picked; without it the language of the brand kit is spoken. */
export function newPostForm(prompt: string, format: string, kit: Kit | null, at?: string, voice?: string): FormData {
  const fd = new FormData();
  const lines = [prompt.trim(), "", `Tone: ${kit?.tone || "Professional"}.`, ...kitLines(kit)];
  if (kit?.language && kit.language !== "English") lines.push(`Write all the text in ${kit.language}.`);
  fd.append("instruction", lines.join("\n"));
  fd.append("prompt", prompt.trim());
  fd.append("post_format", format);
  fd.append("voice_lang", voice ?? VOICES[kit?.language ?? "English"] ?? "");
  if (at) fd.append("schedule_at", at);
  return fd;
}

export function BulkTab({ kit, onMade }: { kit: Kit | null; onMade: () => void }) {
  const [text, setText] = useState("");
  const [format, setFormat] = useState<PostType | "">("");
  const [busy, setBusy] = useState(false);
  const [out, setOut] = useState<{ line: string; ok: boolean; note: string }[]>([]);
  const [voice, setVoice] = useState("");
  const movie = ["reel", "short", "video", "post"].includes(format);
  const lines = text.split("\n").map((l) => l.trim()).filter((l) => l.length >= 5);
  async function run() {
    setBusy(true); setOut([]);
    for (const line of lines) {
      try {
        await api("/jobs", { method: "POST", body: newPostForm(line, format, kit, undefined, movie ? voice : undefined) });
        setOut((o) => [...o, { line, ok: true, note: "In the queue" }]);
      } catch (e) {
        setOut((o) => [...o, { line, ok: false, note: (e as Error).message }]);
        break;       // a limit or a warning: the next lines would only repeat it
      }
    }
    setBusy(false); onMade();
  }
  return (
    <section className="sf-panel p-5">
      <h2 className="text-lg font-bold">Bulk Create</h2>
      <p className="mb-3 text-sm text-violet-200/70">Write one post idea on each line. They wait in a queue and are made one after another. Each one uses today&apos;s credits.</p>
      <textarea value={text} onChange={(e) => setText(e.target.value)} rows={7} placeholder={"Our new villas in Kokapet\nOur site visit weekend\nHow we help with home loans"} className="sf-input w-full" />
      <div className="mt-3 max-w-2xl"><PostTypePicker label="Every line becomes a" value={format} onChange={setFormat} /></div>
      {movie && (
        <label className="mt-3 flex items-center gap-2 text-sm">Voice language
          <select value={voice} onChange={(e) => setVoice(e.target.value)} className="sf-input h-9 w-auto">
            <option value="">Choose…</option>{Object.entries(VOICES).map(([l, k]) => <option key={k} value={k}>{l}</option>)}
          </select>
        </label>
      )}
      <div className="mt-3 flex flex-wrap items-center gap-2">
        <button type="button" onClick={run} disabled={busy || !format || (movie && !voice) || !lines.length || lines.length > 10} className="sf-btn px-6 py-2.5 text-sm">{busy ? <>Sending… <Ticking /></> : !format ? "Choose the type first" : movie && !voice ? "Choose the voice language" : `Make ${lines.length} post${lines.length === 1 ? "" : "s"} (${postTypeLabel(format)})`}</button>
        {lines.length > 10 && <span className="text-sm text-amber-200">Use at most 10 lines at a time.</span>}
      </div>
      <ul className="mt-4 space-y-1.5 text-sm">
        {out.map((o, i) => (
          <li key={i} className={o.ok ? "text-emerald-300" : "text-red-300"}>{o.ok && <CheckCircle2 className="mr-1 inline h-4 w-4" />}{o.line}: {o.note}</li>
        ))}
      </ul>
    </section>
  );
}
