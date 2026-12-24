"use client";
// System Settings (design image 12). Saved in workspace_settings (data.system) and used by the backend right away:
// sign-up rules, password rules, session length, login attempts, SMTP, uploads, maintenance mode and rate limit.
import { useEffect, useState } from "react";
import {
  Activity, Archive, Database, Download, Globe, HardDrive, Lock, Mail, Save, Send, Settings, ShieldCheck, SlidersHorizontal, Trash2, Users,
} from "lucide-react";
import {
  Badge, Empty, ErrorNote, Loading, PageHeader, Panel, Toggle, bytes, dateText, send, title, useApi, useFlash,
} from "@/components/admin/kit";
import { Dialog } from "@/components/Dialog";
 
type Sys = {
  general: { platform_description: string; platform_url: string; default_theme: string };
  security: { strong_passwords: boolean; session_hours: number; max_login_attempts: number };
  users: { allow_signup: boolean; require_approval: boolean };
  smtp: { host: string; port: number; username: string; from_email: string; use_tls: boolean; has_password: boolean };
  storage: { total_quota_gb: number; allow_uploads: boolean };
  advanced: { maintenance_mode: boolean; rate_limit_per_minute: number };
};
type Data = {
  system: Sys;
  workspace: { workspace_name: string; language: string; timezone: string; has_logo: boolean };
  env: { token_key: boolean; smtp_env: boolean; email_ready: boolean; publish_mode: string };
  health: { name: string; ok: boolean; note: string }[];
  backups: { name: string; bytes: number; created_at: string }[];
  media: { files: number; bytes: number; images: number; videos: number };
};
const SECTIONS = [
  { key: "general", label: "General", Icon: Settings }, { key: "security", label: "Security", Icon: Lock },
  { key: "users", label: "User Settings", Icon: Users }, { key: "smtp", label: "Email (SMTP)", Icon: Mail },
  { key: "storage", label: "Storage", Icon: HardDrive }, { key: "advanced", label: "Advanced", Icon: SlidersHorizontal },
] as const;
const LANGS = ["English", "Hindi", "Telugu", "Tamil", "Kannada", "Malayalam", "Marathi", "Bengali", "Gujarati"];
const TZS = ["Asia/Kolkata", "UTC", "Asia/Dubai", "Asia/Singapore", "Europe/London", "America/New_York", "America/Los_Angeles", "Australia/Sydney"];
 
function Row({ label, hint, children }: { label: string; hint?: string; children: React.ReactNode }) {
  return (
    <div className="flex flex-wrap items-center justify-between gap-3 border-b border-violet-400/10 py-3 last:border-0">
      <div className="min-w-[220px] flex-1"><div className="text-sm font-medium">{label}</div>{hint && <div className="text-xs text-violet-200/65">{hint}</div>}</div>
      <div className="flex items-center gap-2">{children}</div>
    </div>
  );
}
 
export default function SettingsPage() {
  const flash = useFlash();
  const { data: d, error, reload } = useApi<Data>("/admin/system-settings", 60000);
  const [sec, setSec] = useState<(typeof SECTIONS)[number]["key"]>("general");
  const [s, setS] = useState<Sys | null>(null);
  const [ws, setWs] = useState<Data["workspace"] | null>(null);
  const [smtpPw, setSmtpPw] = useState("");
  const [testTo, setTestTo] = useState("");
  const [busy, setBusy] = useState(false);
  const [fresh, setFresh] = useState(false);
  const [typed, setTyped] = useState("");
  const [dirty, setDirty] = useState(false);
  useEffect(() => { if (d && !dirty) { setS(d.system); setWs(d.workspace); } }, [d, dirty]);
 
  function set<K extends keyof Sys>(k: K, v: Partial<Sys[K]>) { setS((x) => (x ? { ...x, [k]: { ...x[k], ...v } } : x)); setDirty(true); }
 
  async function save() {
    if (!s || !ws) return;
    setBusy(true);
    try {
      // Every section is saved together, so nothing is lost when you switch sections before saving.
      const { has_password: _hp, ...smtp } = s.smtp; void _hp;
      const body = {
        general: { platform_description: s.general.platform_description, platform_url: s.general.platform_url },
        security: s.security, users: s.users, storage: s.storage, advanced: s.advanced,
        smtp: smtpPw ? { ...smtp, password: smtpPw } : smtp,
      };
      await send("/settings/workspace", "PUT", { workspace_name: ws.workspace_name, language: ws.language, timezone: ws.timezone });
      await send("/admin/system-settings", "PUT", body);
      setSmtpPw(""); setDirty(false); await reload(); flash.ok("Settings saved.");
    } catch (e) { flash.fail(e); } finally { setBusy(false); }
  }
  async function backup() {
    setBusy(true);
    try { await send("/admin/backups", "POST"); await reload(); flash.ok("Backup created."); } catch (e) { flash.fail(e); } finally { setBusy(false); }
  }
  async function startFresh() {
    setBusy(true);
    try {
      const r = await send<{ posts: number; images: number; videos: number }>("/admin/system-settings/start-fresh", "POST", { confirm: typed });
      setFresh(false); await reload(); flash.ok(`Deleted ${r.posts} posts, ${r.images} pictures and ${r.videos} videos. The next post is POST-100001.`);
    } catch (e) { setFresh(false); flash.fail(e); } finally { setBusy(false); }
  }
  async function testMail() {
    setBusy(true);
    try { await send("/admin/system-settings/test-email", "POST", { to: testTo }); flash.ok(`Test email sent to ${testTo}.`); } catch (e) { flash.fail(e); } finally { setBusy(false); }
  }
 
  if (!d || !s || !ws) return <>{error ? <ErrorNote text={error} /> : <Loading />}</>;
  return (
    <div className="space-y-4 pb-4">
      {flash.node}
      <PageHeader title="System Settings" subtitle="Platform-wide settings. Changes apply within a few seconds."
        actions={<button type="button" disabled={busy || !dirty} onClick={save} className="sf-btn inline-flex h-10 items-center gap-2 px-4 text-sm"><Save className="h-4 w-4" /> Save Changes</button>} />
      <ErrorNote text={error} />
      {fresh && (
        <Dialog title="Delete all posts?" onClose={() => setFresh(false)}>
          <p className="text-sm">This deletes {d.media.images} pictures, {d.media.videos} videos and every post of every user, with their reports and used credits. It cannot be undone. Posts that are already on Instagram, YouTube and the other platforms stay there.</p>
          <label className="mt-4 block text-sm">Type <b>DELETE ALL</b> to confirm
            <input className="sf-input mt-1 w-full" autoFocus value={typed} onChange={(e) => setTyped(e.target.value)} /></label>
          <div className="mt-4 flex justify-end gap-2">
            <button type="button" onClick={() => setFresh(false)} className="sf-btn-ghost h-10 px-4 text-sm">Cancel</button>
            <button type="button" disabled={busy || typed.trim() !== "DELETE ALL"} onClick={startFresh} style={{ color: "#fff" }} className="h-10 rounded-xl bg-red-600 px-4 text-sm font-semibold disabled:opacity-40">Delete everything</button>
          </div>
        </Dialog>
      )}
      <div className="grid gap-4 xl:grid-cols-[220px_1fr_320px]">
        <nav className="sf-panel flex flex-row gap-1 overflow-x-auto p-2 xl:flex-col">
          {SECTIONS.map(({ key, label, Icon }) => (
            <button key={key} type="button" onClick={() => setSec(key)}
              className={`flex shrink-0 items-center gap-2 rounded-xl px-3 py-2.5 text-left text-sm ${sec === key ? "sf-nav-active" : "text-violet-100/85 hover:bg-white/5"}`}>
              <Icon className="h-4 w-4" /> {label}
            </button>
          ))}
        </nav>
 
        <Panel title={SECTIONS.find((x) => x.key === sec)!.label}>
          {sec === "general" && (<>
            <Row label="Platform name" hint="Shown in emails and the workspace."><input className="sf-input w-72" value={ws.workspace_name} onChange={(e) => { setWs({ ...ws, workspace_name: e.target.value }); setDirty(true); }} /></Row>
            <Row label="Platform description"><input className="sf-input w-72" value={s.general.platform_description} onChange={(e) => set("general", { platform_description: e.target.value })} /></Row>
            <Row label="Platform URL" hint="Used in password-reset emails (FRONTEND_URL in .env wins if set)."><input className="sf-input w-72" value={s.general.platform_url} onChange={(e) => set("general", { platform_url: e.target.value })} /></Row>
            <Row label="Default language"><select className="sf-input w-72" value={ws.language} onChange={(e) => { setWs({ ...ws, language: e.target.value }); setDirty(true); }}>{LANGS.map((l) => <option key={l}>{l}</option>)}</select></Row>
            <Row label="Time zone"><select className="sf-input w-72" value={ws.timezone} onChange={(e) => { setWs({ ...ws, timezone: e.target.value }); setDirty(true); }}>{TZS.map((l) => <option key={l}>{l}</option>)}</select></Row>
          </>)}
          {sec === "security" && (<>
            <Row label="Strong passwords" hint="Also require a capital letter and a symbol."><Toggle checked={s.security.strong_passwords} onChange={(v) => set("security", { strong_passwords: v })} label="Strong passwords" /></Row>
            <Row label="Session timeout (hours)" hint="How long a sign-in lasts without 'Remember me' (30 days with it)."><input className="sf-input w-28" type="number" min={1} value={s.security.session_hours} onChange={(e) => set("security", { session_hours: Number(e.target.value) })} /></Row>
            <Row label="Max login attempts per minute" hint="From one IP address, before it has to wait."><input className="sf-input w-28" type="number" min={3} value={s.security.max_login_attempts} onChange={(e) => set("security", { max_login_attempts: Number(e.target.value) })} /></Row>
            <Row label="Social token encryption" hint="TOKEN_KEY in the backend .env."><Badge tone={d.env.token_key ? "green" : "red"}>{d.env.token_key ? "Set" : "Missing"}</Badge></Row>
          </>)}
          {sec === "users" && (<>
            <Row label="Allow new sign-ups" hint="When off, the Sign Up page shows that sign-ups are closed."><Toggle checked={s.users.allow_signup} onChange={(v) => set("users", { allow_signup: v })} label="Allow sign-ups" /></Row>
            <Row label="Approve new users first" hint="New accounts wait as 'Pending' until you activate them in User Management."><Toggle checked={s.users.require_approval} onChange={(v) => set("users", { require_approval: v })} label="Require approval" /></Row>
          </>)}
          {sec === "smtp" && (<>
            {d.env.smtp_env && <p className="mb-2 rounded-xl bg-white/5 px-3 py-2 text-xs text-violet-200/80">SMTP_HOST is set in the backend .env, so those values are used instead of the ones below.</p>}
            <Row label="SMTP host"><input className="sf-input w-72" placeholder="smtp.gmail.com" value={s.smtp.host} onChange={(e) => set("smtp", { host: e.target.value })} /></Row>
            <Row label="Port"><input className="sf-input w-28" type="number" value={s.smtp.port} onChange={(e) => set("smtp", { port: Number(e.target.value) })} /></Row>
            <Row label="Username"><input className="sf-input w-72" autoComplete="off" value={s.smtp.username} onChange={(e) => set("smtp", { username: e.target.value })} /></Row>
            <Row label="Password" hint={s.smtp.has_password ? "A password is saved (encrypted). Type a new one to replace it." : "Saved encrypted with TOKEN_KEY. Or put SMTP_PASSWORD in .env."}>
              <input className="sf-input w-72" type="password" autoComplete="new-password" value={smtpPw} onChange={(e) => { setSmtpPw(e.target.value); setDirty(true); }} /></Row>
            <Row label="From email"><input className="sf-input w-72" value={s.smtp.from_email} onChange={(e) => set("smtp", { from_email: e.target.value })} /></Row>
            <Row label="Use TLS (STARTTLS)" hint="Port 465 always uses SSL."><Toggle checked={s.smtp.use_tls} onChange={(v) => set("smtp", { use_tls: v })} label="Use TLS" /></Row>
            <Row label="Send a test email" hint={d.env.email_ready ? "Email is set up." : "Save the settings first."}>
              <input className="sf-input w-56" placeholder="you@example.com" value={testTo} onChange={(e) => setTestTo(e.target.value)} />
              <button type="button" disabled={busy || !testTo} onClick={testMail} className="sf-btn-ghost inline-flex h-10 items-center gap-1 px-3 text-sm"><Send className="h-4 w-4" /> Send</button>
            </Row>
          </>)}
          {sec === "storage" && (<>
            <Row label="Total storage quota (GB)" hint="Shown on Usage & Quotas; alerts start at 80%."><input className="sf-input w-28" type="number" min={1} value={s.storage.total_quota_gb} onChange={(e) => set("storage", { total_quota_gb: Number(e.target.value) })} /></Row>
            <Row label="Allow file uploads" hint="When off, users cannot attach files to new content."><Toggle checked={s.storage.allow_uploads} onChange={(v) => set("storage", { allow_uploads: v })} label="Allow uploads" /></Row>
            <Row label="Pictures and videos in the database" hint="Every new picture, video and attachment is saved in the database table media_files."><span className="text-sm">{d.media.images} pictures, {d.media.videos} videos, {bytes(d.media.bytes)}</span></Row>
            <Row label="Start fresh" hint="Deletes every post, picture and video of all users. The next post gets the ID POST-100001. Accounts, businesses, plans, connected platforms and settings stay.">
              <button type="button" onClick={() => { setTyped(""); setFresh(true); }} className="inline-flex h-10 items-center gap-2 rounded-xl border border-red-400/50 bg-red-500/15 px-4 text-sm font-semibold text-red-200 hover:bg-red-500/25"><Trash2 className="h-4 w-4" /> Delete all posts</button></Row>
          </>)}
          {sec === "advanced" && (<>
            <Row label="Maintenance mode" hint="Users see a maintenance message. Admins keep full access."><Toggle checked={s.advanced.maintenance_mode} onChange={(v) => set("advanced", { maintenance_mode: v })} label="Maintenance mode" /></Row>
            <Row label="API rate limit (requests per minute per IP)" hint="0 = no limit. Admins are never limited."><input className="sf-input w-28" type="number" min={0} value={s.advanced.rate_limit_per_minute} onChange={(e) => set("advanced", { rate_limit_per_minute: Number(e.target.value) })} /></Row>
            <Row label="Publish mode" hint="PUBLISH_MODE in the backend .env."><Badge tone={d.env.publish_mode === "live" ? "green" : "amber"}>{d.env.publish_mode === "live" ? "Live" : "Dry run"}</Badge></Row>
          </>)}
        </Panel>
 
        <div className="space-y-4">
          <Panel title={<span className="flex items-center gap-2"><Activity className="h-4 w-4" /> System Status</span>}>
            <ul className="space-y-2 text-sm">{d.health.map((h) => (
              <li key={h.name} className="flex items-center justify-between gap-2"><span className="flex items-center gap-2"><span className={`h-2 w-2 rounded-full ${h.ok ? "bg-emerald-400" : "bg-red-400"}`} />{h.name}</span>
                <span className={`text-xs ${h.ok ? "text-emerald-300" : "text-red-300"}`}>{h.note}</span></li>
            ))}</ul>
          </Panel>
          <Panel title={<span className="flex items-center gap-2"><Database className="h-4 w-4" /> Backups</span>}
            actions={<button type="button" disabled={busy} onClick={backup} className="sf-btn-ghost inline-flex h-8 items-center gap-1 px-3 text-xs"><Archive className="h-3.5 w-3.5" /> Back up now</button>}>
            {d.backups.length === 0 ? <Empty text="No backups yet." /> : (
              <ul className="space-y-2 text-sm">{d.backups.map((b) => (
                <li key={b.name} className="flex items-center justify-between gap-2">
                  <div className="min-w-0"><div className="truncate">{dateText(b.created_at, true)}</div><div className="text-xs text-violet-200/60">{bytes(b.bytes)}</div></div>
                  <a href={`/api/admin/backups/${encodeURIComponent(b.name)}`} className="rounded-lg p-1.5 hover:bg-white/10" aria-label="Download backup"><Download className="h-4 w-4" /></a>
                </li>
              ))}</ul>
            )}
            <p className="mt-3 flex gap-2 text-xs text-violet-200/60"><ShieldCheck className="h-4 w-4 shrink-0" /> A JSON copy of every table without the pictures and videos. For a full copy use pg_dump. Passwords stay hashed. Keep the file private.</p>
          </Panel>
          <Panel title={<span className="flex items-center gap-2"><Globe className="h-4 w-4" /> Email</span>}>
            <Badge tone={d.env.email_ready ? "green" : "amber"}>{d.env.email_ready ? "Ready" : "Not set up"}</Badge>
            <p className="mt-2 text-xs text-violet-200/65">Needed for password-reset links and announcement emails. Without it, reset links are printed in the backend console.</p>
          </Panel>
        </div>
      </div>
    </div>
  );
}
 