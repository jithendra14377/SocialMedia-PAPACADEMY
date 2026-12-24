"use client";
// Why the famous posts are famous, and where our own post is behind. Filled by aiagentbackend/viral_study.py.
import { Eye, GraduationCap, Loader2, RefreshCw } from "lucide-react";

type Seen = Record<string, string | string[]> | null;
export type Study = {
  status?: "running" | "ready" | "failed"; error?: string; why?: string[];
  behind?: { point: string; famous: string; ours: string; fix: string }[];
  lessons?: Record<string, string[]>; better?: { opening?: string; idea?: string };
  posts?: { platform: string; title: string; url: string; views: number; likes_per_1000: number; views_per_day: number; seen: Seen }[];
  watched?: number; ours?: boolean; ideas?: string[];
};
const AREA: [string, string][] = [["video", "Video"], ["picture", "Pictures"], ["text", "Text"], ["sound", "Sound"]];
const short = new Intl.NumberFormat("en", { notation: "compact", maximumFractionDigits: 1 });

export function ViralStudy({ study, ticked, onStudy }: { study: Study; ticked: number; onStudy: () => void }) {
  if (!study.status) return (
    <section className="sf-panel flex flex-wrap items-center justify-between gap-3 p-4">
      <p className="text-sm">These posts were not studied yet.</p>
      <button type="button" onClick={onStudy} className="sf-btn px-4 py-2 text-sm">Study why they are famous</button>
    </section>
  );
  return (
    <section aria-label="Why they are famous" className="sf-panel p-4">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <h2 className="flex items-center gap-2 text-lg font-bold"><GraduationCap className="h-5 w-5 text-cyan-300" /> Why these posts are famous</h2>
        {study.status !== "running" && (
          <button type="button" onClick={onStudy} className="flex items-center gap-1.5 rounded-lg border border-violet-400/40 bg-white/5 px-3 py-1.5 text-xs hover:bg-white/10">
            <RefreshCw className="h-3.5 w-3.5" /> {ticked ? `Study the ${Math.min(3, ticked)} ticked` : "Study again"}
          </button>
        )}
      </div>
      {study.status === "running" && (
        <p className="flex items-center gap-3 py-4 text-sm text-violet-200/80"><Loader2 className="h-5 w-5 animate-spin" /> The agent is watching the most viewed posts and comparing them with yours. This takes about a minute. You can watch them below in the meantime.</p>
      )}
      {study.status === "failed" && <p className="text-sm text-red-300">{study.error}</p>}
      {study.status === "ready" && (
        <div className="space-y-4 text-sm">
          <p className="text-xs text-violet-200/70">
            {study.watched ? `The agent watched ${study.watched} video${study.watched === 1 ? "" : "s"}` : study.posts?.length ? "The videos could not be watched, so this comes from their titles and numbers" : "No live post was found, so this is general advice"}
            {study.ours ? " and your own post." : "."}
          </p>
          {!!study.posts?.length && (
            <ul className="flex flex-wrap gap-2 text-xs">
              {study.posts.map((p) => (
                <li key={p.url} className="flex max-w-full items-center gap-1.5 rounded-lg bg-white/5 px-2 py-1">
                  <Eye className="h-3.5 w-3.5 shrink-0 text-cyan-200" /><span className="truncate">{p.title}</span>
                  <span className="shrink-0 text-violet-200/70">{p.views ? `${short.format(p.views)} views` : ""}{p.views_per_day ? `, ${short.format(p.views_per_day)} a day` : ""}{p.likes_per_1000 ? `, ${p.likes_per_1000} likes per 1,000` : ""}</span>
                </li>
              ))}
            </ul>
          )}
          <ul className="list-disc space-y-1 pl-5">{study.why?.map((w) => <li key={w}>{w}</li>)}</ul>
          {!!study.behind?.length && (
            <div>
              <h3 className="mb-2 font-semibold">Where your post is behind</h3>
              <div className="overflow-x-auto">
                <table className="w-full min-w-[36rem] text-left text-xs">
                  <thead className="text-violet-200/70"><tr><th className="py-1 pr-3">Point</th><th className="py-1 pr-3">Famous posts</th><th className="py-1 pr-3">Your post</th><th className="py-1">Better</th></tr></thead>
                  <tbody>
                    {study.behind.map((b) => (
                      <tr key={b.point + b.fix} className="border-t border-violet-400/20 align-top">
                        <td className="py-1.5 pr-3 font-semibold">{b.point}</td><td className="py-1.5 pr-3">{b.famous}</td><td className="py-1.5 pr-3">{b.ours}</td><td className="py-1.5 text-emerald-200">{b.fix}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
          <div>
            <h3 className="mb-2 font-semibold">What the agent learned</h3>
            <div className="grid gap-3 sm:grid-cols-2">
              {AREA.filter(([k]) => study.lessons?.[k]?.length).map(([k, l]) => (
                <div key={k} className="rounded-lg bg-white/5 p-3 text-xs"><b>{l}</b><ul className="mt-1 list-disc space-y-1 pl-4">{study.lessons![k].map((x) => <li key={x}>{x}</li>)}</ul></div>
              ))}
            </div>
          </div>
          {study.better?.idea && <p className="rounded-lg border border-emerald-400/30 bg-emerald-400/10 p-3 text-xs"><b>A better version of your post:</b> {study.better.idea}{study.better.opening && <> <b>New opening:</b> {study.better.opening}</>}</p>}
          <p className="text-xs text-violet-200/60">Only the technique is used. The words, scenes, music and people of these posts belong to their makers and are never copied.</p>
        </div>
      )}
    </section>
  );
}
