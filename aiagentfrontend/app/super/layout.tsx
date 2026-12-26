"use client";
// Super Admin portal: the platform owner. Creates client admins and decides which Admin Portal tabs each one may use.
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import { Bell, ChevronDown, Crown, FileSpreadsheet, Gauge, KeyRound, LayoutDashboard, LogOut, PanelsTopLeft, ShieldAlert, UserCog, Users, type LucideIcon } from "lucide-react";
import { LogoMark } from "@/components/LogoMark";
import { ThemeToggle } from "@/components/ThemeToggle";
import { SwitchPortalButton } from "@/components/SwitchPortal";
import { api, whoAmI } from "@/lib/api";
import { initials, timeAgo } from "@/lib/format";

type Me = { name: string; email: string; role?: string; admin_role?: string; has_user?: boolean };
type Note = { id: number; kind: string; tab: string; text: string; at: string; read: boolean; href: string };
type NoteRes = { items: Note[]; unread: number; by_tab: Record<string, number> };

const NAV: { label: string; href: string; Icon: LucideIcon; tab?: string }[] = [
  { label: "Dashboard", href: "/super/dashboard", Icon: LayoutDashboard },
  { label: "Users", href: "/super/users", Icon: Users },
  { label: "Admins (Clients)", href: "/super/admins", Icon: UserCog },
  { label: "Permissions", href: "/super/permissions", Icon: KeyRound, tab: "permissions" },
  { label: "Business Control", href: "/super/business", Icon: ShieldAlert, tab: "business" },
  { label: "Daily Reports", href: "/super/reports", Icon: FileSpreadsheet },
  { label: "Limits and Credits", href: "/super/limits", Icon: Gauge },
  { label: "Admin Portal (all tabs)", href: "/admin/dashboard", Icon: PanelsTopLeft },
];

// Notifications open the matching page: Super Admin pages, or the Admin Portal (where the Super Admin sees every admin's data).
function superHref(n: Note) {
  if (n.href.startsWith("/super/") || n.href.startsWith("/admin/")) return n.href;
  if (n.tab === "services") return "/admin/ai-models";
  if (n.tab === "users") return "/super/users";
  if (n.tab === "business") return "/super/business";
  if (n.tab === "permissions" || n.tab === "access") return "/super/permissions";
  return "/super/dashboard";
}

export default function SuperLayout({ children }: { children: ReactNode }) {
  const router = useRouter();
  const pathname = usePathname();
  const [me, setMe] = useState<Me | null>(null);
  const [notes, setNotes] = useState<Note[]>([]);
  const [unread, setUnread] = useState(0);
  const [byTab, setByTab] = useState<Record<string, number>>({});
  const [bell, setBell] = useState(false);
  const [menu, setMenu] = useState(false);
  const bellRef = useRef<HTMLDivElement>(null);
  const menuRef = useRef<HTMLDivElement>(null);

  // Only the super admin may be here. A client admin goes to the Admin Portal, a user to the app.
  useEffect(() => {
    return whoAmI<Me>((u) => {
        if (u.role === "super_admin" && u.admin_role === "superadmin") setMe(u);
        else router.replace(u.role === "super_admin" ? "/admin/dashboard" : "/app/dashboard");
      }, () => router.replace("/login"));
  }, [router]);

  const load = useCallback(() => {
    api<NoteRes>("/notifications").then((r) => { setNotes(r.items); setUnread(r.unread); setByTab(r.by_tab); }).catch(() => {});
  }, []);
  useEffect(() => { if (me) load(); }, [me, pathname, load]);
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
      .finally(() => { setBell(false); load(); router.push(superHref(n)); });
  }
  function readAll() {
    api("/notifications/read", { method: "POST", body: JSON.stringify({}) }).then(load).catch(() => {});
  }

  const active = (href: string) => pathname === href || pathname.startsWith(href + "/");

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
          <Crown className="h-4 w-4 text-amber-300" /> SUPER ADMIN PORTAL
        </span>

        <div className="ml-auto flex items-center gap-2">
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
          <div className="relative" ref={menuRef}>
            <button type="button" aria-label="Profile menu" onClick={() => { setBell(false); setMenu(!menu); }}
              className="flex items-center gap-2 rounded-full py-1 pl-1 pr-2 hover:bg-white/5">
              <span className="grid h-10 w-10 place-items-center rounded-full bg-gradient-to-br from-purple-500 to-cyan-400 font-bold">{initials(me.name)}</span>
              <span className="hidden text-left leading-tight sm:block">
                <span className="block text-sm font-semibold">{me.name}</span>
                <span className="mt-0.5 inline-block rounded-md bg-purple-600/60 px-1.5 text-[10px]">Super Admin</span>
              </span>
              <ChevronDown className="h-4 w-4 text-violet-200/70" />
            </button>
            {menu && (
              <div className="sf-panel absolute right-0 z-30 mt-2 w-60 p-2 text-sm">
                <div className="px-3 py-2">
                  <div className="font-semibold">{me.name}</div>
                  <div className="truncate text-xs text-violet-200/70">{me.email}</div>
                  <div className="mt-1 text-xs text-amber-300">Super Admin</div>
                </div>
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
        <aside className="sf-panel flex w-[230px] shrink-0 flex-col p-3">
          <nav className="flex flex-1 flex-col gap-1">
            {NAV.map(({ label, href, Icon, tab }) => (
              <Link key={href} href={href}
                className={`relative flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm transition ${
                  active(href) ? "sf-nav-active text-white" : "text-violet-100/85 hover:bg-white/5 hover:text-white"
                }`}>
                <Icon className="h-5 w-5 shrink-0" /> {label}
                {tab && (byTab[tab] ?? 0) > 0 && <span aria-label="New" className="absolute right-3 top-1/2 h-2.5 w-2.5 -translate-y-1/2 rounded-full bg-red-500 ring-2 ring-[#0b1a33]" />}
              </Link>
            ))}
          </nav>
          <div className="mt-3 rounded-xl border border-violet-400/30 bg-white/5 p-3 text-xs leading-relaxed text-violet-200/80">
            <div className="mb-1 flex items-center gap-2 text-sm font-semibold text-white"><Crown className="h-4 w-4 text-amber-300" /> How it works</div>
            See every user in Users. Create an admin for a client (pick their user account if they have one), then turn on the tabs they paid for in Permissions.
          </div>
        </aside>
        <main className="min-w-0 flex-1 overflow-auto">{children}</main>
      </div>
    </div>
  );
}
