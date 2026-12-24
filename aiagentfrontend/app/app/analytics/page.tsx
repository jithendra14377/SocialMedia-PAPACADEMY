"use client";
// Real numbers from this app only: what was made, posted and failed. Views and likes stay on the platforms themselves.
import Link from "next/link";
import { useEffect, useState } from "react";
import { Activity, CalendarDays, CheckCircle2, CircleX, Clock, Download, FileText, Lightbulb, Send } from "lucide-react";
import { BrandLogo, type Brand } from "@/components/BrandLogo";
import { api } from "@/lib/api";

type Counts = { posts: number; published: number; partly: number; failed: number; submitted: number; approved: number; rejected: number; drafts: number };
type Data = {
  counts: Counts; before: Counts; daily: { day: string; made: number; posted: number; failed: number }[]; hours: number[];
  types: { label: string; n: number }[]; platforms: { platform: Brand; posted: number; failed: number }[];
  problems: { code: string; title: string; reason: string }[];
};
const NAME: Record<string, string> = { instagram: "Instagram", facebook: "Facebook", youtube: "YouTube", linkedin: "LinkedIn", x: "X (Twitter)", tiktok: "TikTok" };
const LINES = [["made", "Made", "#60a5fa"], ["posted", "Posted", "#3cc2b8"], ["failed", "Failed", "#f87171"]] as const;
const nice = (iso: string) => new Date(`${iso}T00:00`).toLocaleDateString("en-GB", { day: "numeric", month: "short" });
const hour = (h: number) => `${String(h).padStart(2, "0")}:00`;

function Lines({ rows }: { rows: Data["daily"] }) {
  const [hover, setHover] = useState<number | null>(null);
  const W = 680, H = 230, L = 34, R = 10, T = 10, B = 26;
  const max = Math.max(4, ...rows.flatMap((r) => [r.made, r.posted, r.failed]));
  const top = Math.ceil(max / 4) * 4;
  const x = (i: number) => L + (i * (W - L - R)) / Math.max(1, rows.length - 1);
  const y = (v: number) => T + (1 - v / top) * (H - T - B);
  const every = Math.ceil(rows.length / 8);
  return (
    <div>
      <div className="mb-2 flex flex-wrap gap-4 text-xs">{LINES.map(([k, l, c]) => <span key={k} className="flex items-center gap-1.5"><span className="h-2.5 w-2.5 rounded-full" style={{ background: c }} />{l}</span>)}</div>
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Posts made, posted and failed for each day" className="w-full" onMouseLeave={() => setHover(null)}
        onMouseMove={(e) => { const r = e.currentTarget.getBoundingClientRect(); setHover(Math.max(0, Math.min(rows.length - 1, Math.round(((((e.clientX - r.left) / r.width) * W - L) / (W - L - R)) * (rows.length - 1))))); }}>
        {[0, 1, 2, 3, 4].map((i) => <g key={i}><line x1={L} x2={W - R} y1={y((top / 4) * i)} y2={y((top / 4) * i)} stroke="currentColor" opacity="0.12" /><text x={L - 6} y={y((top / 4) * i) + 4} textAnchor="end" fontSize="11" fill="currentColor" opacity="0.7">{(top / 4) * i}</text></g>)}
        {rows.map((r, i) => i % every === 0 && <text key={r.day} x={x(i)} y={H - 7} textAnchor="middle" fontSize="11" fill="currentColor" opacity="0.7">{nice(r.day)}</text>)}
        {hover !== null && <line x1={x(hover)} x2={x(hover)} y1={T} y2={H - B} stroke="currentColor" opacity="0.35" />}
        {LINES.map(([k, , c]) => <polyline key={k} points={rows.map((r, i) => `${x(i)},${y(r[k])}`).join(" ")} fill="none" stroke={c} strokeWidth="2.5" strokeLinejoin="round" />)}
        {hover !== null && LINES.map(([k, , c]) => <circle key={k} cx={x(hover)} cy={y(rows[hover][k])} r="4" fill={c} />)}
      </svg>
      <p className="mt-1 h-5 text-center text-sm">{hover !== null && `${nice(rows[hover].day)}: ${rows[hover].made} made, ${rows[hover].posted} posted, ${rows[hover].failed} failed`}</p>
    </div>
  );
}

export default function AnalyticsPage() {
  const [days, setDays] = useState(30);
  const [got, setGot] = useState<{ days: number; d: Data } | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    let live = true;
    const load = () => api<Data>(`/analytics/summary?days=${days}`).then((d) => { if (live) { setGot({ days, d }); setError(""); } }).catch((e) => { if (live) setError((e as Error).message); });
    load();
    const t = setInterval(load, 30000);
    return () => { live = false; clearInterval(t); };
  }, [days]);
  const d = got?.d;
  const iso = (x: string | undefined) => x ?? "";
  const from = iso(d?.daily[0]?.day), to = iso(d?.daily.at(-1)?.day);

  const cards = d && ([
    [FileText, "Posts made", "/app/content?tab=library", d.counts.drafts, d.before.drafts], [Send, "Sent for approval", "/app/pending", d.counts.submitted, d.before.submitted],
    [CheckCircle2, "Posted", "/app/content?tab=library&status=published", d.counts.published + d.counts.partly, d.before.published + d.before.partly], [CircleX, "Failed", "/app/content?tab=library&status=failed", d.counts.failed, d.before.failed],
  ] as const);
  const best = d ? d.hours.indexOf(Math.max(...d.hours)) : 0;
  const decided = d ? d.counts.approved + d.counts.rejected : 0;
  const total = d ? d.types.reduce((s, t) => s + t.n, 0) : 0;
  const facts = d ? [
    decided ? `Your admin approved ${d.counts.approved} of ${decided} posts (${Math.round((d.counts.approved / decided) * 100)}%).` : "The approval rate shows here after the first answer from your admin.",
    d.hours.some(Boolean) ? `Most of your posts go out between ${hour(best)} and ${hour((best + 1) % 24)}.` : "Your usual posting time shows here after the first post.",
    ...d.types.slice(0, 1).map(() => { const t = [...d.types].sort((a, b) => b.n - a.n)[0]; return `${t.label} is what you post most (${t.n} of ${total}).`; }),
  ] : [];

  return (
    <div className="space-y-3 pb-4">
      <div className="sf-panel flex flex-wrap items-center justify-between gap-3 px-5 py-3">
        <div className="flex items-center gap-3"><Activity className="h-9 w-9 text-purple-300" /><div><h1 className="text-2xl font-bold leading-tight">Analytics</h1><p className="text-sm text-violet-200/70">Your real posts from this app. Views and likes are shown in each platform&apos;s own app.</p></div></div>
        <div className="flex flex-wrap items-center gap-2">
          <div className="flex gap-1 rounded-xl border border-violet-400/25 bg-white/5 p-1 text-sm">
            {[7, 30, 90].map((n) => <button key={n} type="button" aria-pressed={days === n} onClick={() => setDays(n)} className={`rounded-lg px-3 py-1.5 ${days === n ? "sf-nav-active text-white" : ""}`}>{n} days</button>)}
          </div>
          <a href={`/api/me/report.xlsx?day=${from}&to=${to}`} aria-disabled={!d} className="flex h-10 items-center gap-2 rounded-xl border border-cyan-300/60 bg-white/5 px-4 text-sm hover:bg-white/10"><Download className="h-4 w-4" /> Download Excel</a>
        </div>
      </div>
      {error && <p role="alert" className="rounded-lg bg-red-500/15 px-3 py-2 text-sm text-red-300">{error}</p>}
      {!d ? !error && <p className="sf-panel p-8 text-center text-sm">Loading…</p> : (
        <div className={`space-y-3 ${got!.days !== days ? "opacity-60" : ""}`}>
          <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
            {cards!.map(([Icon, label, href, n, old]) => (
              <Link key={label} href={href} className="sf-panel block p-4 transition hover:-translate-y-0.5 hover:border-purple-400/60"><div className="flex items-center gap-2 text-sm"><Icon className="h-5 w-5 text-purple-300" />{label}</div><div className="mt-1 text-3xl font-bold">{n}</div><div className="text-xs text-violet-200/70">{old} in the {got!.days} days before</div></Link>
            ))}
          </div>
          <div className="grid gap-3 xl:grid-cols-[1.7fr_1fr]">
            <section className="sf-panel p-4"><h2 className="mb-2 font-bold">Day by day</h2><Lines rows={d.daily} /></section>
            <section className="sf-panel p-4">
              <h2 className="mb-3 font-bold">Platforms</h2>
              <div className="space-y-3">
                {d.platforms.map((p) => {
                  const most = Math.max(1, ...d.platforms.map((z) => z.posted + z.failed));
                  return (
                    <div key={p.platform} className="text-sm">
                      <div className="mb-1 flex items-center gap-2"><BrandLogo brand={p.platform} size={18} /><span className="flex-1">{NAME[p.platform]}</span><span>{p.posted} posted{p.failed ? `, ${p.failed} failed` : ""}</span></div>
                      <div className="flex h-2 overflow-hidden rounded bg-white/10"><span style={{ width: `${(p.posted / most) * 100}%`, background: "#3cc2b8" }} /><span style={{ width: `${(p.failed / most) * 100}%`, background: "#f87171" }} /></div>
                    </div>
                  );
                })}
              </div>
            </section>
          </div>
          <div className="grid gap-3 md:grid-cols-3">
            <section className="sf-panel p-4">
              <h2 className="mb-3 flex items-center gap-2 font-bold"><Clock className="h-4 w-4 text-purple-300" /> Posting times</h2>
              <div className="flex h-28 items-end gap-0.5">{d.hours.map((n, h) => <div key={h} title={`${hour(h)}: ${n} posts`} className="flex-1 rounded-t" style={{ height: `${Math.max(3, (n / Math.max(1, ...d.hours)) * 100)}%`, background: n ? "#3cc2b8" : "rgba(127,140,160,0.25)" }} />)}</div>
              <div className="mt-1 flex justify-between text-xs text-violet-200/70"><span>00:00</span><span>12:00</span><span>23:00</span></div>
            </section>
            <section className="sf-panel p-4">
              <h2 className="mb-3 flex items-center gap-2 font-bold"><Lightbulb className="h-4 w-4 text-purple-300" /> What the numbers say</h2>
              <ul className="space-y-2 text-sm">{facts.map((f) => <li key={f}>{f}</li>)}</ul>
              <Link href="/app/calendar" className="sf-btn mt-3 flex h-10 items-center justify-center gap-2 text-sm"><CalendarDays className="h-4 w-4" /> Plan the next posts</Link>
            </section>
            <section className="sf-panel p-4">
              <h2 className="mb-3 flex items-center gap-2 font-bold"><CircleX className="h-4 w-4 text-red-300" /> Posts that failed</h2>
              {!d.problems.length && <p className="text-sm text-violet-200/70">None in this time.</p>}
              <ul className="max-h-48 space-y-2 overflow-y-auto text-sm">{d.problems.map((p) => <li key={p.code}><b>{p.code}</b> {p.title}<br /><span className="text-red-300">{p.reason}</span></li>)}</ul>
            </section>
          </div>
        </div>
      )}
    </div>
  );
}
