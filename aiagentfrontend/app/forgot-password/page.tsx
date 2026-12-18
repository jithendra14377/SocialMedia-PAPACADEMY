
"use client";
// Forgot password in 3 steps: 1) registered email  2) 6-digit code sent to that email  3) new password.
import { useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ArrowLeft, Check, KeyRound, Lock, Mail, MailCheck, ShieldCheck } from "lucide-react";
import { api } from "@/lib/api";
import { AuthField, AuthShell, Brand, PasswordMeter, checkConfirm, checkEmail, checkNewPassword } from "@/components/AuthShell";
 
type Step = "email" | "code" | "password";
const RESEND_SECONDS = 30;
 
export default function ForgotPasswordPage() {
  const router = useRouter();
  const [step, setStep] = useState<Step>("email");
  const [email, setEmail] = useState("");
  const [digits, setDigits] = useState<string[]>(["", "", "", "", "", ""]);
  const [token, setToken] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [touched, setTouched] = useState({ email: false, password: false, confirm: false });
  const [error, setError] = useState("");
  const [info, setInfo] = useState("");
  const [loading, setLoading] = useState(false);
  const [wait, setWait] = useState(0);
  const boxes = useRef<(HTMLInputElement | null)[]>([]);
 
  useEffect(() => {
    if (wait <= 0) return;
    const t = setTimeout(() => setWait((w) => w - 1), 1000);
    return () => clearTimeout(t);
  }, [wait]);
 
  async function sendCode(e?: FormEvent) {
    e?.preventDefault();
    setError(""); setInfo("");
    const em = email.trim().toLowerCase();
    setTouched((t) => ({ ...t, email: true }));
    if (!checkEmail(em).ok) return; // the red message under the field says what to fix
    setLoading(true);
    try {
      await api("/auth/otp/send", { method: "POST", body: JSON.stringify({ email: em }) });
      setEmail(em);
      setDigits(["", "", "", "", "", ""]);
      setStep("code");
      setWait(RESEND_SECONDS);
      if (step === "code") setInfo("A new code was sent. Use the latest code.");
      setTimeout(() => boxes.current[0]?.focus(), 50);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setLoading(false);
    }
  }
 
  function setDigit(i: number, v: string) {
    const only = v.replace(/\D/g, "");
    if (only.length > 1) {
      // pasted the whole code
      const next = only.slice(0, 6).split("");
      while (next.length < 6) next.push("");
      setDigits(next);
      boxes.current[Math.min(only.length, 5)]?.focus();
      return;
    }
    const next = [...digits];
    next[i] = only;
    setDigits(next);
    if (only && i < 5) boxes.current[i + 1]?.focus();
  }
 
  function onKey(i: number, e: KeyboardEvent<HTMLInputElement>) {
    if (e.key === "Backspace" && !digits[i] && i > 0) boxes.current[i - 1]?.focus();
    if (e.key === "ArrowLeft" && i > 0) boxes.current[i - 1]?.focus();
    if (e.key === "ArrowRight" && i < 5) boxes.current[i + 1]?.focus();
  }
 
  async function verify(e: FormEvent) {
    e.preventDefault();
    setError(""); setInfo("");
    const code = digits.join("");
    if (code.length !== 6) return setError("Enter the 6-digit code from your email.");
    setLoading(true);
    try {
      const r = await api<{ token: string }>("/auth/otp/verify", { method: "POST", body: JSON.stringify({ email, code }) });
      setToken(r.token);
      setStep("password");
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setLoading(false);
    }
  }
 
  async function savePassword(e: FormEvent) {
    e.preventDefault();
    setError("");
    setTouched((t) => ({ ...t, password: true, confirm: true }));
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
 
  const stepNo = step === "email" ? 1 : step === "code" ? 2 : 3;
  const Icon = step === "email" ? KeyRound : step === "code" ? MailCheck : ShieldCheck;
 
  return (
    <AuthShell>
      <div className="mb-5"><Brand size={54} center /></div>
 
      {/* step indicator */}
      <div className="mb-5 flex items-center justify-center gap-2 text-xs font-semibold">
        {["Email", "Verify code", "New password"].map((label, i) => (
          <div key={label} className="flex items-center gap-2">
            {i > 0 && <span className={`h-px w-6 ${i < stepNo ? "bg-[#1fa9a0]" : "bg-slate-400/30"}`} />}
            <span className={`grid h-6 w-6 place-items-center rounded-full ${i + 1 < stepNo ? "bg-[#1fa9a0] text-white" : i + 1 === stepNo ? "bg-[#16294b] text-white" : "bg-slate-400/30 text-slate-300"}`}>
              {i + 1 < stepNo ? <Check className="h-3.5 w-3.5" /> : i + 1}
            </span>
            <span className={i + 1 === stepNo ? "" : "text-slate-300/80"}>{label}</span>
          </div>
        ))}
      </div>
 
      <div className="mx-auto mb-4 grid h-16 w-16 place-items-center rounded-2xl bg-purple-500/20 text-purple-300">
        <Icon className="h-8 w-8" />
      </div>
 
      {step === "email" && (
        <>
          <h2 className="text-center text-[1.9rem] font-bold">Forgot password?</h2>
          <p className="mb-6 mt-1 text-center text-slate-300/90">Enter your registered email. We&apos;ll send a 6-digit code to verify it&apos;s you.</p>
          <form onSubmit={sendCode} noValidate className="space-y-4">
            {error && <p role="alert" className="sf-alert rounded-xl px-4 py-3 text-[0.95rem]">{error}</p>}
            <AuthField icon={Mail} id="email" type="email" value={email} placeholder="Registered email" autoComplete="email" aria-label="Email" autoFocus
              onChange={(e) => { setEmail(e.target.value); setTouched((t) => ({ ...t, email: true })); setError(""); }} onSuggest={setEmail}
              check={checkEmail(email)} show={touched.email} />
            <button type="submit" disabled={loading || (touched.email && !checkEmail(email).ok)} className="sf-signin">{loading ? "Sending code…" : "Send OTP"}</button>
          </form>
        </>
      )}
 
      {step === "code" && (
        <>
          <h2 className="text-center text-[1.9rem] font-bold">Enter the code</h2>
          <p className="mb-6 mt-1 text-center text-slate-300/90">
            If <b className="text-white">{email}</b> is registered, a 6-digit code was sent to it. The code works for 10 minutes.
          </p>
          <form onSubmit={verify} noValidate className="space-y-4">
            <div className="flex justify-center gap-2 sm:gap-3">
              {digits.map((d, i) => (
                <input key={i} ref={(el) => { boxes.current[i] = el; }} value={d} inputMode="numeric" autoComplete={i === 0 ? "one-time-code" : "off"}
                  maxLength={6} aria-label={`Digit ${i + 1}`} onChange={(e) => setDigit(i, e.target.value)} onKeyDown={(e) => onKey(i, e)}
                  className={`sf-field !h-14 !w-12 !px-0 text-center text-2xl font-bold sm:!w-14 ${error ? "sf-field-bad" : d ? "sf-field-ok" : ""}`} />
              ))}
            </div>
            {info && <p className="rounded-xl bg-purple-500/15 px-4 py-2.5 text-sm text-purple-300">{info}</p>}
            {error && <p role="alert" className="sf-alert rounded-xl px-4 py-3 text-[0.95rem]">{error}</p>}
            <button type="submit" disabled={loading} className="sf-signin">{loading ? "Checking…" : "Verify OTP"}</button>
          </form>
          <div className="mt-4 flex items-center justify-between text-sm">
            <button type="button" onClick={() => { setStep("email"); setError(""); setInfo(""); }} className="text-slate-300 hover:text-white">Change email</button>
            {wait > 0
              ? <span className="text-slate-300/80">Resend code in {wait}s</span>
              : <button type="button" onClick={() => sendCode()} disabled={loading} className="font-semibold text-fuchsia-300 hover:text-fuchsia-200">Resend code</button>}
          </div>
        </>
      )}
 
      {step === "password" && (
        <>
          <h2 className="text-center text-[1.9rem] font-bold">Set a new password</h2>
          <p className="mb-6 mt-1 text-center text-slate-300/90">Email verified. Choose a new password for <b className="text-white">{email}</b>.</p>
          <form onSubmit={savePassword} noValidate className="space-y-4">
            {error && <p role="alert" className="sf-alert rounded-xl px-4 py-3 text-[0.95rem]">{error}</p>}
            <div>
              <AuthField icon={Lock} id="new-password" password value={password} placeholder="New password" autoComplete="new-password"
                aria-label="New password" autoFocus onChange={(e) => { setPassword(e.target.value); setTouched((t) => ({ ...t, password: true })); }}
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
 