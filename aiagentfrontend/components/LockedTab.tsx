"use client";
// Shown instead of an Admin Portal tab that the Super Admin has not turned on for this client admin.
import { useState } from "react";
import { Clock, Lock, Send } from "lucide-react";
import { api } from "@/lib/api";
 
export type AccessTab = { key: string; label: string; open: boolean; requested_at: string | null; valid_until: string | null };
 
export function LockedTab({ tab, onRequested }: { tab: AccessTab; onRequested: () => void }) {
  const [message, setMessage] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
 
  async function request() {
    setError("");
    setLoading(true);
    try {
      await api("/admin/request-access", { method: "POST", body: JSON.stringify({ tabs: [tab.key], message }) });
      onRequested();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setLoading(false);
    }
  }
 
  return (
    <div className="grid min-h-full place-items-center p-6">
      <div className="sf-panel w-full max-w-lg p-8 text-center">
        <div className="mx-auto mb-4 grid h-16 w-16 place-items-center rounded-2xl bg-amber-400/15 text-amber-300"><Lock className="h-8 w-8" /></div>
        <h1 className="text-2xl font-bold">{tab.label} is locked</h1>
        <p className="mt-2 text-violet-200/80">
          You have to pay when you want to use this tab. Ask the Super Admin to turn it on for your account.
        </p>
        {tab.requested_at ? (
          <p className="mx-auto mt-6 flex w-fit items-center gap-2 rounded-xl bg-sky-500/15 px-4 py-2.5 text-sm text-sky-300">
            <Clock className="h-4 w-4" /> Requested on {new Date(tab.requested_at).toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short" })}. Waiting for the Super Admin.
          </p>
        ) : (
          <div className="mt-6 space-y-3 text-left">
            <textarea value={message} onChange={(e) => setMessage(e.target.value)} rows={3} maxLength={1000}
              placeholder="Message to the Super Admin (optional)" className="sf-input w-full" />
            {error && <p role="alert" className="rounded-lg bg-red-500/15 px-3 py-2 text-sm text-red-300">{error}</p>}
            <button type="button" onClick={request} disabled={loading} className="sf-btn mx-auto flex items-center gap-2 px-5 py-2.5 text-sm">
              <Send className="h-4 w-4" /> {loading ? "Sending…" : "Request access"}
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
 