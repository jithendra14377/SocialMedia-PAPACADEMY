"use client";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import {
  Bell, ChartNoAxesCombined, ChevronDown, CircleHelp, ClipboardCheck, Cpu, Crown, Database, FileSpreadsheet, FileText, Gauge,
  Home, Lock, LogOut, Megaphone, MessageCircle, Network, Search, Settings, Share2, ShieldCheck, Users, type LucideIcon,
} from "lucide-react";
import { LogoMark } from "@/components/LogoMark";
import { ThemeToggle } from "@/components/ThemeToggle";
import { LockedTab, type AccessTab } from "@/components/LockedTab";
import { SwitchPortalButton } from "@/components/SwitchPortal";
import { api, whoAmI } from "@/lib/api";
import { initials, timeAgo } from "@/lib/format";

type Me = { name: string; email: string; role?: string; admin_role?: string; company?: string; has_user?: boolean };
type Note = { id: number; kind: string; tab: string; text: string; at: string; read: boolean; href: string };
type NoteRes = { items: Note[]; unread: number; by_tab: Record<string, number> };

// key = the tab name the Super Admin turns on or off (see access.py); tab = the notification group for the red dot.
// adminOnly = not shown to the Super Admin, who has Daily Reports in the Super Admin portal.
const NAV: { label: string; href: string; Icon: LucideIcon; key: string; tab?: string; adminOnly?: boolean }[] = [
  { label: "Admin Dashboard", href: "/admin/dashboard", Icon: Home, key: "dashboard" },
  { label: "Daily Reports", href: "/admin/daily-reports", Icon: FileSpreadsheet, key: "", adminOnly: true },
  { label: "Approval Workflows", href: "/admin/approvals", Icon: ClipboardCheck, key: "approvals", tab: "approvals" },
  { label: "User Management", href: "/admin/users", Icon: Users, key: "users", tab: "users" },
  { label: "Plans & Subscriptions", href: "/admin/plans", Icon: Database, key: "plans", tab: "billing" },
  { label: "Usage & Quotas", href: "/admin/usage", Icon: Gauge, key: "usage", tab: "usage" },
  { label: "Content Moderation", href: "/admin/moderation", Icon: ShieldCheck, key: "moderation", tab: "moderation" },
  { label: "AI Model Management", href: "/admin/ai-models", Icon: Cpu, key: "ai-models" },
  { label: "Integrations Management", href: "/admin/integrations", Icon: Share2, key: "integrations" },
  { label: "Workflows (Templates)", href: "/admin/workflows", Icon: Network, key: "workflows" },
  { label: "System Settings", href: "/admin/settings", Icon: Settings, key: "settings" },
  { label: "Reports & Analytics", href: "/admin/reports", Icon: ChartNoAxesCombined, key: "reports" },
  { label: "Audit Logs", href: "/admin/audit", Icon: FileText, key: "audit" },
  { label: "Announcements", href: "/admin/announcements", Icon: Megaphone, key: "announcements" },
  { label: "Support & Tickets", href: "/admin/support", Icon: MessageCircle, key: "support", tab: "support" },
];
const KEY_OF_PATH: Record<string, string> = { review: "moderation" }; // older routes that belong to a tab

function keyOf(path: string) {
  const seg = path.split("/")[2] ?? "";
  return KEY_OF_PATH[seg] ?? NAV.find((n) => n.href === `/admin/${seg}`)?.key ?? "";
}

const tabOf = (path: string) => NAV.find((n) => n.tab && (path === n.href || path.startsWith(n.href + "/")))?.tab ?? "";

export default function AdminLayout({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const pathname = usePathname();
  const [me, setMe] = useState<Me | null>(null);
  const [notes, setNotes] = useState<Note[]>([]);
  const [unread, setUnread] = useState(0);
  const [byTab, setByTab] = useState<Record<string, number>>({});
  const [online, setOnline] = useState<boolean | null>(null);
  const [bell, setBell] = useState(false);
  const [menu, setMenu] = useState(false);
  const [tabs, setTabs] = useState<AccessTab[] | null>(null);
  const bellRef = useRef<HTMLDivElement>(null);
  const menuRef = useRef<HTMLDivElement>(null);
  const pathRef = useRef(pathname);
  useEffect(() => { pathRef.current = pathname; }, [pathname]);

  useEffect(() => {
    return whoAmI<Me>((u) => {
        // Client admins and the Super Admin (who may open every tab and sees all admins' data) use this portal.
        if (u.role === "super_admin") setMe(u);
        else router.replace("/app/dashboard");
      }, () => router.replace("/login"));
  }, [router]);

  const load = useCallback(async () => {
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
    api("/health").then(() => setOnline(true)).catch(() => setOnline(false));
  }, []);

  const loadAccess = useCallback(async () => {
    try {
      const r = await api<{ role: string; tabs: AccessTab[] }>("/admin/my-access");
      setTabs(r.tabs);
    } catch {
      setTabs([]);
    }
  }, []);
  useEffect(() => { // which tabs this admin may open (checked again on every page change)
    if (!me) return;
    let live = true;
    api<{ role: string; tabs: AccessTab[] }>("/admin/my-access")
      .then((r) => { if (live) setTabs(r.tabs); })
      .catch(() => { if (live) setTabs([]); });
    return () => { live = false; };
  }, [me, pathname]);

  useEffect(() => { // refresh the bell when the page changes
    if (!me) return;
    const t = setTimeout(load, 0);
    return () => clearTimeout(t);
  }, [me, pathname, load]);
  useEffect(() => {
    if (!me) return;
    const t = setInterval(load, 15000);
    return () => clearInterval(t);
  }, [me, load]);

  useEffect(() => {
    const close = (e: MouseEvent) => {
      if (bellRef.current && !bellRef.current.contains(e.target as Node)) setBell(false);
      if (menuRef.current && !menuRef.current.contains(e.target as Node)) setMenu(false);
    };
    document.addEventListener("mousedown", close);
    return () => document.removeEventListener("mousedown", close);
  }, []);

  async function logout() {
    await api("/auth/logout", { method: "POST" });
    router.replace("/login");
  }
  function openNote(n: Note) {
    api("/notifications/read", { method: "POST", body: JSON.stringify({ id: n.id }) })
      .catch(() => {})
      .finally(() => { setBell(false); load(); router.push(n.href); });
  }
  function readAll() {
    api("/notifications/read", { method: "POST", body: JSON.stringify({}) }).then(load).catch(() => {});
  }

  const active = (href: string) => pathname === href || pathname.startsWith(href + "/");
  const isSuper = me?.admin_role === "superadmin";
  const accessOf = (key: string) => tabs?.find((t) => t.key === key);
  const locked = (key: string) => !isSuper && tabs !== null && accessOf(key)?.open === false;
  const here = keyOf(pathname);
  const hereLocked = here && locked(here) ? accessOf(here) : undefined;

  if (!me) return <div className="sf-bg grid h-screen place-items-center text-white">Loading…</div>;

  return (
    <div className="sf-bg flex h-screen flex-col text-white">
      <header className="sf-topbar flex items-center gap-4 px-3 py-2.5 sm:px-5">
        <div className="flex items-center gap-3">
          <LogoMark size={44} />
          <div className="leading-tight">
            <div className="hidden text-xl font-bold sm:block">PAPACADEMY<span className="text-purple-400"> Social Media</span></div>
            <div className="hidden text-[11px] text-violet-200/70 sm:block">AI Social Media Agent Studio</div>
          </div>
        </div>
        <span className="hidden items-center gap-2 rounded-xl border border-amber-400/50 bg-amber-400/10 px-3 py-1.5 text-sm font-semibold text-amber-200 md:flex">
          <Crown className="h-4 w-4 text-amber-300" /> ADMIN PORTAL{me.company ? ` · ${me.company}` : ""}
        </span>
        {isSuper && (
          <Link href="/super/dashboard" className="hidden rounded-xl border border-amber-400/50 px-3 py-1.5 text-sm font-semibold text-amber-200 hover:bg-white/10 xl:block">
            Super Admin Portal
          </Link>
        )}
        <form role="search" onSubmit={(e) => {
            e.preventDefault();
            const q = new FormData(e.currentTarget).get("q")?.toString().trim() ?? "";
            if (q) router.push(`/admin/users?q=${encodeURIComponent(q)}`);
          }} className="relative ml-auto hidden max-w-md flex-1 lg:block">
          <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-violet-200/60" />
          <input name="q" placeholder="Search users by name, email, phone or User ID…"
            className="h-10 w-full rounded-xl border border-violet-400/30 bg-white/5 pl-9 pr-3 text-sm outline-none focus:border-cyan-300" />
        </form>

        <div className="ml-auto flex items-center gap-2 lg:ml-0">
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
          <Link href="/admin/support" aria-label="Support & Tickets" className="grid h-10 w-10 place-items-center rounded-full border border-violet-400/40 bg-white/5 hover:bg-white/10">
            <CircleHelp className="h-5 w-5" />
          </Link>
          <div className="relative" ref={menuRef}>
            <button type="button" aria-label="Profile menu" onClick={() => { setBell(false); setMenu(!menu); }}
              className="flex items-center gap-2 rounded-full py-1 pl-1 pr-2 hover:bg-white/5">
              <span className="grid h-10 w-10 place-items-center rounded-full bg-gradient-to-br from-purple-500 to-cyan-400 font-bold">{initials(me.name)}</span>
              <span className="hidden text-left leading-tight sm:block">
                <span className="block text-sm font-semibold">{me.name}</span>
                <span className="mt-0.5 inline-block rounded-md bg-purple-600/60 px-1.5 text-[10px]">{isSuper ? "Super Admin" : "Admin"}</span>
              </span>
              <ChevronDown className="h-4 w-4 text-violet-200/70" />
            </button>
            {menu && (
              <div className="sf-panel absolute right-0 z-30 mt-2 w-56 p-2 text-sm">
                <div className="px-3 py-2">
                  <div className="font-semibold">{me.name}</div>
                  <div className="truncate text-xs text-violet-200/70">{me.email}</div>
                  <div className="mt-1 text-xs text-amber-300">{isSuper ? "Super Admin" : `Admin${me.company ? ` · ${me.company}` : ""}`}</div>
                </div>
                {isSuper && (
                  <Link href="/super/dashboard" className="flex w-full items-center gap-2 rounded-lg px-3 py-2 text-left hover:bg-white/10">
                    <Crown className="h-4 w-4" /> Super Admin Portal
                  </Link>
                )}
                {me.has_user && <SwitchPortalButton to="user" className="flex w-full items-center gap-2 rounded-lg px-3 py-2 text-left hover:bg-white/10" />}
                <button type="button" onClick={logout} className="flex w-full items-center gap-2 rounded-lg px-3 py-2 text-left hover:bg-white/10">
                  <LogOut className="h-4 w-4" /> Log out
                </button>
              </div>
            )}
          </div>
        </div>
      </header>

      <div className="flex min-h-0 flex-1 gap-3 px-3 pb-3">
        <aside className="sf-panel flex w-[250px] shrink-0 flex-col p-3">
          <nav className="flex flex-1 flex-col gap-1 overflow-y-auto">
            {NAV.filter((n) => !n.adminOnly || !isSuper).map(({ label, href, Icon, key, tab }) => (
              <Link key={href} href={href}
                className={`relative flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm transition ${
                  active(href) ? "sf-nav-active text-white" : "text-violet-100/85 hover:bg-white/5 hover:text-white"
                }`}>
                <Icon className="h-5 w-5 shrink-0" /> <span className="truncate">{label}</span>
                {locked(key) && <Lock aria-label="Locked" className="ml-auto h-4 w-4 shrink-0 text-amber-300" />}
                {!locked(key) && tab && (byTab[tab] ?? 0) > 0 && <span aria-label="New" className="absolute right-3 top-1/2 h-2.5 w-2.5 -translate-y-1/2 rounded-full bg-red-500 ring-2 ring-[#0b1a33]" />}
              </Link>
            ))}
          </nav>
          <div className="mt-3 flex items-center gap-3 rounded-xl border border-violet-400/30 bg-white/5 p-3">
            <Crown className="h-8 w-8 shrink-0 text-amber-300" />
            <div className="min-w-0 flex-1 leading-tight">
              <div className="text-sm font-semibold">Platform Health</div>
              <div className={`flex items-center gap-1.5 text-xs ${online === false ? "text-red-300" : "text-emerald-300"}`}>
                <span className={`h-2 w-2 rounded-full ${online === false ? "bg-red-400" : online ? "bg-emerald-400" : "bg-slate-400"}`} />
                {online === null ? "Checking…" : online ? "Backend online" : "Backend not reachable"}
              </div>
            </div>
          </div>
        </aside>
        <main className="min-w-0 flex-1 overflow-auto">
          {!isSuper && tabs === null ? <div className="py-16 text-center text-sm text-violet-200/70">Loading…</div>
            : hereLocked ? <LockedTab tab={hereLocked} onRequested={loadAccess} /> : children}
        </main>
      </div>
    </div>
  );
}
