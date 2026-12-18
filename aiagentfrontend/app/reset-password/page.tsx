"use client";
import { useEffect, useState, useSyncExternalStore } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ArrowLeft, Lock, ShieldCheck } from "lucide-react";
import { api } from "@/lib/api";
import { AuthField, AuthShell, Brand, PasswordMeter, checkConfirm, checkNewPassword } from "@/components/AuthShell";
 
export default function ResetPasswordPage() {
  const router = useRouter();
  // token from the link: null while the page is first drawn, "" when the link has none
  const token = useSyncExternalStore(() => () => {}, () => new URLSearchParams(window.location.search).get("token") ?? "", () => null);
  const [checked, setChecked] = useState<{ token: string; valid: boolean } | null>(null);
  const valid = token === null ? null : token === "" ? false : checked?.token === token ? checked.valid : null;
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [touched, setTouched] = useState({ password: false, confirm: false });
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
 
  useEffect(() => {
    if (!token) return;
    api<{ valid: boolean }>(`/auth/reset-password/check?token=${encodeURIComponent(token)}`)
      .then((r) => setChecked({ token, valid: r.valid })).catch(() => setChecked({ token, valid: false }));
  }, [token]);
 
  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    setTouched({ password: true, confirm: true });
    if (!checkNewPassword(password).ok || !checkConfirm(password, confirm).ok) return;
    setLoading(true);
    try {
      await api("/auth/reset-password", { method: "POST", body: JSON.stringify({ token, password }) });
      router.replace("/login?reset=1");
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setLoading(false);
    }
  }
 
  return (
    <AuthShell>
      <div className="mb-6"><Brand size={54} center /></div>
      <div className="mx-auto mb-4 grid h-16 w-16 place-items-center rounded-2xl bg-purple-500/20 text-purple-300"><ShieldCheck className="h-8 w-8" /></div>
      {valid === null && <p className="text-center text-slate-300">Checking your link…</p>}
      {valid === false && (
        <>
          <h2 className="text-center text-2xl font-bold">This link has expired</h2>
          <p className="mt-2 text-center text-slate-300/90">Reset links work once and only for a short time. Ask for a new one.</p>
          <Link href="/forgot-password" className="sf-signin mt-6 flex items-center justify-center">Get a new link</Link>
        </>
      )}
      {valid && (
        <>
          <h2 className="text-center text-[1.9rem] font-bold">Set a new password</h2>
          <p className="mb-6 mt-1 text-center text-slate-300/90">Choose a password you haven&apos;t used here before.</p>
          <form onSubmit={onSubmit} noValidate className="space-y-4">
            {error && <p role="alert" className="sf-alert rounded-xl px-4 py-3 text-[0.95rem]">{error}</p>}
            <div>
              <AuthField icon={Lock} id="new-password" password value={password} placeholder="New password" autoComplete="new-password"
                aria-label="New password" onChange={(e) => { setPassword(e.target.value); setTouched((t) => ({ ...t, password: true })); }}
                check={checkNewPassword(password)} show={touched.password} />
              <PasswordMeter password={password} />
            </div>
            <AuthField icon={Lock} id="confirm-password" password value={confirm} placeholder="Confirm new password" autoComplete="new-password"
              aria-label="Confirm new password" onChange={(e) => { setConfirm(e.target.value); setTouched((t) => ({ ...t, confirm: true })); }}
              check={checkConfirm(password, confirm)} show={touched.confirm} />
            <button type="submit" disabled={loading || !checkNewPassword(password).ok || !checkConfirm(password, confirm).ok} className="sf-signin">{loading ? "Saving…" : "Reset Password"}</button>
          </form>
        </>
      )}
      <Link href="/login" className="mt-8 flex items-center justify-center gap-2 text-slate-300 hover:text-white">
        <ArrowLeft className="h-4 w-4" /> Back to Sign In
      </Link>
    </AuthShell>
  );
}
 