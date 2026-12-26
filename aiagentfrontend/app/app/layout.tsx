
"use client";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import {
  Bell, Bot, CalendarDays, ChartNoAxesCombined, ChevronDown, CircleHelp, ClipboardList,
  FileText, Flame, Home, LayoutGrid, LifeBuoy, LogOut, Megaphone, Network, Settings, X,
} from "lucide-react";
import { LogoMark } from "@/components/LogoMark";
import { ThemeToggle } from "@/components/ThemeToggle";
import { BusinessPermission } from "@/components/BusinessPermission";
import { SwitchPortalButton } from "@/components/SwitchPortal";
import { api, whoAmI } from "@/lib/api";
import { timeAgo } from "@/lib/format";

type User = { name: string; email: string; plan: string; role?: string; has_admin?: boolean };
type Note = { id: number; kind: string; tab: string; text: string; at: string; read: boolean; href: string };
type NoteRes = { items: Note[]; unread: number; by_tab: Record<string, number> };

const SIDE = [
  [Home, "Home", "/app/dashboard", ""],
  [Bot, "Agents", "/app/agents", ""],
  [Network, "Workflows", "/app/workflow", ""],
  [FileText, "Content", "/app/content", ""],
  [Flame, "Viral Content", "/app/viral", ""],
  [CalendarDays, "Calendar", "/app/calendar", ""],
  [ChartNoAxesCombined, "Analytics", "/app/analytics", ""],
  [LayoutGrid, "Integrations", "/app/integrations", ""],
  [Settings, "Settings", "/app/settings", ""],
  [ClipboardList, "Pending Actions", "/app/pending", "pending"],
  [LifeBuoy, "Support", "/app/support", "support"],
] as const;
// Top menu from the Home design (shown on wide screens)
const TOP = [
  ["Home", "/app/dashboard"], ["Workflow", "/app/workflow"], ["Content", "/app/content"],
  ["Calendar", "/app/calendar"], ["Analytics", "/app/analytics"], ["Integrations", "/app/integrations"],
] as const;
type Announcement = { id: number; title: string; message: string; type: string };
const NEEDS_ACCOUNTS = ["/app/agents", "/app/workflow", "/app/content", "/app/calendar", "/app/analytics"];

const tabOf = (path: string) => {
  const hit = SIDE.find(([, , href, tab]) => tab && (path === href || path.startsWith(href + "/")));
  return hit ? hit[3] : "";
};

export default function AppLayout({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const pathname = usePathname();
  const [user, setUser] = useState<User | null>(null);
  const [menu, setMenu] = useState(false);
  const [bell, setBell] = useState(false);
  const [notes, setNotes] = useState<Note[]>([]);
  const [unread, setUnread] = useState(0);
  const [byTab, setByTab] = useState<Record<string, number>>({});
  const [accounts, setAccounts] = useState<number | null>(null);
  const [news, setNews] = useState<Announcement[]>([]);
  const menuRef = useRef<HTMLDivElement>(null);
  const bellRef = useRef<HTMLDivElement>(null);
  const pathRef = useRef(pathname);
  useEffect(() => { pathRef.current = pathname; }, [pathname]);

  useEffect(() => {
    return whoAmI<User>((u) => (u.role === "super_admin" ? router.replace("/admin/dashboard") : setUser(u)), () => router.replace("/login"));
  }, [router]);

  const loadNotes = useCallback(async () => {
    try {
      let r = await api<NoteRes>("/notifications");
      const tab = tabOf(pathRef.current);
      if (tab && (r.by_tab[tab] ?? 0) > 0) { // you are looking at that tab now, so its red dot goes away
        await api("/notifications/read", { method: "POST", body: JSON.stringify({ tab }) });
        r = await api<NoteRes>("/notifications");
      }
      setNotes(r.items); setUnread(r.unread); setByTab(r.by_tab);
    } catch {
      /* the next refresh will try again */
    }
  }, []);

  useEffect(() => { // refresh the bell when the page changes
    if (!user) return;
    const t = setTimeout(loadNotes, 0);
    return () => clearTimeout(t);
  }, [user, pathname, loadNotes]);
  useEffect(() => {
    if (!user) return;
    const t = setInterval(loadNotes, 15000);
    return () => clearInterval(t);
  }, [user, loadNotes]);
  useEffect(() => {
    if (!user) return;
    api<{ connections: unknown[] }>("/connections").then((r) => setAccounts(r.connections.length)).catch(() => {});
  }, [user, pathname]);

  useEffect(() => {
    if (!user) return;
    api<Announcement[]>("/announcements/active").then(setNews).catch(() => {});
  }, [user]);
  function dismiss(id: number) {
    setNews((n) => n.filter((a) => a.id !== id));
    api(`/announcements/${id}/dismiss`, { method: "POST" }).catch(() => {});
  }

  useEffect(() => {
    const close = (e: MouseEvent) => {
      if (menuRef.current && !menuRef.current.contains(e.target as Node)) setMenu(false);
      if (bellRef.current && !bellRef.current.contains(e.target as Node)) setBell(false);
    };
    document.addEventListener("mousedown", close);
    return () => document.removeEventListener("mousedown", close);
  }, []);

  const active = (href: string) => pathname === href || pathname.startsWith(href + "/");

  async function logout() {
    await api("/auth/logout", { method: "POST" });
    router.replace("/login");
  }
  function openNote(n: Note) {
    api("/notifications/read", { method: "POST", body: JSON.stringify({ id: n.id }) })
      .catch(() => {})
      .finally(() => { setBell(false); loadNotes(); router.push(n.href); });
  }
  function readAll() {
    api("/notifications/read", { method: "POST", body: JSON.stringify({}) }).then(loadNotes).catch(() => {});
  }

  if (!user) return <div className="sf-bg grid h-screen place-items-center text-white">Loading…</div>;

  const showBanner = accounts === 0 && NEEDS_ACCOUNTS.some((p) => pathname.startsWith(p));

  return (
    <div className="sf-bg flex h-screen flex-col text-white">
      <header className="sf-topbar flex items-center justify-between px-3 py-2.5 sm:px-5">
        <div className="flex items-center gap-3">
          <LogoMark size={42} />
          <div className="leading-tight">
            <div className="hidden text-xl font-bold sm:block">PAPACADEMY<span className="text-purple-400"> Social Media</span></div>
            <div className="hidden text-[11px] text-violet-200/70 sm:block">AI Social Media Agent Studio</div>
          </div>
        </div>

        <nav className="hidden items-center gap-1 rounded-full border border-violet-400/25 bg-white/5 p-1 xl:flex">
          {TOP.map(([label, href]) => (
            <Link key={href} href={href}
              className={`rounded-full px-4 py-1.5 text-sm font-medium transition ${
                active(href) ? "sf-pill-active" : "text-violet-200/85 hover:bg-white/5 hover:text-white"}`}>
              {label}
            </Link>
          ))}
        </nav>

        <div className="flex items-center gap-2">
          <ThemeToggle />
          <div className="relative" ref={bellRef}>
            <button type="button" aria-label="Notifications" onClick={() => { setMenu(false); setBell(!bell); }}
              className="relative grid h-10 w-10 place-items-center rounded-full border border-violet-400/40 bg-white/5 hover:bg-white/10">
              <Bell className="h-5 w-5" />
              {unread > 0 && <span aria-label="New notifications" className="absolute right-2 top-2 h-2.5 w-2.5 rounded-full bg-red-500 ring-2 ring-[#0b1a33]" />}
            </button>
            {bell && (
              <div className="sf-panel absolute right-0 z-30 mt-2 max-h-[70vh] w-96 max-w-[80vw] overflow-y-auto p-2 text-sm">
                <div className="flex items-center justify-between px-3 py-2">
                  <span className="font-semibold">Notifications</span>
                  {unread > 0 && <button type="button" onClick={readAll} className="text-xs text-violet-200/80 hover:text-white">Mark all as read</button>}
                </div>
                {notes.length === 0 && <p className="px-3 pb-3 text-xs text-violet-200/70">Nothing yet.</p>}
                {notes.map((n) => (
                  <button key={n.id} type="button" onClick={() => openNote(n)}
                    className="flex w-full items-start gap-2 rounded-lg px-3 py-2 text-left hover:bg-white/10">
                    <span className={`mt-1.5 h-2 w-2 shrink-0 rounded-full ${n.read ? "bg-transparent" : "bg-red-500"}`} />
                    <span className="min-w-0">
                      <span className="line-clamp-3 block">{n.text}</span>
                      <span className="block text-xs text-violet-200/60">{timeAgo(n.at)}</span>
                    </span>
                  </button>
                ))}
              </div>
            )}
          </div>
          <Link href="/app/support" aria-label="Help and support"
            className="grid h-10 w-10 place-items-center rounded-full border border-violet-400/40 bg-white/5 hover:bg-white/10">
            <CircleHelp className="h-5 w-5" />
          </Link>

          <div className="relative" ref={menuRef}>
            <button type="button" onClick={() => { setBell(false); setMenu(!menu); }} aria-label="Profile menu"
              className="flex items-center gap-2 rounded-full py-1 pl-1 pr-2 hover:bg-white/5">
              <span className="grid h-10 w-10 place-items-center rounded-full bg-gradient-to-br from-purple-500 to-cyan-400 font-bold">
                {user.name.charAt(0).toUpperCase()}
              </span>
              <span className="hidden text-left leading-tight sm:block">
                <span className="block text-sm font-semibold">{user.name}</span>
                <span className="mt-0.5 inline-block rounded-md bg-purple-600/60 px-1.5 text-[10px]">{user.plan}</span>
              </span>
              <ChevronDown className="h-4 w-4 text-violet-200/70" />
            </button>
            {menu && (
              <div className="sf-panel absolute right-0 z-30 mt-2 w-56 p-2 text-sm">
                <div className="px-3 py-2">
                  <div className="font-semibold">{user.name}</div>
                  <div className="truncate text-xs text-violet-200/70">{user.email}</div>
                  <div className="mt-1 text-xs text-purple-300">User</div>
                </div>
                <Link href="/app/settings" onClick={() => setMenu(false)} className="flex items-center gap-2 rounded-lg px-3 py-2 hover:bg-white/10">
                  <Settings className="h-4 w-4" /> Settings
                </Link>
                {user.has_admin && <SwitchPortalButton to="admin" className="flex w-full items-center gap-2 rounded-lg px-3 py-2 text-left hover:bg-white/10" />}
                <button type="button" onClick={logout} className="flex w-full items-center gap-2 rounded-lg px-3 py-2 text-left hover:bg-white/10">
                  <LogOut className="h-4 w-4" /> Log out
                </button>
              </div>
            )}
          </div>
        </div>
      </header>

      <div className="flex min-h-0 flex-1 gap-3 px-3 pb-3">
        <aside className="sf-panel flex w-[88px] shrink-0 flex-col items-center gap-1.5 overflow-y-auto py-3">
          {SIDE.map(([Icon, label, href, tab]) => (
            <Link key={label} href={href} aria-label={label}
              className={`relative flex w-[72px] flex-col items-center gap-1 rounded-xl px-1 py-2 text-center text-[11px] leading-tight transition ${
                active(href) ? "sf-nav-active text-white" : "text-violet-200/80 hover:bg-white/5 hover:text-white"
              }`}>
              <Icon className="h-5 w-5" />
              {label}
              {tab && (byTab[tab] ?? 0) > 0 && (
                <span aria-label="New" className="absolute right-3 top-1 h-2.5 w-2.5 rounded-full bg-red-500 ring-2 ring-[#0b1a33]" />
              )}
            </Link>
          ))}
        </aside>
        <main className="min-w-0 flex-1 overflow-auto">
          {news.slice(0, 2).map((a) => (
            <div key={a.id} className="mb-3 flex items-start gap-3 rounded-xl border border-cyan-300/40 bg-cyan-400/10 px-4 py-2.5 text-sm">
              <Megaphone className="mt-0.5 h-4 w-4 shrink-0 text-cyan-300" />
              <div className="min-w-0 flex-1"><b>{a.title}</b> <span className="text-violet-100/90">{a.message}</span></div>
              <button type="button" aria-label="Dismiss" onClick={() => dismiss(a.id)} className="text-violet-200/70 hover:text-white">
                <X className="h-4 w-4" />
              </button>
            </div>
          ))}
          {showBanner && (
            <div className="mb-3 flex flex-wrap items-center justify-between gap-2 rounded-xl border border-amber-400/40 bg-amber-400/10 px-4 py-2.5 text-sm text-amber-200">
              <span>No social media account is connected yet. Go to the <b>Integrations</b> tab and connect first.</span>
              <Link href="/app/integrations" className="sf-btn px-4 py-1.5 text-xs">Go to Integrations</Link>
            </div>
          )}
          {children}
          <BusinessPermission />
        </main>
      </div>
    </div>
  );
}