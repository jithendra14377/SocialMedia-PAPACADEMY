"use client";
// Super Admin > Admins: the Super Admin creates every admin (one per client business), and can edit, switch off,
// reset the password of, or delete any of them. The Admin ID is made by the database (1001, 1002 ...).
// A new admin gets Admin Dashboard, Approval Workflows and User Management; other tabs are turned on in Permissions.
import Link from "next/link";
import { useState } from "react";
import { KeyRound, Pencil, Plus, Search, Trash2, Users } from "lucide-react";
import {
  Avatar, Badge, Empty, ErrorNote, Field, Loading, Modal, Panel, Tabs, dateText, send, useApi, useFlash,
} from "@/components/admin/kit";
import { timeAgo } from "@/lib/format";
import { useQueryParam } from "@/lib/useQueryParam";

type Admin = {
  id: number; name: string; email: string; business_type: string | null; phone: string | null;
  is_active: boolean; created_at: string; last_login_at: string | null; last_action_at: string | null;
  created_by: string | null; users: number; active_users: number; tabs: number;
};

const EMPTY = { name: "", business_type: "", email: "", phone: "", password: "" };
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
  const [formError, setFormError] = useState("");
  const [saving, setSaving] = useState(false);
  const [editFor, setEditFor] = useState<Admin | null>(null);
  const [edit, setEdit] = useState({ name: "", business_type: "", email: "", phone: "" });
  const [editError, setEditError] = useState("");
  const [pwFor, setPwFor] = useState<Admin | null>(null);
  const [newPw, setNewPw] = useState("");
  const [delFor, setDelFor] = useState<Admin | null>(null);
  const [delWord, setDelWord] = useState("");

  function openCreate() {
    setCreating(true); setFormError(""); setForm(EMPTY);
  }

  async function create() {
    setFormError("");
    if (form.name.trim().length < 2) return setFormError("Enter the admin's full name.");
    if (form.business_type.trim().length < 2) return setFormError("Enter the business type, for example Restaurant, Real estate or Education.");
    if (!EMAIL_RE.test(form.email.trim())) return setFormError("Enter a valid email address.");
    if (!PHONE_OK(form.phone)) return setFormError("Enter a phone number (7 to 15 digits, with country code).");
    if (form.password.length < 8 || !/[A-Za-z]/.test(form.password) || !/\d/.test(form.password))
      return setFormError("Password must be at least 8 characters with a letter and a number.");
    setSaving(true);
    try {
      const res = await send<{ adminid: number }>("/super/admins", "POST", { ...form, email: form.email.trim().toLowerCase() });
      flash.ok(`Admin ${form.name} created with Admin ID ${res.adminid}. A welcome email was sent to ${form.email.trim().toLowerCase()}.`);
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
    setEdit({ name: a.name, business_type: a.business_type ?? "", email: a.email, phone: a.phone ?? "" });
  }

  async function saveEdit() {
    if (!editFor) return;
    setEditError("");
    if (edit.name.trim().length < 2) return setEditError("Enter the admin's full name.");
    if (edit.business_type.trim().length < 2) return setEditError("Enter the business type.");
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
                  <th className="px-3 py-2">Admin</th><th className="px-3 py-2">Business type</th><th className="px-3 py-2">Phone</th>
                  <th className="px-3 py-2">Users</th><th className="px-3 py-2">Tabs</th><th className="px-3 py-2">Status</th>
                  <th className="px-3 py-2">Created</th><th className="px-3 py-2">Last activity</th><th className="px-3 py-2 text-right">Actions</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((a) => (
                  <tr key={a.id}>
                    <td className="px-3 py-2.5">
                      <div className="flex items-center gap-3">
                        <Avatar name={a.name} size={34} />
                        <div className="min-w-0">
                          <div className="font-semibold">{a.name} <span className="text-xs font-normal text-violet-200/50">ID {a.id}</span></div>
                          <div className="truncate text-xs text-violet-200/65">{a.email}</div>
                        </div>
                      </div>
                    </td>
                    <td className="px-3 py-2.5">{a.business_type || <span className="text-violet-200/50">—</span>}</td>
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
                    <td className="px-3 py-2.5">
                      <div className="flex justify-end gap-1.5 whitespace-nowrap">
                        <button type="button" onClick={() => openEdit(a)} className="sf-btn-ghost flex items-center gap-1 px-2.5 py-1.5 text-xs"><Pencil className="h-3.5 w-3.5" /> Edit</button>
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
          <Field label="Business type"><input value={form.business_type} onChange={(e) => setForm({ ...form, business_type: e.target.value })} className="sf-input h-10 w-full" placeholder="Restaurant, Real estate, Education…" /></Field>
          <Field label="Email (they sign in with this)"><input type="email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} className="sf-input h-10 w-full" placeholder="suresh@company.com" /></Field>
          <Field label="Phone number"><input value={form.phone} onChange={(e) => setForm({ ...form, phone: e.target.value })} className="sf-input h-10 w-full" placeholder="+91 98765 43210" /></Field>
          <div className="sm:col-span-2">
            <Field label="Password" hint="At least 8 characters with a letter and a number. Share it with the admin privately; they can change it with Forgot password.">
              <input type="password" value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} className="sf-input h-10 w-full" autoComplete="new-password" />
            </Field>
          </div>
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
          <Field label="Business type"><input value={edit.business_type} onChange={(e) => setEdit({ ...edit, business_type: e.target.value })} className="sf-input h-10 w-full" /></Field>
          <Field label="Email"><input type="email" value={edit.email} onChange={(e) => setEdit({ ...edit, email: e.target.value })} className="sf-input h-10 w-full" /></Field>
          <Field label="Phone number"><input value={edit.phone} onChange={(e) => setEdit({ ...edit, phone: e.target.value })} className="sf-input h-10 w-full" /></Field>
        </div>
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
      {flash.node}
    </div>
  );
}
