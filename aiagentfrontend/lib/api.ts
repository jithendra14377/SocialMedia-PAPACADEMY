export const WS_BASE = process.env.NEXT_PUBLIC_WS_URL ?? "ws://localhost:8000";

// The backend blocks an action for another business (set by the Super Admin) with this detail.
// The user portal shows the "Ask permission from the Super Admin" popup for it (components/BusinessPermission.tsx).
export type BusinessBlock = {
  code: "business_blocked"; kind: string; request_kind: string; message: string;
  assigned: { id: number; name: string; type: string; label: string }[];
  detected_type: string | null; detected_label: string | null; platform: string | null;
  strikes: number; strike_limit: number; restricted: boolean; frozen?: boolean; can_request: boolean; excerpt: string;
  types: { key: string; label: string }[];
};
export const BUSINESS_EVENT = "sf-business-block";

export function showBusinessBlock(detail: BusinessBlock) {
  if (typeof window !== "undefined") window.dispatchEvent(new CustomEvent(BUSINESS_EVENT, { detail }));
}

export async function api<T = unknown>(path: string, init: RequestInit = {}): Promise<T> {
  const isForm = typeof FormData !== "undefined" && init.body instanceof FormData;
  const res = await fetch(`/api${path}`, {
    credentials: "include",
    ...init,
    // For file uploads the browser must set its own Content-Type
    headers: isForm ? init.headers : { "Content-Type": "application/json", ...init.headers },
  });
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    const d = body.detail;
    if (d && typeof d === "object" && d.code === "business_blocked") {
      showBusinessBlock(d as BusinessBlock);
      throw Object.assign(new Error(String(d.message ?? "This needs the Super Admin's permission.")), { status: res.status, business: d });
    }
    const message = typeof d === "string" ? d : "Request failed";
    throw Object.assign(new Error(message), { status: res.status });
  }
  return res.json() as Promise<T>;
}
