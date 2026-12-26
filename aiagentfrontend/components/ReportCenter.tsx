"use client";
// Daily Excel reports for the Admin and the Super Admin: pick the day and the filters, look at the posts, download.
import { useEffect, useState } from "react";
import { Download, FileSpreadsheet, Users } from "lucide-react";
import { Badge, Empty, ErrorNote, Loading, Panel, num, useApi } from "@/components/admin/kit";

type Filters = {
  businesses: { id: number; admin_id: number; name: string; type: string }[]; users: { id: number; name: string; admin_id: number | null; business_id: number | null }[];
  admins: { id: number; name: string }[]; types: { key: string; label: string }[]; platforms: { key: string; label: string }[]; today: string;
};
type Row = {
  id: number; code: string; admin_id: number | null; admin: string | null; user_id: number; user: string; business: string | null; type: string; platforms: string;
  superadmin_id: number | null; created: string; posted: string; links: string; advice: string; title: string; publishing: string; approval: string; reason: string; created_at: string; submitted_at: string | null; posted_at: string | null; latest: string; latest_at: string;
};
type Res = { day: string; to: string; total: number; file: string; rows: Row[]; counts: Record<string, number> };
const time = (iso: string | null) => (iso ? new Date(iso).toLocaleString("en-GB", { timeZone: "Asia/Kolkata", hour12: false }).replace(",", "").replaceAll("/", "-") : "");
const before = (iso: string, n: number) => { const d = new Date(`${iso}T12:00`); d.setDate(d.getDate() - n); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`; };

export function ReportCenter() {
  const { data: f, error: badF } = useApi<Filters>("/admin/exports/filters");
  const [day, setDay] = useState("");
  const [to, setTo] = useState("");
  const [pick, setPick] = useState({ admin_id: "", business_type: "", business_id: "", user_id: "", platform: "" });
  useEffect(() => { if (f && !day) { const y = before(f.today, 1); setDay(y); setTo(y); } }, [f, day]);
  const qs = new URLSearchParams(Object.entries({ day, to, ...pick }).filter(([, v]) => v)).toString();
  const { data: d, error } = useApi<Res>(day ? `/admin/exports/posts?${qs}` : "/admin/exports/posts", 30000);
  if (!f) return badF ? <ErrorNote text={badF} /> : <Loading />;

  const biz = f.businesses.filter((b) => (!pick.admin_id || b.admin_id === Number(pick.admin_id)) && (!pick.business_type || b.type === pick.business_type));
  const people = f.users.filter((u) => (!pick.admin_id || u.admin_id === Number(pick.admin_id)) && (!pick.business_id || u.business_id === Number(pick.business_id))
    && (!pick.business_type || biz.some((b) => b.id === u.business_id)));
  const set = (k: keyof typeof pick, v: string) => setPick((p) => {
    const n = { ...p, [k]: v };
    if (["admin_id", "business_type"].includes(k)) n.business_id = "";
    if (k !== "platform" && k !== "user_id") n.user_id = "";
    return n;
  });
  const range = (a: string, b: string) => { setDay(a); setTo(b); };
  const drop = (k: keyof typeof pick, all: string, list: { id: string | number; name: string }[]) => (
    <label className="block text-xs text-violet-200/80">{all}
      <select value={pick[k]} onChange={(e) => set(k, e.target.value)} className="sf-input mt-1 h-10 w-full"><option value="">All</option>{list.map((x) => <option key={x.id} value={x.id}>{x.name}</option>)}</select>
    </label>
  );
  const c = d?.counts ?? {};
  const y = before(f.today, 1);
  return (
    <Panel title="Daily Excel report" actions={<div className="flex flex-wrap gap-2">
      <a href="/api/admin/exports/users.xlsx" className="sf-btn-ghost inline-flex h-10 items-center gap-2 px-3 text-sm"><Users className="h-4 w-4" /> Users Excel</a>
      <a href={`/api/admin/exports/posts.xlsx?${qs}`} className="sf-btn inline-flex h-10 items-center gap-2 px-4 text-sm"><Download className="h-4 w-4" /> Download Excel</a></div>}>
      <p className="mb-3 text-sm text-violet-200/70">A day is 00:00:00 to 23:59:59 in India time. Every post that was made, sent, approved, rejected, posted or deleted is one row, on this page and in the first sheet of the Excel. Yesterday&apos;s report is ready every morning.</p>
      <div className="mb-3 flex flex-wrap gap-2 text-sm">
        {([["Yesterday", y, y], ["Today so far", f.today, f.today], ["Last 7 days", before(f.today, 7), y], ["Last 30 days", before(f.today, 30), y]] as const).map(([l, a, b]) => (
          <button key={l} type="button" aria-pressed={day === a && to === b} onClick={() => range(a, b)} className={`rounded-lg px-3 py-1.5 ${day === a && to === b ? "sf-nav-active text-white" : "sf-btn-ghost"}`}>{l}</button>
        ))}
      </div>
      <div className="grid gap-3 sm:grid-cols-3 xl:grid-cols-7">
        <label className="block text-xs text-violet-200/80">From<input type="date" value={day} max={f.today} onChange={(e) => { if (e.target.value) range(e.target.value, e.target.value > to ? e.target.value : to); }} className="sf-input mt-1 h-10 w-full" /></label>
        <label className="block text-xs text-violet-200/80">To<input type="date" value={to} min={day} max={f.today} onChange={(e) => { if (e.target.value) setTo(e.target.value); }} className="sf-input mt-1 h-10 w-full" /></label>
        {f.admins.length > 0 && drop("admin_id", "Admin", f.admins)}
        {drop("business_type", "Business type", f.types.map((t) => ({ id: t.key, name: t.label })))}
        {drop("business_id", "Business name", biz)}
        {drop("user_id", "User", people)}
        {drop("platform", "Platform", f.platforms.map((p) => ({ id: p.key, name: p.label })))}
      </div>
      <ErrorNote text={error} />
      {!d ? !error && <Loading /> : (
        <>
          <div className="my-3 flex flex-wrap gap-2 text-sm">
            {([["Rows", d.total], ["Posted", c.published], ["Posted, some failed", c.partly], ["Failed", c.failed], ["Sent for approval", c.submitted], ["Approved", c.approved], ["Rejected", c.rejected], ["Deleted", c.deleted]] as [string, number][]).map(([l, n]) => (
              <span key={l} className="rounded-xl border border-violet-400/25 bg-white/5 px-3 py-1.5">{l}: <b>{num(n ?? 0)}</b></span>
            ))}
          </div>
          {!d.rows.length ? <Empty text="No posts for this day and these filters." /> : (
            <div className="max-h-[520px] overflow-auto rounded-xl border border-violet-400/25">
              <table className="sf-table w-full text-sm">
                <thead><tr className="text-left">{["Post ID", "Super Admin ID", ...(f.admins.length ? ["Admin"] : []), "User", "Business", "What was created", "Approval", "Posted?", "Platforms and time", "Failure reason", "Latest action"].map((h) => <th key={h} className="whitespace-nowrap px-3 py-2">{h}</th>)}</tr></thead>
                <tbody>{d.rows.map((r) => (
                  <tr key={r.id}>
                    <td className="whitespace-nowrap px-3 py-2 font-semibold">{r.code}</td>
                    <td className="px-3 py-2">{r.superadmin_id ?? "none"}</td>
                    {f.admins.length > 0 && <td className="px-3 py-2">{r.admin ?? "No admin"}<div className="text-xs text-violet-200/60">ID {r.admin_id ?? "none"}</div></td>}
                    <td className="px-3 py-2">{r.user}<div className="text-xs text-violet-200/60">ID {r.user_id}</div></td>
                    <td className="px-3 py-2">{r.business ?? ""}<div className="text-xs text-violet-200/60">{r.type}</div></td>
                    <td className="min-w-56 max-w-72 px-3 py-2"><b>{r.created}</b><div className="text-xs text-violet-200/80">{r.title}</div><div className="text-xs text-violet-200/60">{time(r.created_at)}</div></td>
                    <td className="px-3 py-2"><Badge tone={/reject/i.test(r.approval) ? "red" : /approved/i.test(r.approval) ? "green" : "amber"}>{r.approval}</Badge></td>
                    <td className="whitespace-nowrap px-3 py-2"><Badge tone={/^(failed|not made|no, deleted)/i.test(r.posted) ? "red" : /^yes/i.test(r.posted) ? "green" : "amber"}>{r.posted}</Badge></td>
                    <td className="px-3 py-2">{r.platforms}{r.posted_at && <div className="whitespace-nowrap text-xs text-violet-200/60">{time(r.posted_at)}</div>}{r.links && <div className="max-w-56 break-all text-xs text-violet-200/60">{r.links}</div>}</td>
                    <td className="min-w-56 max-w-80 px-3 py-2">{r.reason ? <><span className="text-red-300">{r.reason}</span>{r.advice && <div className="text-xs text-violet-200/80">{r.advice}</div>}</> : <span className="text-violet-200/50">None</span>}</td>
                    <td className="whitespace-nowrap px-3 py-2">{r.latest}<div className="text-xs text-violet-200/60">{time(r.latest_at)}</div></td>
                  </tr>))}</tbody>
              </table>
            </div>
          )}
          <p className="mt-2 flex items-center gap-2 text-xs text-violet-200/70"><FileSpreadsheet className="h-4 w-4" /> File name: {d.file}{d.total > d.rows.length ? `. The table shows the newest ${d.rows.length}; the Excel has all ${d.total}.` : ""}</p>
        </>
      )}
    </Panel>
  );
}
