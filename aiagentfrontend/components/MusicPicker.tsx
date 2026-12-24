"use client";
// Background music for the video: the agent chooses, or the user listens and picks a track.
import { useEffect, useRef, useState } from "react";
import { Music, Pause, Play } from "lucide-react";
import { api } from "@/lib/api";

type Track = { id: string; label: string; own: boolean; ai?: boolean };

export function MusicPicker({ value, onChange }: { value: string; onChange: (id: string) => void }) {
  const [list, setList] = useState<Track[]>([]);
  const [playing, setPlaying] = useState(false);
  const player = useRef<HTMLAudioElement>(null);
  useEffect(() => { api<Track[]>("/music").then(setList).catch(() => {}); }, []);
  const track = value && value !== "none" && !value.startsWith("ai:") ? value : "";
  function listen() {
    const p = player.current;
    if (!p) return;
    if (p.paused) p.play().catch(() => setPlaying(false)); else p.pause();
  }
  return (
    <div className="flex items-center gap-2">
      <Music className="h-4 w-4 text-purple-300" />
      <label className="flex items-center gap-2">Music
        <select value={value} onChange={(e) => { player.current?.pause(); onChange(e.target.value); }} className="sf-input h-8 w-auto px-2">
          <option value="">Agent chooses</option>
          {list.map((t) => <option key={t.id} value={t.id}>{t.label}{t.own ? " (yours)" : ""}</option>)}
          <option value="none">No music</option>
        </select>
      </label>
      {track && (
        <>
          <button type="button" onClick={listen} aria-label={playing ? "Stop the music" : "Listen to the music"}
            className="grid h-7 w-7 place-items-center rounded-full border border-violet-400/50 hover:bg-white/10">
            {playing ? <Pause className="h-3.5 w-3.5" /> : <Play className="h-3.5 w-3.5" />}
          </button>
          <audio ref={player} src={`/api/music/${encodeURIComponent(track)}/file`} preload="none"
            onPlay={() => setPlaying(true)} onPause={() => setPlaying(false)} onEnded={() => setPlaying(false)} />
        </>
      )}
    </div>
  );
}
