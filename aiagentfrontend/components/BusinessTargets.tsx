"use client";
import { useCallback, useEffect, useState } from "react";
import { Building2, CircleAlert } from "lucide-react";
import { BrandLogo } from "@/components/BrandLogo";
import { api } from "@/lib/api";
 
type Biz = { id: number; name: string; category: string; is_default: boolean };
type Acc = { id: number; platform: string; account_name: string; mode: string; brand_id: number | null; brand_name: string | null };
type Targets = {
  brands: Biz[]; chosen: Biz[]; accounts: Acc[]; needs_choice: boolean; source: string; reason: string; unassigned: Acc[];
};
 
const SOURCE: Record<string, string> = { auto: "detected by the agent", user: "chosen by the user", admin: "chosen by the admin" };
 
/** Approval Workflows: which business and which accounts a post goes to. The admin can change it before approving. */
export function BusinessTargets({ jobId, canEdit, onReady }: {
  jobId: number; canEdit: boolean; onReady?: (ok: boolean) => void;
}) {
  const [t, setT] = useState<Targets | null>(null);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
 
  const load = useCallback(() => {
    setErr("");
    api<Targets>(`/jobs/${jobId}/targets`).then(setT).catch((e) => setErr((e as Error).message));
  }, [jobId]);
  useEffect(() => { setT(null); load(); }, [load]);
  useEffect(() => { if (t) onReady?.(!t.needs_choice); }, [t, onReady]);
 
  async function toggle(id: number) {
    if (!t) return;
    const now = t.chosen.map((b) => b.id);
    const next = now.includes(id) ? now.filter((x) => x !== id) : [...now, id];
    setBusy(true); setErr("");
    try {
      setT(await api<Targets>(`/jobs/${jobId}/brands`, { method: "PUT", body: JSON.stringify({ brand_ids: next }) }));
    } catch (e) { setErr((e as Error).message); }
    finally { setBusy(false); }
  }
 
  if (!t) return <p className="text-xs text-violet-200/60">{err || "Checking which accounts get this post…"}</p>;
  const multi = t.brands.length > 1;
 
  return (
    <div className="rounded-xl border border-violet-400/30 bg-white/5 p-3 text-sm">
      <div className="mb-1 flex items-center gap-2 font-semibold">
        <Building2 className="h-4 w-4 text-purple-300" />
        {multi ? "Business and accounts that get this post" : "Accounts that get this post"}
      </div>
 
      {multi && (
        <>
          <div className="mb-1 flex flex-wrap gap-1.5">
            {t.brands.map((b) => {
              const on = t.chosen.some((c) => c.id === b.id);
              return (
                <button key={b.id} type="button" disabled={!canEdit || busy} onClick={() => toggle(b.id)}
                  className={`rounded-full border px-3 py-1 text-xs transition ${on ? "border-emerald-400 bg-emerald-500/20 text-emerald-100" : "border-violet-400/40 text-violet-200/80 hover:bg-white/10"} ${!canEdit ? "cursor-default" : ""}`}>
                  {on ? "✓ " : ""}{b.name}
                </button>
              );
            })}
          </div>
          {t.chosen.length > 0 && t.reason && (
            <p className="text-[11px] text-violet-200/60">{SOURCE[t.source] ?? t.source}: {t.reason}</p>
          )}
          {canEdit && <p className="text-[11px] text-violet-200/60">Tap a business to add or remove it.</p>}
        </>
      )}
 
      {t.needs_choice ? (
        <p className="mt-2 flex items-start gap-2 rounded-lg bg-amber-400/10 px-3 py-2 text-xs text-amber-200">
          <CircleAlert className="mt-0.5 h-4 w-4 shrink-0" />
          The agent could not tell which business this post is for. {canEdit ? "Pick one or more above, then approve." : "The admin will choose."}
        </p>
      ) : t.accounts.length === 0 ? (
        <p className="mt-2 text-xs text-amber-200">No connected accounts{multi ? " for this business" : ""}. Nothing will be posted until the user connects one in Integrations.</p>
      ) : (
        <div className="mt-2 flex flex-wrap gap-1.5">
          {t.accounts.map((a) => (
            <span key={a.id} className="flex items-center gap-1.5 rounded-lg border border-violet-400/25 bg-black/20 px-2 py-1 text-xs">
              <BrandLogo brand={a.platform} size={16} /> {a.account_name}{a.mode === "test" ? " (test)" : ""}
            </span>
          ))}
        </div>
      )}
      {multi && t.unassigned.length > 0 && (
        <p className="mt-2 text-[11px] text-violet-200/60">
          Not linked to any business (gets no posts): {t.unassigned.map((a) => a.account_name).join(", ")}
        </p>
      )}
      {err && <p className="mt-2 text-xs text-red-300">{err}</p>}
    </div>
  );
}
 