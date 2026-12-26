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

/** Who is signed in. Only a real "not signed in" answer calls out(); while the server is away it keeps asking. Returns a function that stops it. */
export function whoAmI<T>(found: (me: T) => void, out: () => void): () => void {
  let on = true;
  const ask = () => {
    api<T>("/auth/me").then((me) => { if (on) found(me); }).catch((e: { status?: number }) => {
      if (!on) return;
      if (e.status === 401 || e.status === 403) out();
      else setTimeout(ask, 3000);
    });
  };
  ask();
  return () => { on = false; };
}

export async function api<T = unknown>(path: string, init: RequestInit = {}): Promise<T> {
  const isForm = typeof FormData !== "undefined" && init.body instanceof FormData;
  const call = () => fetch(`/api${path}`, {
    credentials: "include",
    ...init,
    // For file uploads the browser must set its own Content-Type
    headers: isForm ? init.headers : { "Content-Type": "application/json", ...init.headers },
  });
  // Reading can be repeated without harm: a short break of the line, or a backend that is just starting, is not shown as an error
  const reading = !init.method || init.method === "GET";
  let res: Response | null = null;
  for (let n = 0; !res; n++) {
    try {
      const r = await call();
      if (!reading || n >= 2 || ![500, 502, 503, 504].includes(r.status)) res = r;
    } catch (e) {
      if (!reading || n >= 2) throw Object.assign(new Error("The server cannot be reached. Check your internet line and try again."), { status: 0, cause: e });
    }
    if (!res) await new Promise((done) => setTimeout(done, 500 * (n + 1)));
  }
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
