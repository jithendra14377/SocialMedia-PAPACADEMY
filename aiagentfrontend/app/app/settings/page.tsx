"use client";
/* eslint-disable @next/next/no-img-element */
// Settings of one user: profile, password, look, emails, brand kit, plan and today's credits.
import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import { Bell, Building2, Camera, CreditCard, Lock, Monitor, Moon, Palette, Settings, Share2, Sun, User } from "lucide-react";
import { BrandTab, type Kit } from "@/components/ContentExtras";
import { useMyBusiness } from "@/components/ContentFrozen";
import { Credits, useCredits } from "@/components/Credits";
import { api } from "@/lib/api";
import { applyTheme, storedTheme, type ThemePref } from "@/lib/theme";

type Me = { name: string; email: string; plan: string; prefs: { notifications: Record<string, boolean> } };
const MENU = [[User, "Profile", "profile"], [Lock, "Password", "password"], [Sun, "Look", "look"], [Bell, "Emails", "emails"],
  [CreditCard, "Plan and credits", "plan"], [Building2, "My business", "business"], [Palette, "Brand kit", "brand"]] as const;

function Card({ id, title, sub, children }: { id: string; title: string; sub?: string; children: React.ReactNode }) {
  return (
    <section id={`set-${id}`} className="sf-panel scroll-mt-2 p-5">
      <h2 className="font-bold">{title}</h2>
      {sub && <p className="mt-0.5 text-sm text-violet-200/70">{sub}</p>}
      <div className="mt-3">{children}</div>
    </section>
  );
}

export default function SettingsPage() {
  const [me, setMe] = useState<Me | null>(null);
  const [kit, setKit] = useState<Kit | null>(null);
  const [name, setName] = useState("");
  const [theme, setTheme] = useState<ThemePref>(() => storedTheme());
  const [photo, setPhoto] = useState(0);
  const [noPhoto, setNoPhoto] = useState(false);
  const [pw, setPw] = useState({ cur: "", nw: "", cf: "" });
  const [note, setNote] = useState<{ ok: boolean; text: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const file = useRef<HTMLInputElement>(null);
  const { items: credits } = useCredits();
  const { mine } = useMyBusiness();

  const load = useCallback(() => {
    api<{ me: Me }>("/settings").then((d) => { setMe(d.me); setName(d.me.name); }).catch((e) => setNote({ ok: false, text: (e as Error).message }));
    api<Kit>("/me/brand-kit").then(setKit).catch(() => {});
  }, []);
  useEffect(() => { load(); }, [load]);

  async function run(done: string, fn: () => Promise<unknown>) {
    setBusy(true); setNote(null);
    try { await fn(); setNote({ ok: true, text: done }); }
    catch (e) { setNote({ ok: false, text: (e as Error).message }); }
    finally { setBusy(false); }
  }
  const save = (body: object) => api("/settings/me", { method: "PUT", body: JSON.stringify(body) });

  function sendPhoto(f: File) {
    run("Your photo is saved.", async () => {
      const fd = new FormData(); fd.append("file", f);
      await api("/me/photo", { method: "POST", body: fd });
      setNoPhoto(false); setPhoto((v) => v + 1);
    });
  }
  function savePassword(e: React.FormEvent) {
    e.preventDefault();
    if (pw.nw !== pw.cf) { setNote({ ok: false, text: "The two new passwords are not the same." }); return; }
    run("Your password is changed.", async () => {
      await api("/auth/change-password", { method: "POST", body: JSON.stringify({ current: pw.cur, new: pw.nw }) });
      setPw({ cur: "", nw: "", cf: "" });
    });
  }

  if (!me) return <p className="sf-panel p-8 text-center text-sm">{note?.text ?? "Loading…"}</p>;
  const mail = me.prefs.notifications.email !== false;
  const pass = (k: keyof typeof pw, label: string, auto: string) => (
    <label className="block text-xs text-violet-200/80">{label}
      <input type="password" required autoComplete={auto} value={pw[k]} onChange={(e) => setPw({ ...pw, [k]: e.target.value })} className="sf-input mt-1 h-10 w-full" />
    </label>
  );

  return (
    <div className="pb-4">
      <div className="sf-panel mb-3 flex items-center gap-3 px-5 py-3">
        <Settings className="h-9 w-9 text-purple-300" />
        <div><h1 className="text-2xl font-bold leading-tight">Settings</h1><p className="text-sm text-violet-200/70">Your profile, your brand and your emails.</p></div>
      </div>
      {note && <p role="status" className={`mb-3 rounded-lg px-3 py-2 text-sm ${note.ok ? "bg-emerald-400/10 text-emerald-300" : "bg-red-500/15 text-red-300"}`}>{note.text}</p>}
      <div className="grid gap-3 lg:grid-cols-[230px_1fr]">
        <nav aria-label="Settings sections" className="sf-panel self-start p-3 lg:sticky lg:top-0">
          {MENU.map(([Icon, label, id]) => (
            <button key={id} type="button" onClick={() => document.getElementById(`set-${id}`)?.scrollIntoView({ behavior: "smooth" })}
              className="flex w-full items-center gap-3 rounded-xl px-3 py-2.5 text-left text-sm hover:bg-white/5"><Icon className="h-5 w-5" />{label}</button>
          ))}
          <Link href="/app/integrations" className="flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm hover:bg-white/5"><Share2 className="h-5 w-5" />Social accounts</Link>
        </nav>
        <div className="space-y-3">
          <Card id="profile" title="Profile">
            <div className="flex flex-wrap items-center gap-4">
              <input ref={file} type="file" accept="image/png,image/jpeg" className="hidden" onChange={(e) => { const f = e.target.files?.[0]; if (f) sendPhoto(f); e.target.value = ""; }} />
              <button type="button" aria-label="Change photo" title="Change photo (PNG or JPG, up to 3 MB)" onClick={() => file.current?.click()} className="relative">
                {noPhoto ? <span className="grid h-20 w-20 place-items-center rounded-full bg-gradient-to-br from-purple-500 to-cyan-400 text-3xl font-bold">{me.name.charAt(0).toUpperCase()}</span>
                  : <img src={`/api/me/photo?v=${photo}`} alt="" onError={() => setNoPhoto(true)} className="h-20 w-20 rounded-full object-cover" />}
                <span className="absolute -bottom-1 -right-1 grid h-7 w-7 place-items-center rounded-full border border-violet-400/60 bg-[#0e1f3d] text-white"><Camera className="h-4 w-4" /></span>
              </button>
              <form className="flex flex-1 flex-wrap items-end gap-2" onSubmit={(e) => { e.preventDefault(); run("Your name is saved.", () => save({ name })); }}>
                <label className="block min-w-52 flex-1 text-xs text-violet-200/80">Name<input value={name} maxLength={100} onChange={(e) => setName(e.target.value)} className="sf-input mt-1 h-10 w-full" /></label>
                <button disabled={busy || name.trim().length < 2 || name === me.name} className="sf-btn h-10 px-5 text-sm">Save</button>
              </form>
            </div>
            <p className="mt-3 text-sm text-violet-200/80">{me.email}</p>
          </Card>

          <Card id="password" title="Password" sub="At least 8 characters, with a letter and a number.">
            <form onSubmit={savePassword} className="grid items-end gap-3 sm:grid-cols-4">
              {pass("cur", "Password now", "current-password")}{pass("nw", "New password", "new-password")}{pass("cf", "New password again", "new-password")}
              <button disabled={busy} className="sf-btn h-10 text-sm">Change password</button>
            </form>
          </Card>

          <Card id="look" title="Look">
            <div className="flex flex-wrap gap-2">
              {([["light", "Light", Sun], ["dark", "Dark", Moon], ["system", "Same as my device", Monitor]] as const).map(([k, l, Icon]) => (
                <button key={k} type="button" aria-pressed={theme === k} onClick={() => { setTheme(k); applyTheme(k); save({ theme: k }).catch(() => {}); }}
                  className={`flex h-10 items-center gap-2 rounded-lg border px-4 text-sm ${theme === k ? "sf-nav-active" : "border-violet-400/40 bg-white/5"}`}><Icon className="h-4 w-4" />{l}</button>
              ))}
            </div>
          </Card>

          <Card id="emails" title="Emails">
            <label className="flex cursor-pointer items-center justify-between gap-4 text-sm">
              <span><b>Morning email</b><br /><span className="text-violet-200/70">One email each morning with all of yesterday&apos;s posts: posted, failed and why.</span></span>
              <input type="checkbox" checked={mail} className="h-5 w-5 accent-cyan-400" onChange={(e) => {
                const on = e.target.checked;
                run(on ? "The morning email is on." : "The morning email is off.", async () => { await save({ notifications: { email: on } }); load(); });
              }} />
            </label>
          </Card>

          <Card id="plan" title="Plan and credits" sub="Credits start again every day at midnight, India time.">
            <p className="mb-3 text-sm">Your plan: <b>{me.plan}</b></p>
            <Credits items={credits} />
            <p className="mt-3 text-sm text-violet-200/70">Need more? <Link href="/app/support" className="text-cyan-300 underline">Ask your admin in Support</Link>. The Super Admin can raise your limits.</p>
          </Card>

          <Card id="business" title="My business" sub="You can make posts only for this business.">
            {mine?.active?.length ? mine.active.map((b) => <p key={b.id} className="text-sm"><b>{b.name}</b>, {b.label}</p>) : <p className="text-sm">No business is chosen yet.</p>}
          </Card>
          <div id="set-brand" className="scroll-mt-2"><BrandTab kit={kit} onSaved={setKit} /></div>
        </div>
      </div>
    </div>
  );
}
