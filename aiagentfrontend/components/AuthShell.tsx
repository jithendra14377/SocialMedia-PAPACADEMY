"use client";
/* eslint-disable @next/next/no-img-element */
// Shared frame for Login, Sign Up, Forgot Password and Reset Password: the art on the left, the card on the right.
import { useEffect, useRef, useState, type ComponentType, type ReactNode } from "react";
import { AlertCircle, BadgeCheck, CheckCircle2, Circle, Eye, EyeOff, Lightbulb } from "lucide-react";
import { BrandTile } from "@/components/BrandTile";
import { FeatureIcon, HeroRobot, Mountains, OrbitRing, Waves } from "@/components/AuthArt";
import { LogoMark } from "@/components/LogoMark";
 
/** Where each account lands after signing in: super admin -> Super Admin portal, client admin -> Admin portal, user -> app. */
export const homeFor = (role?: string, adminRole?: string) =>
  role === "super_admin" ? (adminRole === "superadmin" ? "/super/dashboard" : "/admin/dashboard") : "/app/dashboard";
 
const ORBIT = [
  { b: "instagram", x: 112, y: 8, r: -6, d: 0 },
  { b: "facebook", x: 224, y: 44, r: 10, d: 0.8 },
  { b: "youtube", x: 34, y: 96, r: -8, d: 1.6 },
  { b: "linkedin", x: 130, y: 118, r: 6, d: 0.4 },
  { b: "x", x: 238, y: 150, r: 8, d: 1.2 },
  { b: "tiktok", x: 112, y: 230, r: -4, d: 2 },
] as const;
 
const FEATURES = [
  { icon: "wand", label: "AI Content Creation" },
  { icon: "layers", label: "Multi-Platform Publishing" },
  { icon: "calendar", label: "Smart Scheduling" },
  { icon: "chart", label: "Performance Analytics" },
] as const;
 
export function Brand({ size, center = false, big = false }: { size: number; center?: boolean; big?: boolean }) {
  return (
    <div className={`flex items-center gap-3 ${center ? "justify-center" : ""}`}>
      <LogoMark size={size} />
      <div className="text-left leading-tight">
        <div className={`${big ? "text-[2.1rem]" : "text-[1.9rem]"} font-bold`}>
          PAPACADEMY<span className="sf-auth-accent bg-gradient-to-r from-purple-300 to-fuchsia-300 bg-clip-text text-transparent"> Social Media</span>
        </div>
        <div className="text-sm text-slate-300/85">AI Social Media Agent Studio</div>
      </div>
    </div>
  );
}
 
export function GoogleG() {
  return (
    <svg width="22" height="22" viewBox="0 0 48 48" aria-hidden="true">
      <path fill="#EA4335" d="M24 9.5c3.54 0 6.71 1.22 9.21 3.6l6.85-6.85C35.9 2.38 30.47 0 24 0 14.62 0 6.51 5.38 2.56 13.22l7.98 6.19C12.43 13.72 17.74 9.5 24 9.5z" />
      <path fill="#4285F4" d="M46.98 24.55c0-1.57-.15-3.09-.38-4.55H24v9.02h12.94c-.58 2.96-2.26 5.48-4.78 7.18l7.73 6c4.51-4.18 7.09-10.36 7.09-17.65z" />
      <path fill="#FBBC05" d="M10.53 28.59c-.48-1.45-.76-2.99-.76-4.59s.27-3.14.76-4.59l-7.98-6.19C.92 16.46 0 20.12 0 24c0 3.88.92 7.54 2.56 10.78l7.97-6.19z" />
      <path fill="#34A853" d="M24 48c6.48 0 11.93-2.13 15.89-5.81l-7.73-6c-2.15 1.45-4.92 2.3-8.16 2.3-6.26 0-11.57-4.22-13.47-9.91l-7.98 6.19C6.51 42.62 14.62 48 24 48z" />
    </svg>
  );
}
 
export function MicrosoftLogo() {
  return (
    <svg width="22" height="22" viewBox="0 0 23 23" aria-hidden="true">
      <rect width="11" height="11" fill="#f25022" />
      <rect x="12" width="11" height="11" fill="#7fba00" />
      <rect y="12" width="11" height="11" fill="#00a4ef" />
      <rect x="12" y="12" width="11" height="11" fill="#ffb900" />
    </svg>
  );
}
 
 
export function AuthShell({ children }: { children: ReactNode }) {
  const [robotPhoto, setRobotPhoto] = useState(true); // uses /robot.png if you add one
  const robotRef = useRef<HTMLImageElement>(null);
  useEffect(() => { // the image can fail before React is ready, so check once after loading too
    const img = robotRef.current;
    if (img && img.complete && img.naturalWidth === 0) setRobotPhoto(false);
  }, []);
  return (
    <div className="sf-auth-bg relative min-h-screen overflow-x-hidden text-white">
      <Waves />
      <div className="relative mx-auto grid min-h-screen max-w-[1700px] items-center gap-6 px-[4vw] py-8 lg:grid-cols-[1.18fr_1fr]">
        {/* ---------------- LEFT: brand, headline, robot, features ---------------- */}
        <section className="sf-auth-left relative hidden min-h-[calc(100vh-4rem)] flex-col lg:flex">
          <Brand size={58} />
          <h1 className="mt-10 text-[clamp(2.4rem,3.7vw,3.7rem)] font-bold leading-[1.12] tracking-tight">
            Create Once.<br />Publish Everywhere.<br />
            with{" "}
            <span className="sf-auth-accent bg-gradient-to-r from-fuchsia-300 via-cyan-300 to-purple-400 bg-clip-text text-transparent">AI Agents</span>
          </h1>
          <p className="mt-5 max-w-[26rem] text-[1.05rem] leading-relaxed text-slate-300/90">
            Plan, create, automate, and publish content across all your social media platforms using powerful AI agents.
          </p>
 
          <div className="relative mt-3 h-[clamp(300px,40vh,430px)]">
            <Mountains className="sf-auth-mountains pointer-events-none absolute -left-[8vw] bottom-0 h-[44%] w-[calc(100%+8vw)]" />
            {robotPhoto ? (
              <img ref={robotRef} src="/robot.png" alt="" onError={() => setRobotPhoto(false)}
                className="sf-auth-robot absolute bottom-0 left-0 h-full w-auto mix-blend-screen" />
            ) : (
              <HeroRobot className="absolute bottom-0 left-[1vw] h-full w-auto" />
            )}
            <div className="absolute left-[34%] top-[-3%] h-[340px] w-[340px] origin-top-left scale-[.85] 2xl:scale-100">
              <OrbitRing className="pointer-events-none absolute inset-0 h-full w-full" />
              {ORBIT.map((p) => (
                <div key={p.b} className="sf-float absolute"
                  style={{ left: p.x, top: p.y, animationDelay: `${p.d}s`, ["--r"]: `${p.r}deg` } as React.CSSProperties}>
                  <BrandTile brand={p.b} size={72} />
                </div>
              ))}
            </div>
          </div>
 
          <div className="mt-4 flex items-start">
            {FEATURES.map((f, i) => (
              <div key={f.label} className="flex items-start">
                {i > 0 && <span className="mx-4 mt-2 h-14 w-px bg-violet-400/20" />}
                <div className="flex w-[118px] flex-col items-center gap-2 text-center text-[13px] leading-tight text-slate-200">
                  <span className="sf-feature"><FeatureIcon name={f.icon} /></span>
                  {f.label}
                </div>
              </div>
            ))}
          </div>
        </section>
 
        <main className="sf-auth-card mx-auto flex w-full max-w-[600px] flex-col justify-center p-8 sm:p-10 lg:min-h-[min(760px,calc(100vh-3rem))] lg:justify-self-end">
          {children}
        </main>
      </div>
    </div>
  );
}
 
 
/* =====================================================================
   Live checks for Sign in, Sign up, Forgot password and New password.
   Each field turns green with a tick when it is right, and red with a
   short message telling the person what to fix, while they type.
   ===================================================================== */
export type Check = { ok: boolean; msg: string; suggest?: string };
 
const COMMON_DOMAINS = ["gmail.com", "yahoo.com", "outlook.com", "hotmail.com", "icloud.com", "rediffmail.com", "yahoo.co.in", "live.com", "protonmail.com"];
 
function distance(a: string, b: string) { // how many letters differ (Levenshtein)
  const d = Array.from({ length: a.length + 1 }, (_, i) => [i, ...Array(b.length).fill(0)]);
  for (let j = 1; j <= b.length; j++) d[0]![j] = j;
  for (let i = 1; i <= a.length; i++)
    for (let j = 1; j <= b.length; j++)
      d[i]![j] = Math.min(d[i - 1]![j]! + 1, d[i]![j - 1]! + 1, d[i - 1]![j - 1]! + (a[i - 1] === b[j - 1] ? 0 : 1));
  return d[a.length]![b.length]!;
}
 
export function checkEmail(raw: string): Check {
  const v = raw.trim();
  if (!v) return { ok: false, msg: "Email address is required." };
  if (/\s/.test(v)) return { ok: false, msg: "Email cannot contain spaces." };
  if (!v.includes("@")) return { ok: false, msg: "Email must contain @ (e.g. name@gmail.com)." };
  if (v.split("@").length > 2) return { ok: false, msg: "Email can contain only one @." };
  const [local, domain] = v.split("@") as [string, string];
  if (!local) return { ok: false, msg: "Add your name before @ (e.g. name@gmail.com)." };
  if (!/^[A-Za-z0-9._%+-]+$/.test(local)) return { ok: false, msg: "Before @ use only letters, numbers and . _ - +" };
  if (local.startsWith(".") || local.endsWith(".") || local.includes("..")) return { ok: false, msg: "Dots cannot be at the start, end or next to each other." };
  if (!domain) return { ok: false, msg: "Add the domain after @ (e.g. gmail.com)." };
  if (!domain.includes(".")) return { ok: false, msg: "Add the ending after the domain, like .com or .in" };
  if (!/^[A-Za-z0-9.-]+$/.test(domain) || domain.includes("..") || /^[.-]|[.-]$/.test(domain))
    return { ok: false, msg: "The part after @ is not valid (e.g. gmail.com)." };
  const tld = domain.split(".").pop() ?? "";
  if (!/^[A-Za-z]{2,}$/.test(tld)) return { ok: false, msg: "The ending must be at least 2 letters, like .com or .in" };
  const d = domain.toLowerCase();
  if (!COMMON_DOMAINS.includes(d)) {
    const near = COMMON_DOMAINS.find((c) => distance(d, c) <= 2);
    if (near) return { ok: true, msg: "", suggest: `${local}@${near}` };
  }
  return { ok: true, msg: "Valid email address" };
}
 
export const NAME_MAX = 50;
export function checkName(raw: string): Check {
  const v = raw.trim();
  if (!v) return { ok: false, msg: "Full name is required." };
  if (/\d/.test(v)) return { ok: false, msg: "Name cannot contain numbers." };
  if (!/^[\p{L}][\p{L} .'-]*$/u.test(v)) return { ok: false, msg: "Use letters only (spaces, . ' - are fine)." };
  if (v.replace(/[^\p{L}]/gu, "").length < 2) return { ok: false, msg: "Name must have at least 2 letters." };
  if (/\s{2,}/.test(raw.trim())) return { ok: false, msg: "Use only one space between words." };
  return { ok: true, msg: "Looks good" };
}
 
/** Password rules shown as chips. "required" ones must pass; the others make it stronger. */
export const PW_RULES: { label: string; required: boolean; test: (p: string) => boolean }[] = [
  { label: "8+ characters", required: true, test: (p) => p.length >= 8 },
  { label: "A letter", required: true, test: (p) => /[A-Za-z]/.test(p) },
  { label: "A number", required: true, test: (p) => /\d/.test(p) },
  { label: "UPPER & lower case", required: false, test: (p) => /[A-Z]/.test(p) && /[a-z]/.test(p) },
  { label: "A symbol (!@#…)", required: false, test: (p) => /[^A-Za-z0-9\s]/.test(p) },
];
export function checkNewPassword(p: string): Check {
  if (!p) return { ok: false, msg: "Password is required." };
  if (/\s/.test(p)) return { ok: false, msg: "Password cannot contain spaces." };
  const miss = PW_RULES.filter((r) => r.required && !r.test(p)).map((r) => r.label.toLowerCase());
  if (miss.length) return { ok: false, msg: `Add ${miss.join(", ").replace("8+ characters", "at least 8 characters")}.` };
  return { ok: true, msg: "Strong enough" };
}
export function checkConfirm(p: string, c: string): Check {
  if (!c) return { ok: false, msg: "Please confirm your password." };
  if (c !== p) return { ok: false, msg: p.startsWith(c) ? "Keep typing… passwords do not match yet." : "Passwords do not match." };
  return { ok: true, msg: "Passwords match" };
}
export function checkLoginPassword(p: string): Check {
  if (!p) return { ok: false, msg: "Password is required." };
  if (p.length < 8) return { ok: false, msg: `Password must be at least 8 characters (${p.length}/8).` };
  return { ok: true, msg: "" };
}
 
/** One input with an icon, green/red border, a tick when right, and the message under it. */
export function AuthField({ icon: Icon, check, show, onSuggest, password, counter, ...input }: {
  icon: ComponentType<{ className?: string }>; check: Check; show: boolean; onSuggest?: (v: string) => void;
  password?: boolean; counter?: string;
} & React.InputHTMLAttributes<HTMLInputElement>) {
  const [visible, setVisible] = useState(false);
  const state = !show ? "" : check.ok ? "sf-field-ok" : "sf-field-bad";
  const msgId = input.id ? `${input.id}-msg` : undefined;
  return (
    <div>
      <div className="relative">
        <Icon className="pointer-events-none absolute left-4 top-1/2 h-5 w-5 -translate-y-1/2 text-slate-300/70" />
        <input {...input} type={password ? (visible ? "text" : "password") : input.type}
          aria-invalid={show && !check.ok} aria-describedby={msgId}
          className={`sf-field ${password ? "!pr-20" : "!pr-12"} ${state}`} />
        <span className="absolute right-4 top-1/2 flex -translate-y-1/2 items-center gap-2">
          {counter && <span className="text-xs text-slate-300/70">{counter}</span>}
          {show && check.ok && !check.suggest && <BadgeCheck aria-hidden className="sf-tick h-5 w-5" />}
          {password && (
            <button type="button" onClick={() => setVisible(!visible)} aria-label={visible ? "Hide password" : "Show password"}
              className="text-slate-300/70 hover:text-white">
              {visible ? <Eye className="h-5 w-5" /> : <EyeOff className="h-5 w-5" />}
            </button>
          )}
        </span>
      </div>
      {show && (check.suggest ? (
        <p id={msgId} className="sf-msg-hint mt-1.5 flex items-center gap-1.5 text-sm font-medium">
          <Lightbulb className="h-4 w-4 shrink-0" /> Did you mean
          <button type="button" onClick={() => onSuggest?.(check.suggest!)} className="sf-suggest rounded-md px-1.5 font-semibold underline">{check.suggest}</button>?
        </p>
      ) : check.msg ? (
        <p id={msgId} role={check.ok ? undefined : "alert"} className={`mt-1.5 flex items-center gap-1.5 text-sm font-medium ${check.ok ? "sf-msg-ok" : "sf-msg-bad"}`}>
          {check.ok ? <CheckCircle2 className="h-4 w-4 shrink-0" /> : <AlertCircle className="h-4 w-4 shrink-0" />} {check.msg}
        </p>
      ) : null)}
    </div>
  );
}
 
/** Strength bar (5 steps) and the rule chips, shown under a new password. */
export function PasswordMeter({ password }: { password: string }) {
  if (!password) return null;
  const score = PW_RULES.filter((r) => r.test(password)).length; // 0..5
  const requiredOk = PW_RULES.every((r) => !r.required || r.test(password));
  const level = !requiredOk ? Math.min(score, 1) : score; // stays "Weak" until the required rules pass
  const [label, tone] = [["Weak", "bad"], ["Weak", "bad"], ["Fair", "mid"], ["Good", "mid"], ["Strong", "ok"], ["Very strong", "ok"]][level]!;
  return (
    <div className="mt-2">
      <div className="flex gap-1.5">
        {[1, 2, 3, 4, 5].map((i) => <span key={i} className={`h-1.5 flex-1 rounded-full ${i <= Math.max(level, 1) ? `sf-bar-${tone}` : "sf-bar-off"}`} />)}
      </div>
      <p className="mt-1.5 text-sm">Password strength: <b className={`sf-msg-${tone === "mid" ? "hint" : tone}`}>{label}</b></p>
      <ul className="mt-2 flex flex-wrap gap-1.5">
        {PW_RULES.map((r) => {
          const ok = r.test(password);
          return (
            <li key={r.label} className={`sf-chip flex items-center gap-1 rounded-full border px-2.5 py-1 text-xs ${ok ? "sf-chip-ok" : ""}`}>
              {ok ? <CheckCircle2 className="h-3.5 w-3.5" /> : <Circle className="h-3.5 w-3.5" />} {r.label}
              {!ok && r.required && <span className="sf-msg-bad ml-0.5 font-semibold">required</span>}
            </li>
          );
        })}
      </ul>
    </div>
  );
}
 