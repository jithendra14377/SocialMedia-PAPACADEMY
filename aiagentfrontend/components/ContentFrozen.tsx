"use client";
// Shown instead of the Content tab after the third request that did not fit the user's business.
import { useEffect, useState } from "react";
import { Snowflake } from "lucide-react";
import { api } from "@/lib/api";

export type MyBusiness = {
  managed: boolean; content_frozen?: boolean; content_strikes?: number; content_limit?: number;
  active?: { id: number; name: string; label: string }[]; requests?: { id: number; kind: string; status: string }[];
};

export function useMyBusiness() {
  const [mine, setMine] = useState<MyBusiness | null>(null);
  const load = () => api<MyBusiness>("/my-business").then(setMine).catch(() => {});
  useEffect(() => {
    load();
    const t = setInterval(load, 20000);
    return () => clearInterval(t);
  }, []);
  return { mine, reload: load };
}

export function ContentFrozen({ mine, onAsked }: { mine: MyBusiness; onAsked: () => void }) {
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState("");
  const [err, setErr] = useState("");
  const waiting = !!note || mine.requests?.some((r) => r.kind === "unrestrict" && r.status === "pending");

  async function ask() {
    setBusy(true); setErr("");
    try {
      await api("/business-requests", { method: "POST", body: JSON.stringify({ kind: "unrestrict", business_type: "other", business_name: "", platform: null, reason, excerpt: "" }) });
      setNote("sent"); onAsked();
    } catch (e) { setErr((e as Error).message); }
    finally { setBusy(false); }
  }

  return (
    <section className="sf-panel mx-auto mt-6 max-w-xl p-8 text-center">
      <Snowflake className="mx-auto h-14 w-14 text-cyan-300" />
      <h1 className="mt-3 text-2xl font-bold">Your Content tab is temporarily frozen</h1>
      <p className="mt-2 text-sm text-violet-100/90">
        You kept asking for posts that do not fit your business{mine.active?.length ? <> (<b>{mine.active.map((b) => `${b.name}, ${b.label}`).join("; ")}</b>)</> : null}.
        You must get permission from the Super Admin before you can make posts again.
      </p>
      {waiting ? (
        <p className="mt-5 rounded-xl border border-emerald-400/30 bg-emerald-400/10 px-4 py-3 text-sm text-emerald-300">
          Your request is with the Super Admin. This page opens by itself when it is approved, and you get a notification.
        </p>
      ) : (
        <div className="mt-5 text-left">
          <label className="block text-xs text-violet-200/80">Message to the Super Admin
            <textarea value={reason} onChange={(e) => setReason(e.target.value)} rows={3} maxLength={1000} placeholder="It was a mistake. I will only make posts for our business." className="sf-input mt-1 w-full py-2" />
          </label>
          {err && <p role="alert" className="mt-2 text-sm text-red-300">{err}</p>}
          <button type="button" onClick={ask} disabled={busy || reason.trim().length < 3} className="sf-btn mt-3 w-full py-2.5 text-sm">{busy ? "Sending…" : "Ask the Super Admin for permission"}</button>
        </div>
      )}
    </section>
  );
}
