"use client";
import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ArrowRight, Building2, Check, Lock, Mail, Phone, User } from "lucide-react";
import { api } from "@/lib/api";
import {
  AuthField, AuthShell, Brand, GoogleG, NAME_MAX, PasswordMeter, checkConfirm, checkEmail, checkName, checkNewPassword, homeFor,
} from "@/components/AuthShell";

export default function SignupPage() {
  const router = useRouter();
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [phone, setPhone] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [agree, setAgree] = useState(false);
  type SBiz = { id: number; name: string; type: string; full: boolean };
  const [admins, setAdmins] = useState<{ id: number; name: string; business: string; businesses?: SBiz[] }[]>([]);
  const [bizId, setBizId] = useState<number | null>(null);
  const [adminQuery, setAdminQuery] = useState("");
  const [adminId, setAdminId] = useState<number | null>(null);
  const [adminOpen, setAdminOpen] = useState(false);
  const [touched, setTouched] = useState({ name: false, email: false, phone: false, admin: false, password: false, confirm: false, agree: false });
  const [error, setError] = useState("");
  const [done, setDone] = useState("");
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    api<{ role?: string; admin_role?: string }>("/auth/me").then((u) => router.replace(homeFor(u.role, u.admin_role))).catch(() => {});
  }, [router]);

  useEffect(() => {
    api<{ admins: { id: number; name: string; business: string; businesses?: SBiz[] }[] }>("/auth/signup/admins")
      .then((r) => setAdmins(r.admins || [])).catch(() => setAdmins([]));
  }, []);
  const adminLabel = (a: { name: string; business: string }) => (a.business ? `${a.name} (${a.business})` : a.name);
  const q = adminQuery.trim().toLowerCase();
  const adminMatches = admins.filter((a) => !q || adminLabel(a).toLowerCase().includes(q)).slice(0, 8);

  const phoneDigits = phone.replace(/\D/g, "").length;
  const phoneCheck = !phone.trim() ? { ok: false, msg: "Phone number is required." }
    : phoneDigits < 7 || phoneDigits > 15 || /[^\d\s+()-]/.test(phone) ? { ok: false, msg: "Enter 7 to 15 digits, for example +91 98765 43210." }
    : { ok: true, msg: "Looks good" };
  const bizList = admins.find((a) => a.id === adminId)?.businesses ?? [];
  const adminCheck = admins.length === 0 ? { ok: true, msg: "" }
    : !adminId ? { ok: false, msg: "Choose your admin (the business that gave you access) from the list." }
    : bizList.length > 0 && !bizId ? { ok: false, msg: "Now choose the business you work for." }
    : { ok: true, msg: "Your account will be under this admin and business." };
  const c = { name: checkName(name), email: checkEmail(email), phone: phoneCheck, admin: adminCheck, password: checkNewPassword(password), confirm: checkConfirm(password, confirm) };
  const allOk = c.name.ok && c.email.ok && c.phone.ok && c.admin.ok && c.password.ok && c.confirm.ok && agree;
  const touch = (k: keyof typeof touched) => setTouched((t) => ({ ...t, [k]: true }));

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    setTouched({ name: true, email: true, phone: true, admin: true, password: true, confirm: true, agree: true });
    if (!allOk) return; // the red messages under the fields say what to fix
    setLoading(true);
    try {
      const r = await api<{ user?: { role?: string; admin_role?: string }; pending?: boolean; message?: string }>("/auth/signup", {
        method: "POST", body: JSON.stringify({ name: name.trim().replace(/\s+/g, " "), email: email.trim().toLowerCase(), phone: phone.trim(), password, admin_id: adminId, business_id: bizId }),
      });
      if (r.pending) setDone(r.message || "Your account was created and is waiting for approval.");
      else router.replace(homeFor(r.user?.role, r.user?.admin_role));
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setLoading(false);
    }
  }

  if (done) {
    return (
      <AuthShell>
        <div className="mb-6"><Brand size={58} center big /></div>
        <div className="mx-auto mb-4 grid h-16 w-16 place-items-center rounded-full bg-purple-500/20 text-purple-300"><Check className="h-8 w-8" /></div>
        <h2 className="text-center text-2xl font-bold">Account created</h2>
        <p className="mt-2 text-center text-slate-300/90">{done}</p>
        <Link href="/login?pending=1" className="sf-signin mt-8 flex items-center justify-center gap-2">Back to Sign In</Link>
      </AuthShell>
    );
  }

  return (
    <AuthShell>
      <div className="mb-5"><Brand size={54} center /></div>
      <h2 className="text-center text-[1.9rem] font-bold">Create your account</h2>
      <p className="mb-6 mt-1 text-center text-slate-300/90">Start creating and publishing with AI agents</p>

      <a href="/api/auth/google/start" className="sf-social w-full">
        <GoogleG /> Continue with Google
      </a>
      <p className="mt-2 text-center text-xs text-slate-300/80">We get only your name and email from Google. Your Google password stays with Google.</p>
      <div className="my-5 flex items-center gap-4 text-sm text-slate-200">
        <span className="h-px flex-1 bg-slate-400/30" />or sign up with email<span className="h-px flex-1 bg-slate-400/30" />
      </div>

      <form onSubmit={onSubmit} noValidate className="space-y-3.5">
        {error && <p role="alert" className="sf-alert rounded-xl px-4 py-3 text-[0.95rem]">{error}</p>}
        <AuthField icon={User} id="name" value={name} placeholder="Full name" autoComplete="name" aria-label="Full name" maxLength={NAME_MAX}
          counter={`${name.length}/${NAME_MAX}`} onChange={(e) => { setName(e.target.value); touch("name"); }}
          check={c.name} show={touched.name} />
        <AuthField icon={Mail} id="email" type="email" value={email} placeholder="Email address" autoComplete="email" aria-label="Email"
          onChange={(e) => { setEmail(e.target.value); touch("email"); setError(""); }} onSuggest={setEmail}
          check={c.email} show={touched.email} />
        <AuthField icon={Phone} id="phone" type="tel" value={phone} placeholder="Phone number (with country code)" autoComplete="tel" aria-label="Phone number"
          onChange={(e) => { setPhone(e.target.value); touch("phone"); }}
          check={c.phone} show={touched.phone} />
        {admins.length > 0 && (
          <div className="relative">
            <AuthField icon={Building2} id="admin" value={adminQuery} placeholder="Your admin (type to search)" autoComplete="off"
              aria-label="Your admin" role="combobox" aria-expanded={adminOpen} aria-controls="admin-list"
              onFocus={() => setAdminOpen(true)} onBlur={() => setTimeout(() => setAdminOpen(false), 150)}
              onChange={(e) => { setAdminQuery(e.target.value); setAdminId(null); setBizId(null); setAdminOpen(true); touch("admin"); }}
              check={c.admin} show={touched.admin} />
            {adminOpen && (
              <ul id="admin-list" role="listbox"
                className="absolute left-0 right-0 top-[3.6rem] z-20 max-h-64 overflow-auto rounded-xl border border-slate-500/40 bg-slate-900/95 p-1 shadow-xl">
                {adminMatches.length === 0 && <li className="px-3 py-2 text-sm text-slate-300">No admin matches “{adminQuery}”.</li>}
                {adminMatches.map((a) => (
                  <li key={a.id} role="option" aria-selected={adminId === a.id}>
                    <button type="button" onMouseDown={(e) => e.preventDefault()}
                      onClick={() => { setAdminId(a.id); setAdminQuery(a.name); setBizId(null); setAdminOpen(false); touch("admin"); }}
                      className={`w-full rounded-lg px-3 py-2 text-left text-sm hover:bg-purple-500/20 ${adminId === a.id ? "bg-purple-500/25 text-white" : "text-slate-200"}`}>
                      <span className="font-semibold">{a.name}</span>{a.business && <span className="text-slate-400"> · {a.business}</span>}
                    </button>
                  </li>
                ))}
              </ul>
            )}
            {adminId && bizList.length > 0 && (
              <div className="mt-2">
                <label htmlFor="business" className="mb-1 block text-xs text-slate-300">Which business do you work for?</label>
                <select id="business" value={bizId ?? ""} onChange={(e) => { setBizId(e.target.value ? Number(e.target.value) : null); touch("admin"); }}
                  className="sf-field !pl-4">
                  <option value="">Choose your business…</option>
                  {bizList.map((b) => <option key={b.id} value={b.id} disabled={b.full}>{b.name} ({b.type}){b.full ? " · no free places" : ""}</option>)}
                </select>
                <p className="mt-1 text-[11px] text-slate-400">You can post only for this business. Your admin can move you later.</p>
              </div>
            )}
          </div>
        )}
        <div>
          <AuthField icon={Lock} id="password" password value={password} placeholder="Create a password" autoComplete="new-password" aria-label="Password"
            onChange={(e) => { setPassword(e.target.value); touch("password"); }}
            check={c.password} show={touched.password}
          />
          <PasswordMeter password={password} />
        </div>
        <AuthField icon={Lock} id="confirm" password value={confirm} placeholder="Confirm password" autoComplete="new-password" aria-label="Confirm password"
          onChange={(e) => { setConfirm(e.target.value); touch("confirm"); }}
          check={c.confirm} show={touched.confirm} />

        <div>
          <label className="flex cursor-pointer items-start gap-3 pt-1 text-sm text-slate-200">
            <input type="checkbox" className="sf-check mt-0.5" checked={agree} onChange={(e) => { setAgree(e.target.checked); touch("agree"); }} />
            <span>I agree to the <span className="text-fuchsia-300">Terms of Service</span> and <span className="text-fuchsia-300">Privacy Policy</span></span>
          </label>
          {touched.agree && !agree && <p role="alert" className="sf-msg-bad mt-1.5 text-sm font-medium">Please accept the Terms and Privacy Policy.</p>}
        </div>

        <button type="submit" disabled={loading || !allOk} className="sf-signin flex items-center justify-center gap-2">
          {loading ? "Creating account…" : <>Create Account <ArrowRight className="h-5 w-5" /></>}
        </button>
      </form>

      <p className="mt-6 text-center text-slate-300/90">
        Already have an account? <Link href="/login" className="font-semibold text-fuchsia-300 hover:text-fuchsia-200">Sign In</Link>
      </p>
    </AuthShell>
  );
}
