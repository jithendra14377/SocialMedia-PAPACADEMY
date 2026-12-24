"use client";
import { useEffect, useState } from "react";
import { createPortal } from "react-dom";
import { Building2, CircleCheck, ShieldAlert, X } from "lucide-react";
import { api, BUSINESS_EVENT, type BusinessBlock } from "@/lib/api";
import { BusinessTypeField, typeOk } from "@/components/BusinessTypeField";
const PLATFORM: Record<string, string> = { instagram: "Instagram", facebook: "Facebook", youtube: "YouTube", linkedin: "LinkedIn", x: "X (Twitter)", tiktok: "TikTok" };
export function BusinessPermission() {
  const [d, setD] = useState<BusinessBlock | null>(null);
  const [type, setType] = useState("other");
  const [own, setOwn] = useState("");
  const [name, setName] = useState("");
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [sent, setSent] = useState("");
  const [err, setErr] = useState("");
  useEffect(() => {
    const open = (e: Event) => {
      const x = (e as CustomEvent<BusinessBlock>).detail;
      setD(x); setType(x.detected_type ?? "other"); setOwn(""); setName(""); setReason(""); setSent(""); setErr("");
    };
    window.addEventListener(BUSINESS_EVENT, open);
    return () => window.removeEventListener(BUSINESS_EVENT, open);
  }, []);
  useEffect(() => {
    if (!d) return;
    const key = (e: KeyboardEvent) => { if (e.key === "Escape") setD(null); };
    document.addEventListener("keydown", key);
    return () => document.removeEventListener("keydown", key);
  }, [d]);
  if (!d) return null;
  const kind = d.request_kind === "unrestrict" ? "unrestrict" : d.request_kind === "content" ? "content" : "integration";
  const left = Math.max(0, d.strike_limit - d.strikes);
  const content = d.request_kind === "content" || !!d.frozen;      // wrong content, not a wrong account
  const heading = d.frozen ? "Your Content tab is temporarily frozen" : content && !d.restricted ? `Warning ${d.strikes} of ${d.strike_limit - 1}` :
    d.restricted && kind !== "unrestrict" ? "Your account was restricted" : "Ask permission from the Super Admin";
  async function send() {
    if (!d) return;
    setBusy(true); setErr("");
    try {
      const r = await api<{ already?: boolean }>("/business-requests", {
        method: "POST",
        body: JSON.stringify({ kind, business_type: type, type_name: own, business_name: name, platform: d.platform, reason, excerpt: d.excerpt }),
      });
      setSent(r.already ? "You already asked for this. The Super Admin will answer soon." :
        "Your request was sent to the Super Admin. You will get a notification when it is approved or rejected.");
    } catch (e) { setErr((e as Error).message); }
    finally { setBusy(false); }
  }
  return createPortal(
    <div className="sf-bg fixed inset-0 z-[120] grid place-items-center p-4" style={{ background: "rgba(0,0,0,0.75)" }} onMouseDown={(e) => { if (e.target === e.currentTarget) setD(null); }}>
      <div role="dialog" aria-modal="true" aria-labelledby="biz-perm-title" className="sf-panel w-full max-w-lg p-6 text-white">
        <div className="mb-3 flex items-start gap-3">
          <span className="grid h-11 w-11 shrink-0 place-items-center rounded-xl bg-amber-500/20"><ShieldAlert className="h-6 w-6 text-amber-300" /></span>
          <div className="min-w-0 flex-1">
            <h2 id="biz-perm-title" className="text-lg font-bold">{heading}</h2>
            <p className="text-sm text-violet-200/85">{d.message}</p>
          </div>
          <button type="button" aria-label="Close" onClick={() => setD(null)} className="rounded p-1 hover:bg-white/10"><X className="h-4 w-4" /></button>
        </div>
        <div className="grid gap-2 rounded-xl border border-violet-400/25 bg-white/5 p-3 text-sm sm:grid-cols-2">
          <div>
            <div className="text-[11px] uppercase tracking-wide text-violet-200/60">Your business</div>
            {d.assigned.length ? d.assigned.map((b) => (
              <div key={b.id} className="mt-1 flex items-start gap-1.5"><Building2 className="mt-0.5 h-4 w-4 shrink-0 text-purple-300" /><div><div className="font-semibold leading-tight">{b.name}</div><div className="text-xs text-violet-200/70">{b.label}</div></div></div>
            )) : <div className="text-violet-200/70">Not chosen yet</div>}
          </div>
          {d.detected_label && (
            <div>
              <div className="text-[11px] uppercase tracking-wide text-violet-200/60">You tried</div>
              <div className="font-semibold text-amber-200">{d.detected_label}{d.platform ? ` · ${PLATFORM[d.platform] ?? d.platform}` : ""}</div>
            </div>
          )}
        </div>
        {d.kind !== "no_business" && d.kind !== "suspended" && (
          <p className={`mt-3 rounded-lg px-3 py-2 text-xs ${d.restricted ? "bg-red-500/15 text-red-300" : "bg-amber-400/10 text-amber-200"}`}>
            {content
              ? d.frozen
                ? "The Content tab opens again when the Super Admin gives permission."
                : `Make posts only for your own business. ${left === 1 ? "After the next wrong request" : `After ${left} more wrong requests`} the Content tab is frozen until the Super Admin gives permission.`
              : d.restricted
              ? `After ${d.strike_limit} attempts this part of your account is switched off until the Super Admin reviews it.`
              : `Attempt ${d.strikes} of ${d.strike_limit}. ${left === 0 ? "" : `After ${left} more, this part of your account is switched off until the Super Admin reviews it.`}`}
          </p>
        )}
        {sent ? (
          <p className="mt-4 flex items-start gap-2 rounded-xl border border-emerald-400/30 bg-emerald-400/10 px-3 py-2 text-sm text-emerald-300">
            <CircleCheck className="mt-0.5 h-4 w-4 shrink-0" /> {sent}
          </p>
        ) : d.can_request && (
          <div className="mt-4 space-y-3">
            {kind !== "unrestrict" && (
              <div className="grid gap-3 sm:grid-cols-2">
                <div className="block text-xs text-violet-200/80">Business type you need
                  <div className="mt-1"><BusinessTypeField type={type} own={own} types={d.types} onChange={(t, o) => { setType(t); setOwn(o); }} /></div>
                </div>
                <label className="block text-xs text-violet-200/80">Business name <span className="text-violet-200/50">(optional)</span>
                  <input value={name} onChange={(e) => setName(e.target.value)} maxLength={80} placeholder="Name of that business" className="sf-input mt-1 h-10 w-full" />
                </label>
              </div>
            )}
            <label className="block text-xs text-violet-200/80">Why do you need it?
              <textarea value={reason} onChange={(e) => setReason(e.target.value)} maxLength={1000} rows={3}
                placeholder={kind === "unrestrict" ? "It was a mistake, I only post for our business." : "We also run this business and want to post for it."}
                className="sf-input mt-1 w-full py-2" />
            </label>
          </div>
        )}
        {err && <p role="alert" className="mt-3 rounded-lg bg-red-500/15 px-3 py-2 text-sm text-red-300">{err}</p>}
        <div className="mt-5 flex justify-end gap-2">
          <button type="button" onClick={() => setD(null)} className="rounded-xl border border-violet-400/40 px-4 py-2 text-sm hover:bg-white/10">{sent || !d.can_request ? "OK" : "Cancel"}</button>
          {!sent && d.can_request && (
            <button type="button" onClick={send} disabled={busy || (kind !== "unrestrict" && !typeOk(type, own))} className="sf-btn px-5 py-2 text-sm">{busy ? "Sending…" : kind === "unrestrict" ? "Ask to switch it on" : "Ask Super Admin"}</button>
          )}
        </div>
      </div>
    </div>,
    document.body,
  );
}
