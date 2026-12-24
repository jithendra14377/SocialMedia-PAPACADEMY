"use client";
/* Shared building blocks for the admin screens (User Management .. Support & Tickets) and the user Home.
   Colours follow papacademy.in: navy #071228 / #16294B / #223C6B, teal #1FA9A0 / #3CC2B8, gold #D4A94F. */
import Link from "next/link";
import { useCallback, useEffect, useId, useRef, useState, type ReactNode } from "react";
import { ChevronLeft, ChevronRight, X, type LucideIcon } from "lucide-react";
import { api } from "@/lib/api";
 
export const PAP = {
  navy: "#071228", navy2: "#16294b", navy3: "#223c6b", teal: "#1fa9a0", tealDark: "#16867f",
  tealLight: "#3cc2b8", mint: "#5fd3c4", gold: "#d4a94f", blue: "#4a90d9", amber: "#f59e0b",
  red: "#ef4444", green: "#22c55e", muted: "#a9b6c8",
};
export const SERIES = [PAP.teal, PAP.blue, PAP.gold, PAP.mint, PAP.amber, "#8aa1c4", "#e2c06c", PAP.red];
 
// ---------------- data loading ----------------
/** Loads `path` from the API and refreshes it every `refreshMs` (real-time screens). Pass null to wait. */
export function useApi<T>(path: string | null, refreshMs = 30000) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const latest = useRef(path);
  useEffect(() => { latest.current = path; }, [path]);
  const load = useCallback(async (p: string | null, quiet = false) => {
    if (!p) return;
    if (!quiet) setLoading(true);
    try {
      const r = await api<T>(p);
      if (latest.current === p) { setData(r); setError(""); }
    } catch (e) {
      if (latest.current === p) setError(e instanceof Error ? e.message : "Could not load");
    } finally {
      if (latest.current === p) setLoading(false);
    }
  }, []);
  useEffect(() => { load(path); }, [path, load]);
  useEffect(() => {
    if (!path || !refreshMs) return;
    const t = setInterval(() => { if (document.visibilityState === "visible") load(path, true); }, refreshMs);
    return () => clearInterval(t);
  }, [path, refreshMs, load]);
  return { data, error, loading, reload: () => load(latest.current, true), setData };
}
 
export async function send<T = unknown>(path: string, method: string, body?: unknown): Promise<T> {
  return api<T>(path, { method, body: body === undefined ? undefined : JSON.stringify(body) });
}
 
// ---------------- formatting ----------------
export const num = (n: number | null | undefined) => (n ?? 0).toLocaleString("en-IN");
export const money = (n: number | null | undefined, digits = 0) =>
  "₹" + Number(n ?? 0).toLocaleString("en-IN", { minimumFractionDigits: digits, maximumFractionDigits: digits });
export function compact(n: number | null | undefined) {
  const v = n ?? 0;
  if (Math.abs(v) >= 1e7) return (v / 1e7).toFixed(1).replace(/\.0$/, "") + "Cr";
  if (Math.abs(v) >= 1e5) return (v / 1e5).toFixed(1).replace(/\.0$/, "") + "L";
  if (Math.abs(v) >= 1e3) return (v / 1e3).toFixed(1).replace(/\.0$/, "") + "K";
  return String(v);
}
export function bytes(n: number | null | undefined) {
  const v = n ?? 0;
  if (v >= 1024 ** 3) return (v / 1024 ** 3).toFixed(2) + " GB";
  if (v >= 1024 ** 2) return (v / 1024 ** 2).toFixed(1) + " MB";
  if (v >= 1024) return (v / 1024).toFixed(0) + " KB";
  return v + " B";
}
export const limitText = (n: number | null | undefined) => (n == null || n < 0 ? "Unlimited" : num(n));
export function dateText(iso: string | null | undefined, withTime = false) {
  if (!iso) return "—";
  const d = new Date(iso);
  return d.toLocaleString("en-IN", withTime
    ? { day: "2-digit", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" }
    : { day: "2-digit", month: "short", year: "numeric" });
}
export const shortDay = (iso: string) => new Date(iso + (iso.length === 10 ? "T00:00:00" : "")).toLocaleDateString("en-IN", { day: "2-digit", month: "short" });
export function duration(sec: number | null | undefined) {
  if (sec == null) return "—";
  if (sec < 60) return `${Math.round(sec)}s`;
  if (sec < 3600) return `${Math.round(sec / 60)}m`;
  if (sec < 86400) return `${(sec / 3600).toFixed(1)}h`;
  return `${(sec / 86400).toFixed(1)}d`;
}
export const title = (s: string) => s.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
 
export function downloadCsv(name: string, rows: (string | number | null | undefined)[][]) {
  const esc = (v: string | number | null | undefined) => {
    const s = v == null ? "" : String(v);
    return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
  };
  const blob = new Blob(["\ufeff" + rows.map((r) => r.map(esc).join(",")).join("\n")], { type: "text/csv" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = name;
  a.click();
  URL.revokeObjectURL(a.href);
}
 
// ---------------- layout pieces ----------------
export function PageHeader({ title: t, subtitle, actions }: { title: string; subtitle?: string; actions?: ReactNode }) {
  return (
    <div className="mb-4 flex flex-wrap items-end justify-between gap-3">
      <div>
        <h1 className="text-2xl font-bold">{t}</h1>
        {subtitle && <p className="mt-0.5 text-sm text-violet-200/75">{subtitle}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  );
}
 
export function Panel({ title: t, actions, children, className = "", pad = true }: {
  title?: ReactNode; actions?: ReactNode; children: ReactNode; className?: string; pad?: boolean;
}) {
  return (
    <section className={`sf-panel ${pad ? "p-4" : ""} ${className}`}>
      {(t || actions) && (
        <div className={`mb-3 flex flex-wrap items-center justify-between gap-2 ${pad ? "" : "px-4 pt-4"}`}>
          {t && <h2 className="text-base font-semibold">{t}</h2>}
          {actions}
        </div>
      )}
      {children}
    </section>
  );
}
 
export function Delta({ v, invert = false, suffix = "vs previous period" }: { v: number | null | undefined; invert?: boolean; suffix?: string }) {
  if (v == null) return <span className="text-xs text-violet-200/60">No earlier data</span>;
  const good = invert ? v <= 0 : v >= 0;
  return (
    <span className="text-xs text-violet-200/70">
      <span className={`font-semibold ${good ? "text-emerald-300" : "text-red-300"}`}>{v >= 0 ? "↑" : "↓"} {Math.abs(v)}%</span> {suffix}
    </span>
  );
}
 
export function Spark({ data, color = PAP.teal, className = "h-9 w-24" }: { data: number[]; color?: string; className?: string }) {
  if (!data?.length) return null;
  const max = Math.max(...data), min = Math.min(0, ...data);
  const range = max - min || 1;
  const pts = data.map((v, i) => `${(i / Math.max(1, data.length - 1)) * 100},${max === min ? 22 : 28 - ((v - min) / range) * 24}`).join(" ");
  return (
    <svg viewBox="0 0 100 30" preserveAspectRatio="none" className={className} aria-hidden>
      <polyline points={pts} fill="none" stroke={color} strokeWidth="2" strokeLinejoin="round" vectorEffect="non-scaling-stroke" />
    </svg>
  );
}
 
export function Kpi({ icon: Icon, label, value, delta, spark, color = PAP.teal, sub, invert, href, onClick }: {
  icon: LucideIcon; label: string; value: ReactNode; delta?: number | null; spark?: number[]; color?: string; sub?: ReactNode; invert?: boolean; href?: string; onClick?: () => void;
}) {
  const look = "sf-panel flex w-full flex-col gap-2 p-4 text-left";
  const inside = (
    <>
      <div className="flex items-center gap-3">
        <span className="grid h-10 w-10 shrink-0 place-items-center rounded-xl" style={{ background: `${color}22`, color }}>
          <Icon className="h-5 w-5" />
        </span>
        <span className="text-sm text-violet-200/80">{label}</span>
      </div>
      <div className="flex items-end justify-between gap-2">
        <div className="text-2xl font-bold leading-none">{value}</div>
        {spark && <Spark data={spark} color={color} />}
      </div>
      {sub ?? (delta !== undefined && <Delta v={delta} invert={invert} />)}
    </>
  );
  const press = " transition hover:-translate-y-0.5 hover:border-purple-400/60";
  if (href) return <Link href={href} className={look + press}>{inside}</Link>;
  if (onClick) return <button type="button" className={look + press} onClick={() => { onClick(); showList(); }}>{inside}</button>;
  return <div className={look}>{inside}</div>;
}

/** After a number card has set a filter: bring the list below into view. */
export function showList() {
  setTimeout(() => document.querySelector("main .sf-table, main [data-list]")?.scrollIntoView({ behavior: "smooth", block: "nearest" }), 60);
}
 
const TONES: Record<string, string> = {
  green: "bg-emerald-500/15 text-emerald-300 border-emerald-400/30",
  red: "bg-red-500/15 text-red-300 border-red-400/30",
  amber: "bg-amber-400/15 text-amber-300 border-amber-400/30",
  teal: "bg-purple-500/15 text-purple-300 border-purple-400/30",
  gold: "bg-fuchsia-400/15 text-fuchsia-300 border-fuchsia-400/30",
  blue: "bg-sky-500/15 text-sky-300 border-sky-400/30",
  slate: "bg-white/10 text-violet-200 border-white/15",
};
export function Badge({ tone = "slate", children }: { tone?: keyof typeof TONES | string; children: ReactNode }) {
  return <span className={`inline-flex items-center gap-1 whitespace-nowrap rounded-full border px-2 py-0.5 text-xs font-medium ${TONES[tone] ?? TONES.slate}`}>{children}</span>;
}
const STATUS_TONE: Record<string, string> = {
  active: "green", published: "green", posted: "green", paid: "green", resolved: "green", connected: "green", approved: "green", success: "green", ready: "green", low: "green",
  pending: "amber", scheduled: "blue", in_progress: "blue", open: "teal", draft: "slate", paused: "slate", medium: "amber",
  suspended: "red", failed: "red", rejected: "red", cancelled: "slate", expired: "slate", closed: "slate", inactive: "slate",
  high: "red", critical: "red", not_connected: "slate", disabled: "slate", refunded: "amber", flagged: "red",
};
export const StatusBadge = ({ status }: { status: string }) => <Badge tone={STATUS_TONE[status] ?? "slate"}>{title(status)}</Badge>;
 
export function Avatar({ name, size = 34 }: { name: string; size?: number }) {
  const ini = name.split(/\s+/).filter(Boolean).slice(0, 2).map((p) => p[0]!.toUpperCase()).join("") || "?";
  const hue = [...name].reduce((a, c) => a + c.charCodeAt(0), 0) % SERIES.length;
  return (
    <span className="grid shrink-0 place-items-center rounded-full font-semibold text-white"
      style={{ width: size, height: size, fontSize: size * 0.38, background: `linear-gradient(135deg, ${PAP.navy3}, ${SERIES[hue]})` }}>
      {ini}
    </span>
  );
}
 
export function Tabs({ tabs, value, onChange }: {
  tabs: { key: string; label: string; count?: number }[]; value: string; onChange: (k: string) => void;
}) {
  return (
    <div className="flex flex-wrap gap-1 border-b border-violet-400/20">
      {tabs.map((t) => (
        <button key={t.key} type="button" onClick={() => onChange(t.key)}
          className={`-mb-px border-b-2 px-3 py-2 text-sm transition ${value === t.key
            ? "border-purple-400 font-semibold text-white" : "border-transparent text-violet-200/75 hover:text-white"}`}>
          {t.label}{t.count != null && <span className="ml-1.5 rounded-full bg-white/10 px-1.5 text-[11px]">{num(t.count)}</span>}
        </button>
      ))}
    </div>
  );
}
 
export function Pager({ page, perPage, total, onPage }: { page: number; perPage: number; total: number; onPage: (p: number) => void }) {
  const pages = Math.max(1, Math.ceil(total / perPage));
  const from = total ? (page - 1) * perPage + 1 : 0;
  const to = Math.min(total, page * perPage);
  const nums = Array.from(new Set([1, page - 1, page, page + 1, pages])).filter((p) => p >= 1 && p <= pages).sort((a, b) => a - b);
  return (
    <div className="flex flex-wrap items-center justify-between gap-2 px-1 pt-3 text-sm text-violet-200/75">
      <span>Showing {num(from)} to {num(to)} of {num(total)}</span>
      <div className="flex items-center gap-1">
        <button type="button" aria-label="Previous page" disabled={page <= 1} onClick={() => onPage(page - 1)}
          className="grid h-8 w-8 place-items-center rounded-lg border border-violet-400/25 disabled:opacity-40"><ChevronLeft className="h-4 w-4" /></button>
        {nums.map((p, i) => (
          <span key={p} className="flex items-center gap-1">
            {i > 0 && p - nums[i - 1]! > 1 && <span className="px-1">…</span>}
            <button type="button" onClick={() => onPage(p)}
              className={`h-8 min-w-8 rounded-lg px-2 ${p === page ? "sf-pill-active" : "border border-violet-400/25 hover:bg-white/5"}`}>{p}</button>
          </span>
        ))}
        <button type="button" aria-label="Next page" disabled={page >= pages} onClick={() => onPage(page + 1)}
          className="grid h-8 w-8 place-items-center rounded-lg border border-violet-400/25 disabled:opacity-40"><ChevronRight className="h-4 w-4" /></button>
      </div>
    </div>
  );
}
 
export function Modal({ open, onClose, title: t, children, footer, wide = false }: {
  open: boolean; onClose: () => void; title: string; children: ReactNode; footer?: ReactNode; wide?: boolean;
}) {
  useEffect(() => {
    if (!open) return;
    const k = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", k);
    return () => window.removeEventListener("keydown", k);
  }, [open, onClose]);
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-50 grid place-items-center bg-black/60 p-4" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div role="dialog" aria-modal="true" aria-label={t}
        className={`sf-panel max-h-[90vh] w-full overflow-y-auto p-5 text-white ${wide ? "max-w-3xl" : "max-w-lg"}`} style={{ background: "#0e1f3d" }}>
        <div className="mb-4 flex items-center justify-between">
          <h2 className="text-lg font-semibold">{t}</h2>
          <button type="button" aria-label="Close" onClick={onClose} className="rounded-lg p-1 hover:bg-white/10"><X className="h-5 w-5" /></button>
        </div>
        {children}
        {footer && <div className="mt-5 flex justify-end gap-2">{footer}</div>}
      </div>
    </div>
  );
}
 
export function Toggle({ checked, onChange, label, disabled }: { checked: boolean; onChange: (v: boolean) => void; label?: string; disabled?: boolean }) {
  return (
    <button type="button" role="switch" aria-checked={checked} aria-label={label} disabled={disabled} onClick={() => onChange(!checked)}
      className={`relative h-6 w-11 shrink-0 rounded-full transition disabled:opacity-50 ${checked ? "bg-purple-500" : "bg-white/20"}`}>
      <span className={`absolute top-0.5 h-5 w-5 rounded-full bg-white shadow transition-all ${checked ? "left-[22px]" : "left-0.5"}`} />
    </button>
  );
}
 
export function Field({ label, children, hint }: { label: string; children: ReactNode; hint?: string }) {
  return (
    <label className="block text-sm">
      <span className="mb-1 block text-violet-200/85">{label}</span>
      {children}
      {hint && <span className="mt-1 block text-xs text-violet-200/60">{hint}</span>}
    </label>
  );
}
 
export const Empty = ({ text }: { text: string }) => <p className="py-8 text-center text-sm text-violet-200/65">{text}</p>;
export const ErrorNote = ({ text }: { text: string }) =>
  text ? <p className="mb-3 rounded-xl border border-red-400/30 bg-red-500/10 px-4 py-2 text-sm text-red-200">{text}</p> : null;
export const Loading = () => <div className="py-16 text-center text-sm text-violet-200/70">Loading…</div>;
 
/** A small toast line that clears itself. */
export function useFlash() {
  const [msg, setMsg] = useState<{ text: string; ok: boolean } | null>(null);
  useEffect(() => {
    if (!msg) return;
    const t = setTimeout(() => setMsg(null), 4000);
    return () => clearTimeout(t);
  }, [msg]);
  const node = msg ? (
    <div role="status" className={`fixed bottom-5 right-5 z-[60] rounded-xl border px-4 py-2.5 text-sm shadow-lg ${
      msg.ok ? "border-emerald-400/40 bg-[#0e1f3d] text-emerald-200" : "border-red-400/40 bg-[#0e1f3d] text-red-200"}`}>{msg.text}</div>
  ) : null;
  return {
    node,
    ok: (text: string) => setMsg({ text, ok: true }),
    fail: (e: unknown) => setMsg({ text: e instanceof Error ? e.message : String(e), ok: false }),
  };
}
 
// ---------------- charts (SVG, no extra packages) ----------------
/** Measures the chart box so the SVG is drawn at its real width (text stays readable in narrow panels). */
function useWidth(fallback = 640) {
  const ref = useRef<HTMLDivElement>(null);
  const [w, setW] = useState(fallback);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const ro = new ResizeObserver(([e]) => { const v = Math.round(e!.contentRect.width); if (v > 0) setW(v); });
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  return [ref, w] as const;
}
export function Donut({ items, center, sub, size = 160 }: {
  items: { label: string; value: number; color?: string }[]; center?: ReactNode; sub?: string; size?: number;
}) {
  const total = items.reduce((a, b) => a + b.value, 0);
  const R = 52, C = 2 * Math.PI * R;
  let off = 0;
  return (
    <div className="relative shrink-0" style={{ width: size, height: size }}>
      <svg viewBox="0 0 140 140" className="h-full w-full -rotate-90">
        <circle cx="70" cy="70" r={R} fill="none" stroke="rgba(255,255,255,0.08)" strokeWidth="16" />
        {total > 0 && items.map((p, i) => {
          const len = (p.value / total) * C;
          const el = <circle key={p.label} cx="70" cy="70" r={R} fill="none" stroke={p.color ?? SERIES[i % SERIES.length]}
            strokeWidth="16" strokeDasharray={`${len} ${C - len}`} strokeDashoffset={-off} />;
          off += len;
          return el;
        })}
      </svg>
      <div className="absolute inset-0 grid place-items-center text-center">
        <div><div className="text-xl font-bold leading-tight">{center ?? num(total)}</div>{sub && <div className="text-[11px] text-violet-200/70">{sub}</div>}</div>
      </div>
    </div>
  );
}
 
export function Legend({ items, total }: { items: { label: string; value: number; color?: string }[]; total?: number }) {
  const t = total ?? items.reduce((a, b) => a + b.value, 0);
  return (
    <ul className="min-w-0 flex-1 space-y-1.5 text-sm">
      {items.map((p, i) => (
        <li key={p.label} className="flex items-center gap-2">
          <span className="h-2.5 w-2.5 shrink-0 rounded-full" style={{ background: p.color ?? SERIES[i % SERIES.length] }} />
          <span className="min-w-0 flex-1 truncate text-violet-100/90">{p.label}</span>
          <span className="font-semibold">{num(p.value)}</span>
          <span className="w-12 text-right text-xs text-violet-200/65">{t ? Math.round((p.value / t) * 100) : 0}%</span>
        </li>
      ))}
    </ul>
  );
}
 
/** Line chart with optional filled areas. labels are ISO dates (one per point). */
export function LineChart({ series, labels, height = 220, area = true, format = compact }: {
  series: { label: string; color?: string; data: number[]; dashed?: boolean }[]; labels: string[]; height?: number; area?: boolean;
  format?: (n: number) => string;
}) {
  const [box, W] = useWidth();
  const H = height, L = 44, R = 10, T = 10, B = 24;
  const n = Math.max(1, ...series.map((s) => s.data.length));
  const max = Math.max(4, ...series.flatMap((s) => s.data));
  const step = Math.pow(10, Math.floor(Math.log10(max / 4)));
  const nice = Math.ceil(max / 4 / step) * step * 4;
  const x = (i: number) => L + (n <= 1 ? 0 : (i * (W - L - R)) / (n - 1));
  const y = (v: number) => T + (1 - v / nice) * (H - T - B);
  const line = (a: number[]) => a.map((v, i) => `${i ? "L" : "M"}${x(i).toFixed(1)} ${y(v).toFixed(1)}`).join(" ");
  const every = Math.max(1, Math.ceil(n / Math.max(2, Math.floor(W / 80))));
  const id = "lc" + useId().replace(/[^a-zA-Z0-9]/g, "");
  return (
    <div ref={box}>
      <svg viewBox={`0 0 ${W} ${H}`} width={W} height={H} className="block" role="img" aria-label={series.map((s) => s.label).join(", ")}>
        <defs>
          {series.map((s, k) => (
            <linearGradient key={k} id={`${id}-${k}`} x1="0" y1="0" x2="0" y2="1">
              <stop offset="0" stopColor={s.color ?? SERIES[k]} stopOpacity=".35" /><stop offset="1" stopColor={s.color ?? SERIES[k]} stopOpacity="0" />
            </linearGradient>
          ))}
        </defs>
        {[0, 1, 2, 3, 4].map((t) => (
          <g key={t}>
            <line x1={L} x2={W - R} y1={y((nice * t) / 4)} y2={y((nice * t) / 4)} stroke="rgba(255,255,255,0.08)" />
            <text x={L - 6} y={y((nice * t) / 4) + 4} textAnchor="end" fontSize="11" fill="#a9b6c8">{format((nice * t) / 4)}</text>
          </g>
        ))}
        {series.map((s, k) => (
          <g key={s.label}>
            {area && s.data.length > 1 && <path d={`${line(s.data)} L${x(s.data.length - 1)} ${y(0)} L${x(0)} ${y(0)}Z`} fill={`url(#${id}-${k})`} />}
            <path d={line(s.data)} fill="none" stroke={s.color ?? SERIES[k]} strokeWidth="2.2" strokeLinejoin="round" strokeDasharray={s.dashed ? "5 4" : undefined} />
          </g>
        ))}
        {labels.map((l, i) => (i % every === 0 || i === labels.length - 1) && (
          <text key={i} x={x(i)} y={H - 6} textAnchor="middle" fontSize="11" fill="#a9b6c8">{shortDay(l)}</text>
        ))}
      </svg>
      {series.length > 1 && (
        <div className="mt-1 flex flex-wrap gap-4 text-xs text-violet-200/80">
          {series.map((s, k) => (
            <span key={s.label} className="flex items-center gap-1.5"><span className="h-2 w-2 rounded-full" style={{ background: s.color ?? SERIES[k] }} />{s.label}</span>
          ))}
        </div>
      )}
    </div>
  );
}
 
/** Vertical bars, optionally stacked (several series). */
export function Bars({ series, labels, height = 200, stacked = true, format = compact }: {
  series: { label: string; color?: string; data: number[] }[]; labels: string[]; height?: number; stacked?: boolean; format?: (n: number) => string;
}) {
  const [box, W] = useWidth();
  const H = height, L = 44, R = 8, T = 10, B = 24;
  const n = labels.length || 1;
  const totals = labels.map((_, i) => stacked ? series.reduce((a, s) => a + (s.data[i] ?? 0), 0) : Math.max(0, ...series.map((s) => s.data[i] ?? 0)));
  const max = Math.max(4, ...totals);
  const nice = Math.ceil(max / 4) * 4;
  const slot = (W - L - R) / n;
  const bw = Math.max(3, Math.min(28, slot * (stacked ? 0.6 : 0.8 / series.length)));
  const y = (v: number) => T + (1 - v / nice) * (H - T - B);
  const every = Math.max(1, Math.ceil(n / Math.max(2, Math.floor(W / 70))));
  return (
    <div ref={box}>
      <svg viewBox={`0 0 ${W} ${H}`} width={W} height={H} className="block" role="img" aria-label={series.map((s) => s.label).join(", ")}>
        {[0, 1, 2, 3, 4].map((t) => (
          <g key={t}>
            <line x1={L} x2={W - R} y1={y((nice * t) / 4)} y2={y((nice * t) / 4)} stroke="rgba(255,255,255,0.08)" />
            <text x={L - 6} y={y((nice * t) / 4) + 4} textAnchor="end" fontSize="11" fill="#a9b6c8">{format((nice * t) / 4)}</text>
          </g>
        ))}
        {labels.map((l, i) => {
          let acc = 0;
          const cx = L + slot * i + slot / 2;
          return (
            <g key={i}>
              {series.map((s, k) => {
                const v = s.data[i] ?? 0;
                if (!v) return null;
                if (stacked) {
                  const r = <rect key={k} x={cx - bw / 2} y={y(acc + v)} width={bw} height={Math.max(1, y(acc) - y(acc + v))} rx="2" fill={s.color ?? SERIES[k]}><title>{`${s.label}: ${v}`}</title></rect>;
                  acc += v;
                  return r;
                }
                const x0 = cx - (bw * series.length) / 2 + k * bw;
                return <rect key={k} x={x0} y={y(v)} width={bw - 1} height={Math.max(1, y(0) - y(v))} rx="2" fill={s.color ?? SERIES[k]}><title>{`${s.label}: ${v}`}</title></rect>;
              })}
              {(i % every === 0 || i === n - 1) && <text x={cx} y={H - 6} textAnchor="middle" fontSize="11" fill="#a9b6c8">{/^\d{4}-/.test(l) ? shortDay(l) : l}</text>}
            </g>
          );
        })}
      </svg>
      {series.length > 1 && (
        <div className="mt-1 flex flex-wrap gap-4 text-xs text-violet-200/80">
          {series.map((s, k) => <span key={s.label} className="flex items-center gap-1.5"><span className="h-2 w-2 rounded-full" style={{ background: s.color ?? SERIES[k] }} />{s.label}</span>)}
        </div>
      )}
    </div>
  );
}
 
/** Horizontal bar list: label, bar, value. */
export function BarList({ items, format = num }: { items: { label: string; value: number; color?: string; note?: string }[]; format?: (n: number) => string }) {
  const max = Math.max(1, ...items.map((i) => i.value));
  return (
    <ul className="space-y-2.5">
      {items.map((it, k) => (
        <li key={it.label} className="text-sm">
          <div className="mb-1 flex items-center justify-between gap-2">
            <span className="truncate text-violet-100/90">{it.label}</span>
            <span className="font-semibold">{format(it.value)}{it.note && <span className="ml-1 text-xs font-normal text-violet-200/65">{it.note}</span>}</span>
          </div>
          <div className="h-2 rounded-full bg-white/10">
            <div className="h-2 rounded-full" style={{ width: `${(it.value / max) * 100}%`, background: it.color ?? SERIES[k % SERIES.length] }} />
          </div>
        </li>
      ))}
    </ul>
  );
}
 
export function Meter({ used, limit, color = PAP.teal, higherIsBetter = false }: { used: number; limit: number; color?: string; higherIsBetter?: boolean }) {
  const p = limit < 0 ? 0 : limit === 0 ? 100 : Math.min(100, (used / limit) * 100);
  const c = higherIsBetter ? (p < 50 ? PAP.amber : color) : p >= 90 ? PAP.red : p >= 80 ? PAP.amber : color;
  return <div className="h-2 rounded-full bg-white/10"><div className="h-2 rounded-full transition-all" style={{ width: `${p}%`, background: c }} /></div>;
}
 
export const PLATFORM_LABEL: Record<string, string> = {
  instagram: "Instagram", facebook: "Facebook", youtube: "YouTube", linkedin: "LinkedIn", x: "X (Twitter)", tiktok: "TikTok",
  pinterest: "Pinterest", telegram: "Telegram",
};
 