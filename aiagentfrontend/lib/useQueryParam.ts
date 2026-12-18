"use client";
// Reads one ?name=value from the address bar. On the server (first render) it is null,
// then React fills it in on the browser without an extra effect.
import { useSyncExternalStore } from "react";
 
function subscribe(onChange: () => void) {
  window.addEventListener("popstate", onChange);
  return () => window.removeEventListener("popstate", onChange);
}
 
export function useQueryParam(name: string): string | null {
  return useSyncExternalStore(
    subscribe,
    () => new URLSearchParams(window.location.search).get(name),
    () => null,
  );
}
 