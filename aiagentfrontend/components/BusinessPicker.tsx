"use client";
import { useEffect, useState } from "react";
import { Building2 } from "lucide-react";
import { api } from "@/lib/api";
 
type Biz = { id: number; name: string; category: string; accounts: number };
 
/** Content page: which business is this post for? Shown only when the user has 2 or more businesses.
 *  value: "auto" (the agent decides), "all", or a business id as text. */
export function BusinessPicker({ value, onChange, className, optionClass }: {
  value: string; onChange: (v: string) => void; className: string; optionClass: string;
}) {
  const [list, setList] = useState<Biz[]>([]);
  useEffect(() => {
    api<{ brands: Biz[] }>("/brands").then((r) => setList(r.brands ?? [])).catch(() => setList([]));
  }, []);
  if (list.length < 2) return null;
  return (
    <div className="mb-3">
      <label className="mb-1 flex items-center gap-1.5 text-xs text-violet-200/80">
        <Building2 className="h-3.5 w-3.5" /> Business (which accounts get this post)
      </label>
      <select value={value} onChange={(e) => onChange(e.target.value)} className={className}>
        <option value="auto" className={optionClass}>Auto detect from my idea (recommended)</option>
        {list.map((b) => (
          <option key={b.id} value={String(b.id)} className={optionClass}>
            {b.name}{b.accounts ? ` · ${b.accounts} account${b.accounts === 1 ? "" : "s"}` : " · no accounts yet"}
          </option>
        ))}
        <option value="all" className={optionClass}>All my businesses</option>
      </select>
    </div>
  );
}
 