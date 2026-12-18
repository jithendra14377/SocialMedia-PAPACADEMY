"use client";
import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ArrowRight, Lock, Mail } from "lucide-react";
import { api } from "@/lib/api";
import { useQueryParam } from "@/lib/useQueryParam";
import { AuthField, AuthShell, Brand, GoogleG, checkEmail, checkLoginPassword, homeFor } from "@/components/AuthShell";

// What to show after Google sends the person back: [message, is it an error?]
const GOOGLE_MSG: Record<string, [string, boolean]> = {
  notset: ["Google sign-in is not switched on yet. The site owner must add the Google keys (see the setup guide). Use your email and password for now.", false],
  cancelled: ["Google sign-in was cancelled.", false],
  failed: ["Google sign-in did not finish. Please try again.", true],
  unverified: ["Your Google email is not verified, so we could not use it.", true],
  closed: ["New sign-ups are closed right now. Please contact the administrator.", true],
  suspended: ["Your account is suspended. Please contact support.", true],
  inactive: ["This account is not active. Please contact support.", true],
  maintenance: ["PAPACADEMY Social Media is under maintenance. Please try again soon.", true],
};

export default function LoginPage() {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [touched, setTouched] = useState({ email: false, password: false }); // show checks once the person types or leaves a field
  const [remember, setRemember] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  // Messages that come in the address bar (?reset=1, ?pending=1, ?google=...). Hidden once the person acts.
  const [urlSeen, setUrlSeen] = useState(false);
  const qReset = useQueryParam("reset"), qPending = useQueryParam("pending"), qGoogle = useQueryParam("google");
  const g = qGoogle && GOOGLE_MSG[qGoogle] ? GOOGLE_MSG[qGoogle] : null;
  const urlError = !urlSeen && g && g[1] ? g[0] : "";
  const urlNotice = urlSeen ? "" : g && !g[1] ? g[0]
    : qReset === "1" ? "Your password was changed. Sign in with the new password."
    : qPending === "1" ? "Your account was created. You can sign in once an administrator approves it." : "";
  const shownError = error || urlError;
  const shownNotice = notice || (error ? "" : urlNotice);
  const [loading, setLoading] = useState(false);

  // Already signed in? Go straight in.
  useEffect(() => {
    api<{ role?: string; admin_role?: string }>("/auth/me").then((u) => router.replace(homeFor(u.role, u.admin_role))).catch(() => {});
  }, [router]);

  async function onSubmit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setError(""); setNotice(""); setUrlSeen(true);
    // Read the real field values too, because browser autofill can skip React's onChange
    const fd = new FormData(e.currentTarget);
    const em = String(fd.get("email") || email).trim();
    const pw = String(fd.get("password") || password);
    if (em !== email) setEmail(em);
    if (pw !== password) setPassword(pw);
    setTouched({ email: true, password: true });
    if (!checkEmail(em).ok || !checkLoginPassword(pw).ok) return; // the red messages under the fields say what to fix
    setLoading(true);
    try {
      const res = await api<{ user: { role?: string; admin_role?: string } }>("/auth/login", { method: "POST", body: JSON.stringify({ email: em, password: pw, remember }) });
      router.replace(homeFor(res.user.role, res.user.admin_role));
    } catch (err) {
      const x = err as { status?: number; message: string };
      setError(x.status === 401 ? "Invalid email or password" : x.message);
    } finally {
      setLoading(false);
    }
  }


  return (
    <AuthShell>
      <div className="mb-6"><Brand size={58} center big /></div>
      <h2 className="text-center text-[2rem] font-bold">Welcome Back</h2>
      <p className="mb-7 mt-1 text-center text-[1.05rem] text-slate-300/90">Sign in to your PAPACADEMY Social Media account</p>

      <form onSubmit={onSubmit} noValidate className="space-y-4">
        {shownError && <p role="alert" className="sf-alert rounded-xl px-4 py-3 text-[0.95rem]">{shownError}</p>}
        {shownNotice && <p role="status" className="rounded-xl bg-purple-500/15 px-4 py-2.5 text-center text-sm text-purple-200">{shownNotice}</p>}

        <AuthField icon={Mail} id="email" name="email" type="email" value={email} placeholder="Enter your email" autoComplete="email" aria-label="Email"
          onChange={(e) => { setEmail(e.target.value); setTouched((t) => ({ ...t, email: true })); setError(""); }}
          onBlur={() => email && setTouched((t) => ({ ...t, email: true }))}
          check={checkEmail(email)} show={touched.email} onSuggest={setEmail} />
        <AuthField icon={Lock} id="password" name="password" password value={password} placeholder="Enter your password"
          autoComplete="current-password" aria-label="Password"
          onChange={(e) => { setPassword(e.target.value); setTouched((t) => ({ ...t, password: true })); setError(""); }}
          check={checkLoginPassword(password)} show={touched.password} />

        <div className="flex items-center justify-between pt-1 text-[0.95rem]">
          <label className="flex cursor-pointer items-center gap-3">
            <input type="checkbox" className="sf-check" checked={remember} onChange={(e) => setRemember(e.target.checked)} />
            Remember me
          </label>
          <Link href="/forgot-password" className="font-medium text-fuchsia-300 hover:text-fuchsia-200">Forgot password?</Link>
        </div>

        <button type="submit" disabled={loading} className="sf-signin mt-1 flex items-center justify-center gap-2">
          {loading ? "Signing in…" : <>Sign In <ArrowRight className="h-5 w-5" /></>}
        </button>
      </form>

      <div className="my-5 flex items-center gap-4 text-slate-200">
        <span className="h-px flex-1 bg-slate-400/30" />OR<span className="h-px flex-1 bg-slate-400/30" />
      </div>

      <a href="/api/auth/google/start" className="sf-social w-full">
        <GoogleG /> Continue with Google
      </a>

      <p className="mt-6 text-center text-slate-300/90">
        Don&apos;t have an account?{" "}
        <Link href="/signup" className="font-semibold text-fuchsia-300 hover:text-fuchsia-200">Sign Up</Link>
      </p>
    </AuthShell>
  );
}
 