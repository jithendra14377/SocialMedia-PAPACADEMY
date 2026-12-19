"use client";
// Light / dark switch shown beside the notification bell in every portal. Slide it to change the theme.
// The choice is saved in this browser (lib/theme.ts) and applied before the page paints (app/layout.tsx).
import { useSyncExternalStore } from "react";
import { Moon, Sun } from "lucide-react";
import { applyTheme } from "@/lib/theme";

function subscribe(onChange: () => void) {
  const watch = new MutationObserver(onChange);
  watch.observe(document.documentElement, { attributes: true, attributeFilter: ["class", "data-theme"] });
  return () => watch.disconnect();
}
const isDarkNow = () => document.documentElement.classList.contains("dark");

export function ThemeToggle() {
  const dark = useSyncExternalStore(subscribe, isDarkNow, () => false);
  const label = dark ? "Switch to light mode" : "Switch to dark mode";
  return (
    <button type="button" role="switch" aria-checked={dark} aria-label={label} title={label}
      onClick={() => applyTheme(dark ? "light" : "dark")}
      className="relative flex h-10 w-[74px] shrink-0 items-center rounded-full border border-violet-400/40 bg-white/5 px-1 hover:bg-white/10">
      <Sun className={`absolute left-2.5 h-4 w-4 transition ${dark ? "text-white/40" : "text-amber-300"}`} />
      <Moon className={`absolute right-2.5 h-4 w-4 transition ${dark ? "text-cyan-200" : "text-white/40"}`} />
      <span className={`relative z-10 grid h-8 w-8 place-items-center rounded-full bg-white shadow transition-transform duration-200 ${dark ? "translate-x-[32px]" : "translate-x-0"}`}>
        {dark ? <Moon className="h-4 w-4 text-[#0b1a33]" /> : <Sun className="h-4 w-4 text-amber-500" />}
      </span>
    </button>
  );
}
