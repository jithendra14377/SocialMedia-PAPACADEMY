"use client";
/* eslint-disable @next/next/no-img-element */
// User Home (first design image). Every number comes from /api/dashboard/overview and refreshes every 30 seconds.
import Link from "next/link";
import {
  CalendarClock, CalendarDays, Clapperboard, Crown, FileText, Image as ImageIcon, LayoutTemplate, Network, PenLine,
  Play, Plus, Send, Sparkles, Video, Workflow, Zap, type LucideIcon,
} from "lucide-react";
import { HeroRobot } from "@/components/AuthArt";
import { BrandLogo } from "@/components/BrandLogo";
import {
  Bars, Empty, ErrorNote, Loading, Meter, PAP, PLATFORM_LABEL, Spark, bytes, dateText, limitText, num, useApi,
} from "@/components/admin/kit";
import { timeAgo } from "@/lib/format";

type Stat = { total: number; delta: number | null };
type Overview = {
  name: string;
  plan: {
    name: string; price_month: number;
    limits: Record<string, number>;
    used: { ai_content: number; video: number; social_accounts: number; workflows: number; api_requests: number; storage_bytes: number };
  };
  kpi: Record<"content" | "videos" | "images" | "executions" | "workflows" | "scheduled", Stat>;
  series: Record<"content" | "videos" | "images" | "executions" | "workflows" | "scheduled", number[]>;
  performance: { start: string; posts: number[]; videos: number[]; images: number[] };
  platforms: { platform: string; posted: number; tried: number; accounts: number; rate: number | null }[];
  recent: { id: number; kind: "image" | "video"; job_id: number; title: string; created_at: string }[];
  upcoming: { id: number; title: string; scheduled_at: string; scheduled_platform: string | null; status: string; thumb: number | null }[];
};
type Template = { id: number; name: string; description: string; post_format: string; platforms: string[]; is_popular: boolean };

const KPIS: { key: keyof Overview["kpi"]; href: string; label: string; Icon: LucideIcon; color: string }[] = [
  { key: "content", href: "/app/content?tab=library", label: "Total Content", Icon: FileText, color: PAP.teal },
  { key: "videos", href: "/app/content?tab=library&kind=videos", label: "Videos Generated", Icon: Video, color: PAP.blue },
  { key: "images", href: "/app/content?tab=library&kind=images", label: "Images Generated", Icon: ImageIcon, color: PAP.gold },
  { key: "executions", href: "/app/agents", label: "AI Executions", Icon: Zap, color: PAP.mint },
  { key: "workflows", href: "/app/workflow", label: "Workflows Run", Icon: Workflow, color: PAP.amber },
  { key: "scheduled", href: "/app/calendar", label: "Scheduled Posts", Icon: CalendarClock, color: "#8aa1c4" },
];
const ACTIONS: { label: string; note: string; href: string; Icon: LucideIcon; color: string }[] = [
  { label: "AI Content Generator", note: "Captions, posts and blogs", href: "/app/content", Icon: PenLine, color: PAP.teal },
  { label: "Image Generator", note: "Create images with AI", href: "/app/content?format=image", Icon: ImageIcon, color: PAP.gold },
  { label: "Video Generator", note: "Reels and short videos", href: "/app/content?format=reel", Icon: Clapperboard, color: PAP.blue },
  { label: "Create Workflow", note: "Automate your tasks", href: "/app/workflow", Icon: Network, color: PAP.mint },
  { label: "Schedule Post", note: "Plan on the calendar", href: "/app/calendar", Icon: CalendarDays, color: PAP.amber },
  { label: "Bulk Publish", note: "Publish pending posts", href: "/app/pending", Icon: Send, color: "#8aa1c4" },
];

function labelsFrom(start: string, n: number) {
  const d0 = new Date(start + "T00:00:00");
  return Array.from({ length: n }, (_, i) => {
    const d = new Date(d0); d.setDate(d0.getDate() + i);
    return d.toISOString().slice(0, 10);
  });
}

function PlanRow({ label, used, limit, fmt = num }: { label: string; used: number; limit: number; fmt?: (n: number) => string }) {
  return (
    <div className="text-sm">
      <div className="mb-1 flex justify-between gap-2">
        <span className="text-violet-200/85">{label}</span>
        <span className="font-semibold">{fmt(used)} <span className="font-normal text-violet-200/60">/ {limit < 0 ? "Unlimited" : fmt(limit)}</span></span>
      </div>
      <Meter used={used} limit={limit} />
    </div>
  );
}

export default function HomePage() {
  const { data: d, error, loading } = useApi<Overview>("/dashboard/overview", 30000);
  const { data: templates } = useApi<Template[]>("/templates", 0);

  if (loading && !d) return <Loading />;
  if (!d) return <ErrorNote text={error || "Could not load your dashboard."} />;

  const lim = d.plan.limits, used = d.plan.used;
  const labels = labelsFrom(d.performance.start, d.performance.posts.length);
  const totalMade = d.performance.posts.reduce((a, b) => a + b, 0) + d.performance.videos.reduce((a, b) => a + b, 0) + d.performance.images.reduce((a, b) => a + b, 0);

  return (
    <div className="space-y-4 pb-4">
      <ErrorNote text={error} />
      {/* Welcome banner + plan */}
      <div className="grid gap-4 xl:grid-cols-[1fr_340px]">
        <section className="sf-hero relative flex min-h-[190px] items-center overflow-hidden px-6 py-5">
          <div className="relative z-10 max-w-xl">
            <p className="text-sm font-medium text-cyan-200">{greeting()}</p>
            <h1 className="mt-1 text-3xl font-bold">Welcome back, {d.name.split(" ")[0]} 👋</h1>
            <p className="mt-2 text-sm text-violet-100/85">
              Create content, run AI workflows and publish to every platform from one place.
              {d.kpi.scheduled.total > 0 && <> You have <b>{num(d.kpi.scheduled.total)}</b> post{d.kpi.scheduled.total === 1 ? "" : "s"} scheduled.</>}
            </p>
            <div className="mt-4 flex flex-wrap gap-2">
              <Link href="/app/content" className="sf-btn-gold inline-flex h-10 items-center gap-2 px-4 text-sm"><Plus className="h-4 w-4" /> Create Content</Link>
              <Link href="/app/workflow" className="inline-flex h-10 items-center gap-2 rounded-xl border border-white/30 bg-white/10 px-4 text-sm font-semibold hover:bg-white/20"><Play className="h-4 w-4" /> Run Workflow</Link>
            </div>
          </div>
          <HeroRobot className="pointer-events-none absolute -bottom-6 right-2 hidden h-[230px] w-auto opacity-95 md:block" />
        </section>

        <section className="sf-panel flex flex-col gap-3 p-4">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <span className="grid h-9 w-9 place-items-center rounded-xl bg-fuchsia-400/15 text-fuchsia-300"><Crown className="h-5 w-5" /></span>
              <div className="leading-tight">
                <div className="text-xs text-violet-200/70">Your Plan</div>
                <div className="font-semibold">{d.plan.name}</div>
              </div>
            </div>
            <span className="text-sm font-semibold">{d.plan.price_month > 0 ? `₹${num(d.plan.price_month)}/mo` : "Free"}</span>
          </div>
          <PlanRow label="AI Generations (this month)" used={used.ai_content} limit={lim.ai_content ?? -1} />
          <PlanRow label="Video Generations" used={used.video} limit={lim.video ?? -1} />
          <PlanRow label="Storage" used={used.storage_bytes} limit={(lim.storage_gb ?? -1) < 0 ? -1 : lim.storage_gb * 1024 ** 3} fmt={bytes} />
          <PlanRow label="Social Accounts" used={used.social_accounts} limit={lim.social_accounts ?? -1} />
          <Link href="/app/support?new=upgrade" className="sf-btn mt-auto inline-flex h-9 items-center justify-center text-sm">Upgrade Plan</Link>
        </section>
      </div>

      {/* KPI cards */}
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3 2xl:grid-cols-6">
        {KPIS.map(({ key, href, label, Icon, color }) => {
          const k = d.kpi[key];
          return (
            <Link key={key} href={href} className="sf-panel block p-4 transition hover:-translate-y-0.5 hover:border-purple-400/60">
              <div className="flex items-center gap-2 text-sm text-violet-200/80">
                <span className="grid h-8 w-8 place-items-center rounded-lg" style={{ background: `${color}22`, color }}><Icon className="h-4 w-4" /></span>
                {label}
              </div>
              <div className="mt-2 flex items-end justify-between gap-2">
                <span className="text-2xl font-bold">{num(k.total)}</span>
                <Spark data={d.series[key]} color={color} className="h-8 w-20" />
              </div>
              <div className="mt-1 text-xs">
                {k.delta == null ? <span className="text-violet-200/60">Last 30 days</span> : (
                  <span className={k.delta >= 0 ? "text-emerald-300" : "text-red-300"}>
                    {k.delta >= 0 ? "↑" : "↓"} {Math.abs(k.delta)}% <span className="text-violet-200/60">vs last 30 days</span>
                  </span>
                )}
              </div>
            </Link>
          );
        })}
      </div>

      {/* Quick actions + templates */}
      <section className="sf-panel p-4">
        <h2 className="mb-3 text-base font-semibold">Quick Actions</h2>
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3 2xl:grid-cols-6">
          {ACTIONS.map(({ label, note, href, Icon, color }) => (
            <Link key={label} href={href} className="group flex items-center gap-3 rounded-xl border border-violet-400/20 bg-white/5 p-3 transition hover:border-purple-400/60 hover:bg-white/10">
              <span className="grid h-11 w-11 shrink-0 place-items-center rounded-xl" style={{ background: `${color}22`, color }}><Icon className="h-5 w-5" /></span>
              <span className="min-w-0 leading-tight">
                <span className="block text-sm font-semibold">{label}</span>
                <span className="block truncate text-xs text-violet-200/70">{note}</span>
              </span>
            </Link>
          ))}
        </div>
        {templates && templates.length > 0 && (
          <div className="mt-4">
            <div className="mb-2 flex items-center gap-2 text-sm text-violet-200/80"><LayoutTemplate className="h-4 w-4" /> Start from a template</div>
            <div className="flex gap-2 overflow-x-auto pb-1">
              {templates.slice(0, 8).map((t) => (
                <Link key={t.id} href={`/app/content?template=${t.id}`}
                  className="flex shrink-0 items-center gap-2 rounded-full border border-violet-400/25 bg-white/5 px-3 py-1.5 text-xs hover:border-purple-400/60">
                  {t.is_popular && <Sparkles className="h-3.5 w-3.5 text-fuchsia-300" />}{t.name}
                </Link>
              ))}
            </div>
          </div>
        )}
      </section>

      {/* Charts */}
      <div className="grid gap-4 xl:grid-cols-[1.6fr_1fr]">
        <section className="sf-panel p-4">
          <div className="mb-2 flex items-center justify-between">
            <h2 className="text-base font-semibold">Content Performance</h2>
            <span className="text-xs text-violet-200/70">Last 30 days · {num(totalMade)} made</span>
          </div>
          {totalMade === 0 ? <Empty text="Nothing created in the last 30 days yet. Use Create Content to start." /> : (
            <Bars labels={labels} height={230} series={[
              { label: "Posts", color: PAP.teal, data: d.performance.posts },
              { label: "Videos", color: PAP.blue, data: d.performance.videos },
              { label: "Images", color: PAP.gold, data: d.performance.images },
            ]} />
          )}
        </section>
        <section className="sf-panel p-4">
          <h2 className="mb-3 text-base font-semibold">Platform Performance</h2>
          {d.platforms.every((p) => !p.tried && !p.accounts) ? <Empty text="Connect an account in Integrations and publish to see results here." /> : (
            <ul className="space-y-3">
              {d.platforms.filter((p) => p.tried || p.accounts).map((p) => (
                <li key={p.platform} className="flex items-center gap-3 text-sm">
                  <BrandLogo brand={p.platform} size={30} />
                  <div className="min-w-0 flex-1">
                    <div className="mb-1 flex justify-between gap-2">
                      <span>{PLATFORM_LABEL[p.platform] ?? p.platform}</span>
                      <span className="text-xs text-violet-200/75">{num(p.posted)} posted · {p.rate == null ? "—" : `${p.rate}% success`}</span>
                    </div>
                    <Meter used={p.rate ?? 0} limit={100} higherIsBetter />
                  </div>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>

      <div className="grid gap-4 xl:grid-cols-[1.6fr_1fr]">
        <section className="sf-panel p-4">
          <div className="mb-3 flex items-center justify-between">
            <h2 className="text-base font-semibold">Recent Generations</h2>
            <Link href="/app/content" className="text-xs text-purple-300 hover:underline">View all</Link>
          </div>
          {d.recent.length === 0 ? <Empty text="Your generated images and videos will show here." /> : (
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
              {d.recent.map((a) => (
                <Link key={a.id} href="/app/content" className="group block">
                  <div className="relative aspect-square overflow-hidden rounded-xl border border-violet-400/20 bg-white/5">
                    {a.kind === "video"
                      ? <video src={`/api/assets/${a.id}/file`} muted preload="metadata" className="h-full w-full object-cover" />
                      : <img src={`/api/assets/${a.id}/file`} alt={a.title} loading="lazy" className="h-full w-full object-cover transition group-hover:scale-105" />}
                    <span className="absolute left-1.5 top-1.5 rounded-md bg-black/60 px-1.5 text-[10px] uppercase">{a.kind}</span>
                  </div>
                  <div className="mt-1 truncate text-xs">{a.title}</div>
                  <div className="text-[11px] text-violet-200/60">{timeAgo(a.created_at)}</div>
                </Link>
              ))}
            </div>
          )}
        </section>
        <section className="sf-panel p-4">
          <div className="mb-3 flex items-center justify-between">
            <h2 className="text-base font-semibold">Upcoming Schedule</h2>
            <Link href="/app/calendar" className="text-xs text-purple-300 hover:underline">Open calendar</Link>
          </div>
          {d.upcoming.length === 0 ? <Empty text="No posts scheduled. Pick a date in the Calendar." /> : (
            <ul className="space-y-2">
              {d.upcoming.map((u) => (
                <li key={u.id} className="flex items-center gap-3 rounded-xl border border-violet-400/15 bg-white/5 p-2">
                  <div className="h-11 w-11 shrink-0 overflow-hidden rounded-lg bg-white/10">
                    {u.thumb ? <img src={`/api/assets/${u.thumb}/file`} alt="" className="h-full w-full object-cover" /> : <FileText className="m-3 h-5 w-5 text-violet-200/60" />}
                  </div>
                  <div className="min-w-0 flex-1">
                    <div className="truncate text-sm font-medium">{u.title}</div>
                    <div className="text-xs text-violet-200/70">{dateText(u.scheduled_at, true)}</div>
                  </div>
                  {u.scheduled_platform && <BrandLogo brand={u.scheduled_platform} size={24} />}
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>
      <p className="text-center text-[11px] text-violet-200/50">Plan limits: {limitText(lim.ai_content)} AI generations, {limitText(lim.video)} videos per month. Numbers update every 30 seconds.</p>
    </div>
  );
}

function greeting() {
  const h = new Date().getHours();
  return h < 12 ? "Good morning" : h < 17 ? "Good afternoon" : "Good evening";
}

 