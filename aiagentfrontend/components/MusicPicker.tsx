"use client";
// Background music for the video. The app finds the content type from the user's choice or words and shows the tracks that suit it.
// The user listens and picks one, or leaves the choice to the agent.
import { useEffect, useMemo, useRef, useState } from "react";
import { Check, Music, Pause, Play } from "lucide-react";
import { api } from "@/lib/api";

type Track = { id: string; label: string; own: boolean; ai?: boolean; types?: string[]; style?: string };
type Kind = { type: string; found: boolean; types: { key: string; label: string }[]; styles?: { key: string; label: string }[] };

export function MusicPicker({ value, onChange, contentType, prompt }: { value: string; onChange: (id: string) => void; contentType: string; prompt: string }) {
  const [list, setList] = useState<Track[]>([]);
  const [kind, setKind] = useState<Kind | null>(null);
  const [mine, setMine] = useState<{ type: string; from: string } | null>(null);      // the type the user switched to, until the content type changes
  const [playing, setPlaying] = useState("");
  const [style, setStyle] = useState("");
  const player = useRef<HTMLAudioElement>(null);
  const on = value !== "none";
  useEffect(() => { api<Track[]>("/music").then(setList).catch(() => {}); }, []);
  useEffect(() => {
    if (!on) return;
    let live = true;
    const t = setTimeout(() => {
      api<Kind>("/music/type", { method: "POST", body: JSON.stringify({ content_type: contentType, prompt }) }).then((k) => { if (live) setKind(k); }).catch(() => {});
    }, 400);
    return () => { live = false; clearTimeout(t); };
  }, [contentType, prompt, on]);

  const from = `${contentType}|${kind?.type ?? ""}`;
  const type = mine && mine.from === from ? mine.type : kind?.type ?? "";
  const shown = useMemo(() => {
    const at = (t: Track) => t.types?.indexOf(type) ?? -1;
    const own = list.filter((t) => t.own), fit = list.filter((t) => !t.own && !t.ai && (!type || at(t) >= 0) && (!style || t.style === style));
    return [...own, ...(type ? fit.sort((a, b) => at(a) - at(b)) : fit)];
  }, [list, type, style]);
  const ai = list.filter((t) => t.ai);
  const picked = list.find((t) => t.id === value);
  const name = kind?.types.find((t) => t.key === type)?.label;

  function listen(id: string) {
    const p = player.current;
    if (!p) return;
    if (playing === id) { p.pause(); return; }
    p.src = `/api/music/${encodeURIComponent(id)}/file`;
    setPlaying(id);
    p.play().catch(() => setPlaying((x) => (x === id ? "" : x)));
  }
  function pick(id: string) { onChange(id); }

  const row = (id: string, label: string, note = "", canPlay = true) => (
    <li key={id || "auto"} className={`flex items-center gap-2 rounded-lg border px-2 py-1.5 ${value === id ? "border-fuchsia-400 bg-fuchsia-500/15" : "border-violet-400/20 bg-white/5"}`}>
      {canPlay ? (
        <button type="button" onClick={() => listen(id)} aria-label={playing === id ? `Stop ${label}` : `Listen to ${label}`}
          className="grid h-7 w-7 shrink-0 place-items-center rounded-full border border-violet-400/50 hover:bg-white/10">
          {playing === id ? <Pause className="h-3.5 w-3.5" /> : <Play className="h-3.5 w-3.5" />}
        </button>
      ) : <span className="grid h-7 w-7 shrink-0 place-items-center"><Music className="h-3.5 w-3.5 text-purple-300" /></span>}
      <button type="button" onClick={() => pick(id)} aria-pressed={value === id} className="flex min-w-0 flex-1 items-center justify-between gap-2 text-left">
        <span className="truncate">{label}{note && <span className="text-violet-200/60"> {note}</span>}</span>
        {value === id ? <Check className="h-4 w-4 shrink-0 text-emerald-400" /> : <span className="shrink-0 text-xs text-violet-200/70">Use</span>}
      </button>
    </li>
  );

  return (
    <div className="w-full">
      <label className="inline-flex cursor-pointer items-center gap-2"><Music className="h-4 w-4 text-purple-300" /> Background music
        <input type="checkbox" checked={on} onChange={(e) => { if (!e.target.checked) player.current?.pause(); onChange(e.target.checked ? "" : "none"); }} className="h-4 w-4 accent-cyan-400" />
      </label>
      {on && (
        <div className="mt-2 rounded-xl border border-violet-400/30 bg-white/5 p-3">
          <div className="mb-2 flex flex-wrap items-center gap-2">
            <label className="flex items-center gap-2">Music for
              <select value={type} onChange={(e) => setMine({ type: e.target.value, from })} className="sf-input h-8 w-auto max-w-full px-2">
                <option value="">All content types</option>
                {kind?.types.map((t) => <option key={t.key} value={t.key}>{t.label}</option>)}
              </select>
            </label>
            <label className="flex items-center gap-2">Style
              <select value={style} onChange={(e) => setStyle(e.target.value)} className="sf-input h-8 w-auto max-w-full px-2">
                <option value="">All styles</option>
                {kind?.styles?.map((t) => <option key={t.key} value={t.key}>{t.label}</option>)}
              </select>
            </label>
            <span className="text-xs text-violet-200/70">
              {type ? `${shown.length} tracks for ${name}${kind?.found && type === kind.type ? ", found from your words" : ""}` : "Write your idea or choose a content type to see the tracks that suit it."}
            </span>
          </div>
          <ul aria-label="Background tracks" className="grid max-h-64 gap-1.5 overflow-y-auto pr-1 grid-cols-[repeat(auto-fill,minmax(15rem,1fr))]">
            {row("", "Agent chooses", "(best fit for your post)", false)}
            {picked && !picked.ai && !shown.includes(picked) && row(picked.id, picked.label, picked.own ? "(yours)" : "")}
            {shown.map((t) => row(t.id, t.label, t.own ? "(yours)" : ""))}
            {shown.length === 0 && <li className="px-2 py-1.5 text-violet-200/70">No track of this style for this content type. Choose All styles or All content types.</li>}
            {ai.map((t) => row(t.id, t.label, "(made for this video)", false))}
          </ul>
        </div>
      )}
      <audio ref={player} preload="none" onPause={() => setPlaying("")} onEnded={() => setPlaying("")} />
    </div>
  );
}
