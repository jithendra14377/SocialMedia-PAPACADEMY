"use client";
// Business type list. When "Other" is picked a second box asks for the real business type, and that box must be filled.
import { BUSINESS_TYPES } from "@/lib/business";

/** True when the choice can be saved: "Other" needs the real business type in words. */
export const typeOk = (type: string, own: string) => type !== "other" || (own.trim().length >= 2 && !/^(others?|none|nothing|n\/?a|business)$/i.test(own.trim()));
export const TYPE_ERROR = "you picked Other. Type the real business type, for example Jewellery repair.";

export function BusinessTypeField({ type, own, onChange, label = "Business type", types = BUSINESS_TYPES }: {
  type: string; own: string; onChange: (type: string, own: string) => void; label?: string; types?: { key: string; label: string }[];
}) {
  const bad = !typeOk(type, own);
  return (
    <div className="min-w-0 space-y-1.5">
      <select aria-label={label} value={type} onChange={(e) => onChange(e.target.value, own)} className="sf-input h-10 w-full">
        {types.map((t) => <option key={t.key} value={t.key}>{t.label}</option>)}
      </select>
      {type === "other" && (
        <>
          <input aria-label="Real business type" aria-required aria-invalid={bad} value={own} maxLength={60} placeholder="Real business type *"
            onChange={(e) => onChange(type, e.target.value)} className={`sf-input h-10 w-full ${bad ? "!border-amber-400" : ""}`} />
          {bad && <p className="text-[11px] text-amber-300">Required. Example: Jewellery repair</p>}
        </>
      )}
    </div>
  );
}
