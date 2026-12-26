"use client";
// Super Admin > Admins: the Super Admin creates every admin (one per client business), and can edit, switch off,
// reset the password of, or delete any of them. The Admin ID is made by the database (1001, 1002 ...).
// A new admin gets Admin Dashboard, Approval Workflows and User Management; other tabs are turned on in Permissions.
import Link from "next/link";
import { Fragment, useState } from "react";
import { Building2, ImagePlus, KeyRound, Pencil, Plus, Search, Trash2, Users, X } from "lucide-react";
import {
  Avatar, Badge, Empty, ErrorNote, Field, Loading, Modal, Panel, Tabs, dateText, send, useApi, useFlash,
} from "@/components/admin/kit";
import { timeAgo } from "@/lib/format";
import { useQueryParam } from "@/lib/useQueryParam";
import { LOGO_NOTE, NewLogo, SavedLogo, uploadLogo } from "@/components/LogoField";
import { BusinessTypeField, TYPE_ERROR, typeOk } from "@/components/BusinessTypeField";

type Admin = {
  id: number; name: string; email: string; business_type: string | null; phone: string | null; logo_path: string;
  is_active: boolean; created_at: string; last_login_at: string | null; last_action_at: string | null;
  created_by: string | null; users: number; active_users: number; tabs: number;
  businesses: Biz[];
};
type Biz = { id: number; name: string; type: string; type_name: string; label: string; user_limit: number; status: string; users: number; logo: string };
type Row = { name: string; business_type: string; type_name: string; user_limit: number };

const NEW_ROW: Row = { name: "", business_type: "real_estate", type_name: "", user_limit: 5 };
const EMPTY = { name: "", email: "", phone: "", password: "" };
const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
const PHONE_OK = (p: string) => { const d = p.replace(/\D/g, ""); return d.length >= 7 && d.length <= 15; };

export default function SuperAdmins() {
  const [q, setQ] = useState("");
  const [status, setStatus] = useState("all");
  const path = `/super/admins?q=${encodeURIComponent(q.trim())}&status=${status === "all" ? "" : status}`;
  const { data, error, loading, reload } = useApi<Admin[]>(path, 30000);
  const flash = useFlash();
  const askedNew = useQueryParam("new");          // the Dashboard's "+ Create Admin" opens the form
  const [createState, setCreating] = useState<boolean | null>(null);
  const creating = createState ?? !!askedNew;

  const [form, setForm] = useState(EMPTY);
  const [rows0, setRows0] = useState<Row[]>([{ ...NEW_ROW }]);
  const [bizFor, setBizFor] = useState<Admin | null>(null);
  const [logo, setLogo] = useState<File | null>(null);
  const [formError, setFormError] = useState("");
  const [saving, setSaving] = useState(false);
  const [editFor, setEditFor] = useState<Admin | null>(null);
  const [edit, setEdit] = useState({ name: "", email: "", phone: "" });
  const [editError, setEditError] = useState("");
  const [pwFor, setPwFor] = useState<Admin | null>(null);
  const [newPw, setNewPw] = useState("");
  const [delFor, setDelFor] = useState<Admin | null>(null);
  const [delWord, setDelWord] = useState("");

  function openCreate() {
    setCreating(true); setFormError(""); setForm(EMPTY); setLogo(null); setRows0([{ ...NEW_ROW }]);
  }

  async function create() {
    setFormError("");
    if (form.name.trim().length < 2) return setFormError("Enter the admin's full name.");
    if (rows0.length === 0) return setFormError("Add at least one business.");
    for (const [i, r] of rows0.entries()) {
      if (r.name.trim().length < 2) return setFormError(`Business ${i + 1}: enter its name, for example Suresh Properties.`);
      if (!typeOk(r.business_type, r.type_name)) return setFormError(`Business ${i + 1}: ${TYPE_ERROR}`);
      if (!(r.user_limit >= 0)) return setFormError(`Business ${i + 1}: enter how many users it may have.`);
    }
    if (!EMAIL_RE.test(form.email.trim())) return setFormError("Enter a valid email address.");
    if (!PHONE_OK(form.phone)) return setFormError("Enter a phone number (7 to 15 digits, with country code).");
    if (form.password.length < 8 || !/[A-Za-z]/.test(form.password) || !/\d/.test(form.password))
      return setFormError("Password must be at least 8 characters with a letter and a number.");
    setSaving(true);
    try {
      const res = await send<{ adminid: number }>("/super/admins", "POST", {
        ...form, email: form.email.trim().toLowerCase(),
        businesses: rows0.map((r) => ({ ...r, name: r.name.trim(), user_limit: Number(r.user_limit) || 0 })),
      });
      let logoError = "";
      if (logo) await uploadLogo("admins", res.adminid, logo).catch((e: Error) => { logoError = e.message; });
      if (logoError) flash.fail(new Error(`Admin ${form.name} was created with Admin ID ${res.adminid}, but the logo was not saved: ${logoError} Open Edit and add it there.`));
      else flash.ok(`Admin ${form.name} created with Admin ID ${res.adminid}. A welcome email was sent to ${form.email.trim().toLowerCase()}.`);
      setCreating(false);
      setForm(EMPTY);
      reload();
    } catch (e) {
      setFormError((e as Error).message);
    } finally {
      setSaving(false);
    }
  }

  function openEdit(a: Admin) {
    setEditFor(a); setEditError("");
    setEdit({ name: a.name, email: a.email, phone: a.phone ?? "" });
  }

  async function saveEdit() {
    if (!editFor) return;
    setEditError("");
    if (edit.name.trim().length < 2) return setEditError("Enter the admin's full name.");
    if (!EMAIL_RE.test(edit.email.trim())) return setEditError("Enter a valid email address.");
    if (!PHONE_OK(edit.phone)) return setEditError("Enter a phone number (7 to 15 digits).");
    try {
      await send(`/super/admins/${editFor.id}`, "PATCH", { ...edit, email: edit.email.trim().toLowerCase() });
      flash.ok(`Saved ${edit.name}.`);
      setEditFor(null);
      reload();
    } catch (e) { setEditError((e as Error).message); }
  }

  async function setActive(a: Admin, on: boolean) {
    try {
      await send(`/super/admins/${a.id}`, "PATCH", { is_active: on });
      flash.ok(on ? `${a.name} is active again.` : `${a.name} is switched off. They and their ${a.users} user(s) cannot sign in until you activate them.`);
      reload();
    } catch (e) { flash.fail(e); }
  }

  async function savePassword() {
    if (!pwFor) return;
    try {
      await send(`/super/admins/${pwFor.id}`, "PATCH", { password: newPw });
      flash.ok(`Password changed for ${pwFor.name}. Share it with them privately.`);
      setPwFor(null); setNewPw("");
    } catch (e) { flash.fail(e); }
  }

  async function remove() {
    if (!delFor) return;
    try {
      const res = await send<{ users_deleted: number }>(`/super/admins/${delFor.id}`, "DELETE");
      flash.ok(`Deleted admin ${delFor.name} and ${res.users_deleted} user(s) under them.`);
      setDelFor(null); setDelWord("");
      reload();
    } catch (e) { flash.fail(e); }
  }

  const rows = data ?? [];
  const count = (s: string) => rows.filter((a) => (s === "active" ? a.is_active : !a.is_active)).length;
  const totalUsers = rows.reduce((n, a) => n + (a.users || 0), 0);

  return (
    <div className="space-y-3 pb-4">
      <div className="sf-panel flex flex-wrap items-center justify-between gap-3 px-5 py-3">
        <div>
          <h1 className="text-2xl font-bold leading-tight">Admins (Clients)</h1>
          <p className="text-sm text-violet-200/70">
            You have <b>{rows.length}</b> admin{rows.length === 1 ? "" : "s"} with <b>{totalUsers}</b> user{totalUsers === 1 ? "" : "s"} under them.
            Each admin creates and manages their own users.
          </p>
        </div>
        <button type="button" onClick={openCreate} className="sf-btn flex items-center gap-2 px-4 py-2.5 text-sm">
          <Plus className="h-4 w-4" /> Create Admin
        </button>
      </div>

      <Panel>
        <div className="mb-3 flex flex-wrap items-center gap-3">
          <Tabs value={status} onChange={setStatus} tabs={[
            { key: "all", label: "All" }, { key: "active", label: "Active", count: status === "all" ? count("active") : undefined },
            { key: "inactive", label: "Switched off", count: status === "all" ? count("inactive") : undefined },
          ]} />
          <div className="relative ml-auto min-w-[220px]">
            <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-violet-200/60" />
            <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search name, email, business, phone or ID…" className="sf-input h-10 w-full pl-9" />
          </div>
        </div>
        <ErrorNote text={error} />
        {loading && !data ? <Loading /> : rows.length === 0 ? <Empty text="No admins yet. Click Create Admin." /> : (
          <div className="overflow-x-auto">
            <table className="sf-table w-full text-sm">
              <thead>
                <tr className="text-left">
                  <th className="px-3 py-2">Admin</th><th className="px-3 py-2">Businesses</th><th className="px-3 py-2">Phone</th>
                  <th className="px-3 py-2">Users</th><th className="px-3 py-2">Tabs</th><th className="px-3 py-2">Status</th>
                  <th className="px-3 py-2">Created</th><th className="px-3 py-2">Last activity</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((a) => (
                  <Fragment key={a.id}>
                  <tr className="[&>td]:border-b-0">
                    <td className="px-3 py-2.5">
                      <div className="flex items-center gap-3">
                        <Avatar name={a.name} size={34} />
                        <div className="min-w-0">
                          <div className="font-semibold">{a.name} <span className="text-xs font-normal text-violet-200/50">ID {a.id}</span></div>
                          <div className="truncate text-xs text-violet-200/65">{a.email}</div>
                        </div>
                      </div>
                    </td>
                    <td className="px-3 py-2.5">
                      {a.businesses.length === 0 ? <span className="text-violet-200/50">—</span> : (
                        <div className="space-y-0.5">
                          {a.businesses.map((b) => (
                            <div key={b.id} className="whitespace-nowrap text-xs">
                              <b className="text-sm">{b.name}</b> <span className="text-violet-200/65">· {b.label} · {b.users}/{b.user_limit} users</span>
                              {b.status !== "active" && <span className="ml-1"><Badge tone="red">Suspended</Badge></span>}
                            </div>
                          ))}
                        </div>
                      )}
                    </td>
                    <td className="px-3 py-2.5 whitespace-nowrap">{a.phone || <span className="text-violet-200/50">—</span>}</td>
                    <td className="px-3 py-2.5">
                      <Link href={`/super/users?admin=${a.id}`} className="inline-flex items-center gap-1 hover:underline">
                        <Users className="h-3.5 w-3.5" /> {a.users}
                      </Link>
                      <div className="text-xs text-violet-200/60">{a.active_users} active</div>
                    </td>
                    <td className="px-3 py-2.5">{`${a.tabs} of 14`}</td>
                    <td className="px-3 py-2.5">{a.is_active ? <Badge tone="green">Active</Badge> : <Badge tone="slate">Switched off</Badge>}</td>
                    <td className="px-3 py-2.5 whitespace-nowrap">{dateText(a.created_at)}</td>
                    <td className="px-3 py-2.5 whitespace-nowrap">
                      {a.last_action_at ? timeAgo(a.last_action_at) : "None yet"}
                      <div className="text-xs text-violet-200/60">sign-in: {a.last_login_at ? timeAgo(a.last_login_at) : "never"}</div>
                    </td>
                  </tr>
                  <tr>
                    <td colSpan={8} className="px-3 pb-3 pt-0">
                      <div className="flex flex-wrap gap-1.5 whitespace-nowrap">
                        {!a.logo_path && <button type="button" onClick={() => openEdit(a)} className="sf-btn-ghost flex items-center gap-1 px-2.5 py-1.5 text-xs"><ImagePlus className="h-3.5 w-3.5" /> Add logo</button>}
                        <button type="button" onClick={() => openEdit(a)} className="sf-btn-ghost flex items-center gap-1 px-2.5 py-1.5 text-xs"><Pencil className="h-3.5 w-3.5" /> Edit</button>
                        <button type="button" onClick={() => setBizFor(a)} className="sf-btn-ghost flex items-center gap-1 px-2.5 py-1.5 text-xs"><Building2 className="h-3.5 w-3.5" /> Businesses</button>
                        <Link href={`/super/permissions?admin=${a.id}`} className="sf-btn-ghost flex items-center gap-1 px-2.5 py-1.5 text-xs"><KeyRound className="h-3.5 w-3.5" /> Tabs</Link>
                        <Link href={`/admin/audit?admin=${a.id}`} className="sf-btn-ghost px-2.5 py-1.5 text-xs">Activity</Link>
                        <button type="button" onClick={() => { setPwFor(a); setNewPw(""); }} className="sf-btn-ghost px-2.5 py-1.5 text-xs">Reset password</button>
                        <button type="button" onClick={() => setActive(a, !a.is_active)} className="sf-btn-ghost px-2.5 py-1.5 text-xs">
                          {a.is_active ? "Switch off" : "Activate"}
                        </button>
                        <button type="button" onClick={() => { setDelFor(a); setDelWord(""); }} className="sf-btn-ghost flex items-center gap-1 px-2.5 py-1.5 text-xs text-red-300"><Trash2 className="h-3.5 w-3.5" /> Delete</button>
                      </div>
                    </td>
                  </tr>
                  </Fragment>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Panel>

      <Modal open={creating} onClose={() => setCreating(false)} title="Create admin" wide
        footer={<>
          <button type="button" onClick={() => setCreating(false)} className="sf-btn-ghost px-4 py-2 text-sm">Cancel</button>
          <button type="button" onClick={create} disabled={saving} className="sf-btn px-4 py-2 text-sm">{saving ? "Creating…" : "Create Admin"}</button>
        </>}>
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Full name"><input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} className="sf-input h-10 w-full" placeholder="Suresh Kumar" /></Field>
          <Field label="Email (they sign in with this)"><input type="email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} className="sf-input h-10 w-full" placeholder="suresh@company.com" /></Field>
          <Field label="Phone number"><input value={form.phone} onChange={(e) => setForm({ ...form, phone: e.target.value })} className="sf-input h-10 w-full" placeholder="+91 98765 43210" /></Field>
          <div className="sm:col-span-2">
            <Field label="Password" hint="At least 8 characters with a letter and a number. Share it with the admin privately; they can change it with Forgot password.">
              <input type="password" value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} className="sf-input h-10 w-full" autoComplete="new-password" />
            </Field>
          </div>
          <div className="sm:col-span-2">
            <div className="mb-1 text-xs font-semibold text-violet-200/80">Logo of this client</div>
            <NewLogo file={logo} onChange={setLogo} />
            <p className="mt-1 text-xs text-violet-200/70">{LOGO_NOTE}</p>
          </div>
        </div>
        <div className="mt-4 rounded-xl border border-violet-400/30 bg-white/5 p-3">
          <div className="mb-2 flex items-center gap-2">
            <Building2 className="h-4 w-4 text-purple-300" />
            <h3 className="mr-auto text-sm font-bold">Businesses of this admin <span className="font-normal text-violet-200/70">({rows0.length})</span></h3>
            <span className="text-xs text-violet-200/70">Total users allowed: <b>{rows0.reduce((n, r) => n + (Number(r.user_limit) || 0), 0)}</b></span>
          </div>
          <p className="mb-2 text-xs text-violet-200/70">Every user the admin creates works for ONE of these businesses, and can post only for it.</p>
          <div className="space-y-2">
            {rows0.map((r, i) => (
              <div key={i} className="grid items-start gap-2 rounded-lg border border-violet-400/20 bg-black/15 p-2 sm:grid-cols-[1fr_12rem_7rem_auto]">
                <input aria-label={`Business ${i + 1} name`} value={r.name} placeholder={i === 0 ? "Suresh Properties" : "Business name"} maxLength={80}
                  onChange={(e) => setRows0(rows0.map((x, k) => (k === i ? { ...x, name: e.target.value } : x)))} className="sf-input h-10 w-full" />
                <BusinessTypeField label={`Business ${i + 1} type`} type={r.business_type} own={r.type_name}
                  onChange={(business_type, type_name) => setRows0(rows0.map((x, k) => (k === i ? { ...x, business_type, type_name } : x)))} />
                <input aria-label={`Business ${i + 1} users allowed`} type="number" min={0} max={10000} value={r.user_limit} title="Users allowed"
                  onChange={(e) => setRows0(rows0.map((x, k) => (k === i ? { ...x, user_limit: Number(e.target.value) } : x)))} className="sf-input h-10 w-full" />
                <button type="button" aria-label={`Remove business ${i + 1}`} disabled={rows0.length === 1}
                  onClick={() => setRows0(rows0.filter((_, k) => k !== i))} className="grid h-10 w-10 place-items-center rounded-lg text-red-300 hover:bg-red-500/15 disabled:opacity-30"><X className="h-4 w-4" /></button>
              </div>
            ))}
          </div>
          <div className="mt-1 hidden gap-2 px-2 text-[11px] text-violet-200/60 sm:grid sm:grid-cols-[1fr_12rem_7rem_auto]"><span>Business name</span><span>Business type</span><span>Users allowed</span><span className="w-10" /></div>
          <button type="button" onClick={() => setRows0([...rows0, { ...NEW_ROW }])} disabled={rows0.length >= 20}
            className="mt-2 flex items-center gap-1.5 rounded-xl border border-violet-400/40 px-3 py-1.5 text-xs hover:bg-white/10"><Plus className="h-3.5 w-3.5" /> Add another business</button>
        </div>
        <p className="mt-3 rounded-lg bg-white/5 px-3 py-2 text-xs text-violet-200/75">
          The Admin ID is made automatically. The new admin gets <b>Admin Dashboard</b>, <b>Approval Workflows</b> and <b>User Management</b>
          (to create their users). Turn on other tabs in Permissions. A welcome email is sent to them.
        </p>
        {formError && <p role="alert" className="mt-3 rounded-lg bg-red-500/15 px-3 py-2 text-sm text-red-300">{formError}</p>}
      </Modal>

      <Modal open={!!editFor} onClose={() => setEditFor(null)} title={`Edit admin · ID ${editFor?.id ?? ""}`} wide
        footer={<>
          <button type="button" onClick={() => setEditFor(null)} className="sf-btn-ghost px-4 py-2 text-sm">Cancel</button>
          <button type="button" onClick={saveEdit} className="sf-btn px-4 py-2 text-sm">Save</button>
        </>}>
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Full name"><input value={edit.name} onChange={(e) => setEdit({ ...edit, name: e.target.value })} className="sf-input h-10 w-full" /></Field>
          <Field label="Email"><input type="email" value={edit.email} onChange={(e) => setEdit({ ...edit, email: e.target.value })} className="sf-input h-10 w-full" /></Field>
          <Field label="Phone number"><input value={edit.phone} onChange={(e) => setEdit({ ...edit, phone: e.target.value })} className="sf-input h-10 w-full" /></Field>
        </div>
        {editFor && (
          <div className="mt-4">
            <div className="mb-1 text-xs font-semibold text-violet-200/80">Logo of this client</div>
            <SavedLogo key={editFor.id} owner="admins" id={editFor.id} logo={editFor.logo_path} name={editFor.name} onSaved={reload} />
            <p className="mt-1 text-xs text-violet-200/70">{LOGO_NOTE} A business with its own logo (button Businesses) uses that one.</p>
          </div>
        )}
        {editError && <p role="alert" className="mt-3 rounded-lg bg-red-500/15 px-3 py-2 text-sm text-red-300">{editError}</p>}
      </Modal>

      <Modal open={!!pwFor} onClose={() => setPwFor(null)} title={`Reset password · ${pwFor?.name ?? ""}`}
        footer={<>
          <button type="button" onClick={() => setPwFor(null)} className="sf-btn-ghost px-4 py-2 text-sm">Cancel</button>
          <button type="button" onClick={savePassword} className="sf-btn px-4 py-2 text-sm">Save password</button>
        </>}>
        <Field label="New password" hint="At least 8 characters with a letter and a number.">
          <input type="password" value={newPw} onChange={(e) => setNewPw(e.target.value)} className="sf-input h-10 w-full" autoComplete="new-password" />
        </Field>
      </Modal>

      <Modal open={!!delFor} onClose={() => setDelFor(null)} title={`Delete admin · ${delFor?.name ?? ""}`}
        footer={<>
          <button type="button" onClick={() => setDelFor(null)} className="sf-btn-ghost px-4 py-2 text-sm">Cancel</button>
          <button type="button" disabled={delWord !== "DELETE"} onClick={remove} className="sf-btn px-4 py-2 text-sm disabled:opacity-50">Delete for ever</button>
        </>}>
        <p className="text-sm text-violet-200/85">
          This deletes admin <b>{delFor?.name}</b> (ID {delFor?.id}) and <b>all {delFor?.users ?? 0} user(s)</b> they created,
          with their posts, connected accounts and tickets. This cannot be undone. To keep the users, switch the admin off instead,
          or move the users to another admin on the Users page first.
        </p>
        <div className="mt-3">
          <Field label="Type DELETE to confirm"><input value={delWord} onChange={(e) => setDelWord(e.target.value)} className="sf-input h-10 w-full" /></Field>
        </div>
      </Modal>
      {bizFor && <BusinessesModal admin={bizFor} onClose={() => { setBizFor(null); reload(); }} flash={flash} />}
      {flash.node}
    </div>
  );
}

// Super Admin > Admins > Businesses: add, rename, change type or users allowed, suspend, delete
function BusinessesModal({ admin, onClose, flash }: { admin: Admin; onClose: () => void; flash: ReturnType<typeof useFlash> }) {
  const { data, reload } = useApi<{ businesses: Biz[] }>(`/super/admins/${admin.id}/businesses`, 0);
  const [edits, setEdits] = useState<Record<number, Row>>({});
  const [add, setAdd] = useState<Row>({ ...NEW_ROW });
  const [err, setErr] = useState("");
  const list = data?.businesses ?? [];
  const row = (b: Biz): Row => edits[b.id] ?? { name: b.name, business_type: b.type, type_name: b.type_name ?? "", user_limit: b.user_limit };
  async function run(fn: () => Promise<unknown>, ok: string) {
    setErr("");
    try { await fn(); flash.ok(ok); setEdits({}); reload(); } catch (e) { setErr((e as Error).message); }
  }
  return (
    <Modal open onClose={onClose} title={`Businesses of ${admin.name} · ID ${admin.id}`} wide
      footer={<button type="button" onClick={onClose} className="sf-btn px-4 py-2 text-sm">Done</button>}>
      <p className="mb-3 text-xs text-violet-200/75">Each user of this admin works for one business and may only post and connect accounts for it.
        A user who needs another business asks you in Business Control.</p>
      <div className="space-y-2">
        {list.map((b) => {
          const r = row(b);
          const changed = r.name !== b.name || r.business_type !== b.type || r.type_name !== (b.type_name ?? "") || r.user_limit !== b.user_limit;
          return (
            <div key={b.id} className="grid items-start gap-2 rounded-lg border border-violet-400/20 bg-white/5 p-2 sm:grid-cols-[1fr_11rem_6rem_auto]">
              <input aria-label="Business name" value={r.name} onChange={(e) => setEdits({ ...edits, [b.id]: { ...r, name: e.target.value } })} className="sf-input h-9 w-full" />
              <BusinessTypeField type={r.business_type} own={r.type_name} onChange={(business_type, type_name) => setEdits({ ...edits, [b.id]: { ...r, business_type, type_name } })} />
              <input aria-label="Users allowed" type="number" min={0} value={r.user_limit} onChange={(e) => setEdits({ ...edits, [b.id]: { ...r, user_limit: Number(e.target.value) } })} className="sf-input h-9 w-full" />
              <div className="flex flex-wrap items-center justify-end gap-1.5 text-xs">
                <span className="text-violet-200/70">{b.users} user{b.users === 1 ? "" : "s"}</span>
                {b.status !== "active" && <Badge tone="red">Suspended</Badge>}
                {changed && <button type="button" disabled={!typeOk(r.business_type, r.type_name)} className="sf-btn px-2.5 py-1 text-xs" onClick={() => run(() => send(`/super/businesses/${b.id}`, "PATCH", r), `Saved ${r.name}.`)}>Save</button>}
                <button type="button" className="sf-btn-ghost px-2.5 py-1 text-xs" onClick={() => run(() => send(`/super/businesses/${b.id}`, "PATCH", { status: b.status === "active" ? "suspended" : "active" }),
                  b.status === "active" ? `${b.name} is suspended. Its users can't post or connect accounts.` : `${b.name} is active again.`)}>
                  {b.status === "active" ? "Suspend" : "Activate"}</button>
                <button type="button" aria-label={`Delete ${b.name}`} className="rounded p-1 text-red-300 hover:bg-red-500/15" onClick={() => {
                  if (window.confirm(`Delete the business ${b.name}? This works only when it has no users.`)) run(() => send(`/super/businesses/${b.id}`, "DELETE"), `Deleted ${b.name}.`);
                }}><Trash2 className="h-4 w-4" /></button>
              </div>
              <div className="sm:col-span-4"><SavedLogo key={b.id} small owner="businesses" id={b.id} logo={b.logo} name={b.name} onSaved={reload} />
                {!b.logo && <span className="text-[11px] text-violet-200/60">Without its own logo this business uses the logo of the admin.</span>}</div>
            </div>
          );
        })}
      </div>
      <div className="mt-3 grid items-start gap-2 rounded-lg border border-dashed border-violet-400/40 p-2 sm:grid-cols-[1fr_11rem_6rem_auto]">
        <input aria-label="New business name" placeholder="New business name" value={add.name} onChange={(e) => setAdd({ ...add, name: e.target.value })} className="sf-input h-9 w-full" />
        <BusinessTypeField label="New business type" type={add.business_type} own={add.type_name} onChange={(business_type, type_name) => setAdd({ ...add, business_type, type_name })} />
        <input aria-label="New business users allowed" type="number" min={0} value={add.user_limit} onChange={(e) => setAdd({ ...add, user_limit: Number(e.target.value) })} className="sf-input h-9 w-full" />
        <button type="button" disabled={add.name.trim().length < 2 || !typeOk(add.business_type, add.type_name)} className="sf-btn flex items-center gap-1 px-3 py-1.5 text-xs"
          onClick={() => run(() => send(`/super/admins/${admin.id}/businesses`, "POST", add).then(() => setAdd({ ...NEW_ROW })), `Added ${add.name}.`)}>
          <Plus className="h-3.5 w-3.5" /> Add</button>
      </div>
      {err && <p role="alert" className="mt-3 rounded-lg bg-red-500/15 px-3 py-2 text-sm text-red-300">{err}</p>}
    </Modal>
  );
}
