"use client";
// "Switch to User Portal" / "Switch to Admin Portal": the same email can have a user account and an admin account.
// Moving between them asks for the password of the account you move to.
import { useState } from "react";
import { ArrowLeftRight, Lock, X } from "lucide-react";
import { api } from "@/lib/api";
 
export function SwitchPortalButton({ to, className = "" }: { to: "user" | "admin"; className?: string }) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <button type="button" onClick={() => setOpen(true)} className={className}>
        <ArrowLeftRight className="h-4 w-4" /> Switch to {to === "user" ? "User" : "Admin"} Portal
      </button>
      {open && <SwitchModal to={to} onClose={() => setOpen(false)} />}
    </>
  );
}
 
function SwitchModal({ to, onClose }: { to: "user" | "admin"; onClose: () => void }) {
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
 
  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    if (!password) return setError("Enter your password.");
    setLoading(true);
    try {
      const r = await api<{ home: string }>("/auth/switch", { method: "POST", body: JSON.stringify({ to, password }) });
      window.location.href = r.home; // full reload so every screen reads the new account
    } catch (err) {
      setError((err as Error).message);
      setLoading(false);
    }
  }
 
  return (
    <div className="fixed inset-0 z-50 grid place-items-center bg-black/40 p-4" onMouseDown={onClose}>
      <form onSubmit={submit} onMouseDown={(e) => e.stopPropagation()} className="sf-panel w-full max-w-sm p-5 text-left">
        <div className="mb-3 flex items-center justify-between">
          <h3 className="text-lg font-semibold">Switch to {to === "user" ? "User" : "Admin"} Portal</h3>
          <button type="button" aria-label="Close" onClick={onClose} className="rounded-lg p-1 hover:bg-white/10"><X className="h-5 w-5" /></button>
        </div>
        <p className="mb-4 text-sm text-slate-300">Enter the password of your {to === "user" ? "user" : "admin"} account to continue.</p>
        <div className="relative">
          <Lock className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
          <input type="password" autoFocus value={password} onChange={(e) => setPassword(e.target.value)} placeholder="Password"
            autoComplete="current-password" className="sf-input h-11 w-full pl-9" />
        </div>
        {error && <p role="alert" className="mt-3 rounded-lg bg-red-500/15 px-3 py-2 text-sm text-red-300">{error}</p>}
        <div className="mt-4 flex justify-end gap-2">
          <button type="button" onClick={onClose} className="sf-btn-ghost px-4 py-2 text-sm">Cancel</button>
          <button type="submit" disabled={loading} className="sf-btn px-4 py-2 text-sm">{loading ? "Switching…" : "Switch"}</button>
        </div>
      </form>
    </div>
  );
}
 