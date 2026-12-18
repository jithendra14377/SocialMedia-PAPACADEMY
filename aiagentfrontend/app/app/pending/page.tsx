// "use client";
// import Link from "next/link";
// import { useCallback, useEffect, useState } from "react";
// import { CircleCheck, CircleX, ClipboardList, Clock } from "lucide-react";
// import { BrandTile } from "@/components/BrandTile";
// import { api } from "@/lib/api";
// import { timeAgo } from "@/lib/format";

// type Brand = "instagram" | "facebook" | "youtube" | "linkedin" | "x" | "tiktok";
// type Post = { platform: string; status: string; error: string | null };
// type Item = {
//   id: number; post_code: string; title: string; status: string; submitted_at: string; approved_at: string | null;
//   rejection_reason: string | null; admin_note: string | null; platforms: Post[];
// };
// type Res = { mode: string; connected: number; items: Item[] };

// const ALL: Brand[] = ["instagram", "facebook", "youtube", "linkedin", "x", "tiktok"];
// const NAME: Record<Brand, string> = { instagram: "Instagram", facebook: "Facebook", youtube: "YouTube", linkedin: "LinkedIn", x: "X (Twitter)", tiktok: "TikTok" };
// const APPROVED = ["approved", "publishing", "published", "partly_failed"];

// function Step({ tone, title, time, children }: { tone: "done" | "wait" | "bad" | "warn"; title: React.ReactNode; time?: string | null; children?: React.ReactNode }) {
//   const icon = tone === "done" ? <CircleCheck className="h-5 w-5 text-emerald-400" />
//     : tone === "bad" ? <CircleX className="h-5 w-5 text-red-400" />
//     : tone === "warn" ? <span className="text-base leading-none">⚠️</span>
//     : <Clock className="h-5 w-5 animate-pulse text-amber-300" />;
//   return (
//     <li className="flex gap-3">
//       <span className="mt-0.5 shrink-0">{icon}</span>
//       <div className="min-w-0 flex-1">
//         <div className="text-sm font-medium">{title}</div>
//         {time && <div className="text-xs text-violet-200/60">{timeAgo(time)}</div>}
//         {children}
//       </div>
//     </li>
//   );
// }

// export default function PendingActions() {
//   const [res, setRes] = useState<Res | null>(null);
//   const [err, setErr] = useState("");
//   const [busy, setBusy] = useState<number | null>(null);

//   const load = useCallback(() => {
//     api<Res>("/pending-actions").then((r) => { setRes(r); setErr(""); }).catch((e) => setErr(e.message));
//   }, []);
//   useEffect(() => { load(); const t = setInterval(load, 8000); return () => clearInterval(t); }, [load]);

//   async function postNow(id: number) {
//     setBusy(id);
//     try { await api(`/jobs/${id}/publish`, { method: "POST" }); setTimeout(load, 1500); }
//     catch (e) { setErr((e as Error).message); }
//     finally { setBusy(null); }
//   }

//   if (!res) return <p className="p-6 text-sm text-violet-200/70">{err || "Loading…"}</p>;

//   return (
//     <div className="space-y-3 pb-4">
//       <div className="sf-panel flex items-center gap-3 px-5 py-3">
//         <ClipboardList className="h-9 w-9 text-purple-300" />
//         <div>
//           <h1 className="text-2xl font-bold leading-tight">Pending Actions</h1>
//           <p className="text-sm text-violet-200/70">Follow each Posting ID: sent for approval, the admin&apos;s decision, and posting by the AI agent.</p>
//         </div>
//       </div>

//       {res.mode === "dry_run" && (
//         <p className="rounded-xl border border-cyan-400/30 bg-cyan-400/10 px-4 py-2 text-sm text-cyan-100">
//           <b>Test mode:</b> accounts connected by typing a name are only simulated. Accounts connected with the platform&apos;s own sign-in are posted to for real.
//         </p>
//       )}
//       {err && <p className="rounded-xl bg-red-500/15 px-4 py-2 text-sm text-red-300">{err}</p>}

//       {res.items.length === 0 && (
//         <div className="sf-panel p-10 text-center text-sm text-violet-200/70">
//           Nothing here yet. When you send content for approval, you can follow it here.
//         </div>
//       )}

//       {res.items.map((it) => {
//         const approved = APPROVED.includes(it.status);
//         const by = Object.fromEntries(it.platforms.map((p) => [p.platform, p]));
//         const okCount = it.platforms.filter((p) => p.status === "posted" || p.status === "simulated").length;
//         return (
//           <section key={it.id} className="sf-panel p-4">
//             <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
//               <div>
//                 <div className="text-sm font-bold text-cyan-300">POST ID: {it.post_code}</div>
//                 <div className="text-base font-semibold">{it.title}</div>
//               </div>
//             </div>
//             <ol className="space-y-3">
//               <Step tone="done" title="Sent to Admin for approval" time={it.submitted_at} />

//               {it.status === "pending_approval" && <Step tone="wait" title="Waiting for Admin approval" />}
//               {it.status === "rejected" && (
//                 <Step tone="bad" title={<>POST ID: {it.post_code} was revoked by Admin</>}>
//                   {it.rejection_reason && <p className="mt-1 text-sm text-red-300">Reason: {it.rejection_reason}</p>}
//                   <p className="mt-1 text-xs text-violet-200/70">Fix it in Content (⋯ menu, then Edit), then choose Send for approval.</p>
//                 </Step>
//               )}
//               {approved && (
//                 <Step tone="done" title={<>POST ID: {it.post_code} is approved by Admin</>} time={it.approved_at}>
//                   {it.admin_note && <p className="mt-1 text-sm text-emerald-200">Message from Admin: {it.admin_note}</p>}
//                 </Step>
//               )}

//               {it.status === "publishing" && <Step tone="wait" title="The AI agent is posting it to your social media platforms…" />}
//               {it.status === "published" && (
//                 <Step tone="done" title={<>POST ID: {it.post_code} was posted to all your connected social media platforms ({okCount})</>}>
//                   <p className="mt-0.5 text-xs text-violet-200/60">Update from the AI agent{res.mode === "dry_run" ? " · test mode, simulated" : ""}</p>
//                 </Step>
//               )}
//               {it.status === "partly_failed" && (
//                 <Step tone="bad" title="Posting had problems">
//                   <p className="mt-0.5 text-xs text-violet-200/60">Update from the AI agent</p>
//                 </Step>
//               )}
//               {it.status === "approved" && (
//                 <Step tone="warn" title="Approved, but nothing was posted yet">
//                   <p className="mt-1 text-sm text-violet-200/80">
//                     {res.connected === 0
//                       ? <>No social media account is connected. <Link href="/app/integrations" className="text-cyan-300 underline">Go to Integrations</Link>, connect, then press Post now.</>
//                       : "Press Post now to let the agent post it."}
//                   </p>
//                 </Step>
//               )}
//             </ol>

//             {(it.status === "published" || it.status === "partly_failed" || it.status === "approved") && it.platforms.length > 0 && (
//               <div className="mt-3 flex flex-wrap gap-2">
//                 {ALL.map((p) => {
//                   const r = by[p];
//                   const state = !r || r.status === "skipped" ? "off" : r.status === "failed" ? "bad" : "ok";
//                   return (
//                     <span key={p} title={r?.error ?? undefined}
//                       className={`flex items-center gap-2 rounded-lg border px-2 py-1 text-xs ${
//                         state === "ok" ? "border-emerald-400/40 bg-emerald-500/10" : state === "bad" ? "border-red-400/40 bg-red-500/10" : "border-violet-400/20 bg-white/5 opacity-60"}`}>
//                       <BrandTile brand={p} size={20} />
//                       {NAME[p]} · {state === "ok" ? (r.status === "simulated" ? "posted (test)" : r.error ? "posted (slideshow Short)" : "posted") : state === "bad" ? "failed" : r?.error && r.error !== "Not connected" ? "skipped" : "not connected"}
//                     </span>
//                   );
//                 })}
//               </div>
//             )}
//             {it.platforms.filter((p) => p.status === "failed" || (p.status === "skipped" && p.error && p.error !== "Not connected")).map((p) => (
//               <p key={p.platform} className={`mt-1 text-xs ${p.status === "failed" ? "text-red-300" : "text-violet-200/70"}`}>
//                 {NAME[p.platform as Brand] ?? p.platform}: {p.error}
//               </p>
//             ))}

//             {(it.status === "approved" || it.status === "partly_failed") && res.connected > 0 && (
//               <button type="button" onClick={() => postNow(it.id)} disabled={busy === it.id} className="sf-btn mt-3 px-5 py-2 text-sm">
//                 {busy === it.id ? "Posting…" : "Post now"}
//               </button>
//             )}
//           </section>
//         );
//       })}
//     </div>
//   );
// }

// // "use client";
// // /* eslint-disable @next/next/no-img-element */
// // import { useCallback, useEffect, useState } from "react";
// // import { Film, Image as ImageIcon, Search } from "lucide-react";
// // import { BrandLogo, type Brand } from "@/components/BrandLogo";
// // import { api } from "@/lib/api";
// // import { timeAgo } from "@/lib/format";
 
// // type Row = {
// //   id: number; post_code: string; title: string; status: string; owner_id: number; owner: string; owner_email: string;
// //   rejection_reason: string | null; admin_note: string | null; submitted_at: string; thumb: number | null; has_video: boolean;
// // };
// // type Res = { items: Row[]; counts: { pending: number; approved: number; revoked: number } };
// // type Job = {
// //   id: number; post_code?: string; seo_title: string | null; description: string | null; hashtags: string[];
// //   copy_by_platform: Record<string, string>; assets: { id: number; kind: "image" | "video" }[];
// // };
// // type Member = { id: number; name: string; email: string };
 
// // const TABS = [["pending", "Pending"], ["approved", "Approved"], ["revoked", "Revoked"], ["all", "All"]] as const;
// // const BRANDS: Brand[] = ["instagram", "facebook", "youtube", "linkedin", "x", "tiktok"];
// // const NAMES: Record<string, string> = { instagram: "Instagram", facebook: "Facebook", youtube: "YouTube", linkedin: "LinkedIn", x: "X (Twitter)", tiktok: "TikTok" };
// // const field = "h-10 rounded-lg border border-violet-400/40 bg-[#160c3a] px-3 text-sm text-white outline-none focus:border-cyan-300";
 
// // const label = (s: string) =>
// //   s === "pending_approval" ? ["Pending", "bg-amber-400/15 text-amber-300"]
// //   : s === "rejected" ? ["Revoked", "bg-red-400/15 text-red-300"]
// //   : ["Approved", "bg-emerald-400/15 text-emerald-300"];
 
// // export default function ApprovalWorkflows() {
// //   const [status, setStatus] = useState<string>("pending");
// //   const [uid, setUid] = useState("");
// //   const [df, setDf] = useState("");
// //   const [dt, setDt] = useState("");
// //   const [q, setQ] = useState("");
// //   const [res, setRes] = useState<Res>({ items: [], counts: { pending: 0, approved: 0, revoked: 0 } });
// //   const [members, setMembers] = useState<Member[]>([]);
// //   const [selId, setSelId] = useState<number | null>(null);
// //   const [job, setJob] = useState<Job | null>(null);
// //   const [decision, setDecision] = useState<"approve" | "revoke" | null>(null);
// //   const [note, setNote] = useState("");
// //   const [busy, setBusy] = useState(false);
// //   const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
 
// //   const load = useCallback(() => {
// //     const qs = new URLSearchParams({ status });
// //     if (uid) qs.set("user_id", uid);
// //     if (df) qs.set("date_from", df);
// //     if (dt) qs.set("date_to", dt);
// //     if (q.trim()) qs.set("q", q.trim());
// //     api<Res>(`/admin/approvals?${qs.toString()}`).then(setRes).catch((e) => setMsg({ ok: false, text: e.message }));
// //   }, [status, uid, df, dt, q]);
 
// //   useEffect(() => { const t = setTimeout(load, 250); return () => clearTimeout(t); }, [load]);
// //   useEffect(() => { const t = setInterval(load, 15000); return () => clearInterval(t); }, [load]);
// //   useEffect(() => { api<Member[]>("/team").then(setMembers).catch(() => {}); }, []);
// //   useEffect(() => {
// //     if (!selId) return;
// //     api<Job>(`/jobs/${selId}`).then(setJob).catch((e) => setMsg({ ok: false, text: e.message }));
// //   }, [selId]);
 
// //   const row = res.items.find((r) => r.id === selId) ?? null;
// //   const shown = job && job.id === selId ? job : null;
// //   const filtered = uid || df || dt || q;
 
// //   function pick(id: number) { setSelId(id); setDecision(null); setNote(""); setMsg(null); }
 
// //   async function submit() {
// //     if (!selId || !decision) return;
// //     setBusy(true); setMsg(null);
// //     try {
// //       const out = await api<{ post_code: string }>(`/jobs/${selId}/${decision === "approve" ? "approve" : "reject"}`,
// //         { method: "POST", body: JSON.stringify({ message: note.trim(), reason: note.trim() }) });
// //       setMsg({
// //         ok: true,
// //         text: decision === "approve"
// //           ? `${out.post_code} approved. The agent is now posting it to the user's connected accounts.${note.trim() ? " Your message was sent to the user." : ""}`
// //           : `${out.post_code} revoked. The user can see your reason in Pending Actions.`,
// //       });
// //       setSelId(null); setJob(null); setDecision(null); setNote("");
// //       load();
// //     } catch (e) {
// //       setMsg({ ok: false, text: (e as Error).message });
// //     } finally {
// //       setBusy(false);
// //     }
// //   }
 
// //   return (
// //     <div className="space-y-3 pb-4">
// //       <div className="sf-panel px-5 py-3">
// //         <h1 className="text-2xl font-bold leading-tight">Approval Workflows</h1>
// //         <p className="text-sm text-violet-200/70">Review the content your users send. Approve it to post it, or revoke it with a reason.</p>
// //       </div>
 
// //       <div className="sf-panel flex flex-wrap items-center gap-2 p-3">
// //         <div className="flex gap-1 rounded-xl border border-violet-400/25 bg-white/5 p-1 text-sm">
// //           {TABS.map(([k, l]) => (
// //             <button key={k} type="button" onClick={() => { setStatus(k); setSelId(null); setJob(null); }}
// //               className={`rounded-lg px-3 py-1.5 ${status === k ? "sf-nav-active text-white" : "text-violet-200/80 hover:bg-white/5"}`}>
// //               {l}{k !== "all" && <span className="ml-1.5 text-xs opacity-70">({res.counts[k as "pending" | "approved" | "revoked"]})</span>}
// //             </button>
// //           ))}
// //         </div>
// //         <select value={uid} onChange={(e) => setUid(e.target.value)} className={field} aria-label="Filter by user">
// //           <option value="">All users</option>
// //           {members.map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}
// //         </select>
// //         <label className="flex items-center gap-1.5 text-xs text-violet-200/80">From
// //           <input type="date" value={df} onChange={(e) => setDf(e.target.value)} className={field} />
// //         </label>
// //         <label className="flex items-center gap-1.5 text-xs text-violet-200/80">To
// //           <input type="date" value={dt} onChange={(e) => setDt(e.target.value)} className={field} />
// //         </label>
// //         <div className="relative min-w-[180px] flex-1">
// //           <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-violet-200/60" />
// //           <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search title or idea…" className={`${field} w-full pl-9`} />
// //         </div>
// //         {filtered && (
// //           <button type="button" onClick={() => { setUid(""); setDf(""); setDt(""); setQ(""); }}
// //             className="rounded-lg border border-violet-400/40 px-3 py-2 text-sm hover:bg-white/10">Clear filters</button>
// //         )}
// //       </div>
 
// //       {msg && <p className={`rounded-xl px-4 py-2 text-sm ${msg.ok ? "bg-emerald-500/15 text-emerald-300" : "bg-red-500/15 text-red-300"}`}>{msg.text}</p>}
 
// //       <div className="grid gap-3 lg:grid-cols-[minmax(300px,390px)_1fr]">
// //         <section className="sf-panel max-h-[70vh] space-y-2 overflow-y-auto p-3">
// //           {res.items.length === 0 && <p className="px-1 py-8 text-center text-sm text-violet-200/70">Nothing here{filtered ? " for these filters" : ""}.</p>}
// //           {res.items.map((r) => {
// //             const [l, cls] = label(r.status);
// //             return (
// //               <button key={r.id} type="button" onClick={() => pick(r.id)}
// //                 className={`flex w-full items-center gap-3 rounded-xl border p-2 text-left transition ${selId === r.id ? "border-fuchsia-400/80 bg-white/10" : "border-violet-400/25 bg-white/5 hover:border-violet-400/60"}`}>
// //                 <span className="grid h-14 w-14 shrink-0 place-items-center overflow-hidden rounded-lg bg-gradient-to-br from-purple-700/60 to-cyan-600/40">
// //                   {r.thumb ? <img src={`/api/assets/${r.thumb}/file`} alt="" className="h-full w-full object-cover" onError={(e) => { e.currentTarget.style.display = "none"; }} /> : <ImageIcon className="h-5 w-5" />}
// //                 </span>
// //                 <span className="min-w-0 flex-1">
// //                   <span className="block text-[11px] font-semibold text-cyan-300">{r.post_code}</span>
// //                   <span className="line-clamp-2 block text-sm font-semibold leading-tight">{r.title}</span>
// //                   <span className="mt-0.5 flex items-center gap-2 text-[11px] text-violet-200/60">
// //                     <span>{r.owner}</span><span>{timeAgo(r.submitted_at)}</span>{r.has_video && <Film className="h-3 w-3" />}
// //                   </span>
// //                 </span>
// //                 <span className={`shrink-0 rounded-full px-2 py-0.5 text-[10px] ${cls}`}>{l}</span>
// //               </button>
// //             );
// //           })}
// //         </section>
 
// //         <section className="sf-panel p-4">
// //           {!shown || !row ? (
// //             <p className="py-16 text-center text-sm text-violet-200/70">Select an item to review it.</p>
// //           ) : (
// //             <div className="space-y-4">
// //               <div>
// //                 <div className="text-sm font-semibold text-cyan-300">Posting ID: {row.post_code}</div>
// //                 <h2 className="text-xl font-bold">{shown.seo_title ?? row.title}</h2>
// //                 <p className="text-xs text-violet-200/70">From {row.owner} ({row.owner_email}) · sent {timeAgo(row.submitted_at)}</p>
// //               </div>
// //               {shown.assets.filter((a) => a.kind === "video").map((a) => {
// //                 const firstImage = shown.assets.find((x) => x.kind === "image");
// //                 return (
// //                   <video key={a.id} controls preload="metadata" playsInline
// //                     poster={firstImage ? `/api/assets/${firstImage.id}/file` : undefined}
// //                     src={`/api/assets/${a.id}/file#t=0.6`} className="max-h-[400px] w-full rounded-xl bg-black" />
// //                 );
// //               })}
// //               <div className="grid grid-cols-2 gap-2 md:grid-cols-3">
// //                 {shown.assets.filter((a) => a.kind === "image").map((a) => (
// //                   <img key={a.id} src={`/api/assets/${a.id}/file`} alt="" className="w-full rounded-xl" onError={(e) => { e.currentTarget.style.display = "none"; }} />
// //                 ))}
// //               </div>
// //               <p className="whitespace-pre-wrap text-sm">{shown.description}</p>
// //               <div className="flex flex-wrap gap-2">
// //                 {shown.hashtags.map((h) => <span key={h} className="rounded-full bg-purple-600/30 px-3 py-1 text-xs text-cyan-200">{h}</span>)}
// //               </div>
// //               <details className="rounded-lg border border-violet-400/20 bg-white/5 p-3">
// //                 <summary className="cursor-pointer text-sm font-semibold">Captions for each platform</summary>
// //                 {BRANDS.map((b) => (
// //                   <div key={b} className="mt-3 text-sm">
// //                     <div className="mb-1 flex items-center gap-2 font-semibold"><BrandLogo brand={b} size={20} />{NAMES[b]}</div>
// //                     <p className="whitespace-pre-wrap text-violet-100/90">{shown.copy_by_platform[b]}</p>
// //                   </div>
// //                 ))}
// //               </details>
 
// //               {row.status === "pending_approval" ? (
// //                 <div className="space-y-2 border-t border-violet-400/20 pt-3">
// //                   <div className="flex gap-2">
// //                     <button type="button" onClick={() => setDecision("approve")}
// //                       className={`flex-1 rounded-xl border py-2.5 text-sm font-semibold ${decision === "approve" ? "border-emerald-400 bg-emerald-500/25" : "border-violet-400/40 bg-white/5 hover:bg-white/10"}`}>
// //                       ✓ Approve
// //                     </button>
// //                     <button type="button" onClick={() => setDecision("revoke")}
// //                       className={`flex-1 rounded-xl border py-2.5 text-sm font-semibold ${decision === "revoke" ? "border-red-400 bg-red-500/25" : "border-violet-400/40 bg-white/5 hover:bg-white/10"}`}>
// //                       ✕ Revoke
// //                     </button>
// //                   </div>
// //                   <label htmlFor="admin-note" className="block pt-1 text-xs font-semibold text-violet-200/90">
// //                     {decision === "revoke"
// //                       ? <>Reason for revoking <span className="text-red-300">(required, the user will see it)</span></>
// //                       : <>Message to the user <span className="font-normal text-violet-200/60">(optional{decision === "approve" ? "" : ". Required if you revoke"})</span></>}
// //                   </label>
// //                   <textarea id="admin-note" value={note} onChange={(e) => setNote(e.target.value)} maxLength={500}
// //                     placeholder={decision === "revoke"
// //                       ? "Example: The logo is wrong. Please use the new logo and send it again."
// //                       : "Example: Looks great. Posting it now."}
// //                     className={`h-20 w-full resize-none rounded-lg border bg-white/5 p-3 text-sm outline-none focus:border-cyan-300 ${decision === "revoke" && note.trim().length < 3 ? "border-red-400/60" : "border-violet-400/40"}`} />
// //                   <div className="flex justify-between text-[11px] text-violet-200/60">
// //                     <span>{decision === "revoke" && note.trim().length < 3 ? "Type at least 3 characters." : ""}</span>
// //                     <span>{note.length}/500</span>
// //                   </div>
// //                   <button type="button" onClick={submit}
// //                     disabled={!decision || busy || (decision === "revoke" && note.trim().length < 3)}
// //                     className="sf-btn w-full py-2.5 text-sm">{busy ? "Submitting…" : decision === "revoke" ? "Submit: Revoke" : decision === "approve" ? "Submit: Approve" : "Choose Approve or Revoke"}</button>
// //                 </div>
// //               ) : (
// //                 <p className="border-t border-violet-400/20 pt-3 text-sm text-violet-200/80">
// //                   This item was <b>{label(row.status)[0].toLowerCase()}</b>.
// //                   {row.status === "rejected" && row.rejection_reason && <> Reason: {row.rejection_reason}</>}
// //                   {row.status !== "rejected" && row.admin_note && <> Your message: {row.admin_note}</>}
// //                 </p>
// //               )}
// //             </div>
// //           )}
// //         </section>
// //       </div>
// //     </div>
// //   );
// // }
 

"use client";
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { CircleCheck, CircleX, ClipboardList, Clock } from "lucide-react";
import { BrandTile } from "@/components/BrandTile";
import { api } from "@/lib/api";
import { timeAgo } from "@/lib/format";
 
type Brand = "instagram" | "facebook" | "youtube" | "linkedin" | "x" | "tiktok";
type Post = { platform: string; status: string; error: string | null; account_name: string | null; brand_name: string | null; target: string };
type Item = {
  id: number; post_code: string; title: string; status: string; submitted_at: string; approved_at: string | null;
  rejection_reason: string | null; admin_note: string | null; business: string | null; platforms: Post[];
};
type Res = { mode: string; connected: number; items: Item[] };
 
const ALL: Brand[] = ["instagram", "facebook", "youtube", "linkedin", "x", "tiktok"];
const NAME: Record<Brand, string> = { instagram: "Instagram", facebook: "Facebook", youtube: "YouTube", linkedin: "LinkedIn", x: "X (Twitter)", tiktok: "TikTok" };
const APPROVED = ["approved", "publishing", "published", "partly_failed"];
 
function Step({ tone, title, time, children }: { tone: "done" | "wait" | "bad" | "warn"; title: React.ReactNode; time?: string | null; children?: React.ReactNode }) {
  const icon = tone === "done" ? <CircleCheck className="h-5 w-5 text-emerald-400" />
    : tone === "bad" ? <CircleX className="h-5 w-5 text-red-400" />
    : tone === "warn" ? <span className="text-base leading-none">⚠️</span>
    : <Clock className="h-5 w-5 animate-pulse text-amber-300" />;
  return (
    <li className="flex gap-3">
      <span className="mt-0.5 shrink-0">{icon}</span>
      <div className="min-w-0 flex-1">
        <div className="text-sm font-medium">{title}</div>
        {time && <div className="text-xs text-violet-200/60">{timeAgo(time)}</div>}
        {children}
      </div>
    </li>
  );
}
 
export default function PendingActions() {
  const [res, setRes] = useState<Res | null>(null);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState<number | null>(null);
 
  const load = useCallback(() => {
    api<Res>("/pending-actions").then((r) => { setRes(r); setErr(""); }).catch((e) => setErr(e.message));
  }, []);
  useEffect(() => { load(); const t = setInterval(load, 8000); return () => clearInterval(t); }, [load]);
 
  async function postNow(id: number) {
    setBusy(id);
    try { await api(`/jobs/${id}/publish`, { method: "POST" }); setTimeout(load, 1500); }
    catch (e) { setErr((e as Error).message); }
    finally { setBusy(null); }
  }
 
  if (!res) return <p className="p-6 text-sm text-violet-200/70">{err || "Loading…"}</p>;
 
  return (
    <div className="space-y-3 pb-4">
      <div className="sf-panel flex items-center gap-3 px-5 py-3">
        <ClipboardList className="h-9 w-9 text-purple-300" />
        <div>
          <h1 className="text-2xl font-bold leading-tight">Pending Actions</h1>
          <p className="text-sm text-violet-200/70">Follow each Posting ID: sent for approval, the admin&apos;s decision, and posting by the AI agent.</p>
        </div>
      </div>
 
      {res.mode === "dry_run" && (
        <p className="rounded-xl border border-cyan-400/30 bg-cyan-400/10 px-4 py-2 text-sm text-cyan-100">
          <b>Test mode:</b> accounts connected by typing a name are only simulated. Accounts connected with the platform&apos;s own sign-in are posted to for real.
        </p>
      )}
      {err && <p className="rounded-xl bg-red-500/15 px-4 py-2 text-sm text-red-300">{err}</p>}
 
      {res.items.length === 0 && (
        <div className="sf-panel p-10 text-center text-sm text-violet-200/70">
          Nothing here yet. When you send content for approval, you can follow it here.
        </div>
      )}
 
      {res.items.map((it) => {
        const approved = APPROVED.includes(it.status);
        // One chip per account (a client with several businesses can have 3 Instagram accounts, and so on)
        const order = (p: string) => ALL.indexOf(p as Brand);
        const chips = [...it.platforms].sort((a, b) => order(a.platform) - order(b.platform));
        const okCount = it.platforms.filter((p) => p.status === "posted" || p.status === "simulated").length;
        return (
          <section key={it.id} className="sf-panel p-4">
            <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
              <div>
                <div className="text-sm font-bold text-cyan-300">POST ID: {it.post_code}</div>
                <div className="text-base font-semibold">{it.title}</div>
                {it.business && <div className="text-xs text-violet-200/70">Business: <b className="text-violet-100">{it.business}</b></div>}
              </div>
            </div>
            <ol className="space-y-3">
              <Step tone="done" title="Sent to Admin for approval" time={it.submitted_at} />
 
              {it.status === "pending_approval" && <Step tone="wait" title="Waiting for Admin approval" />}
              {it.status === "rejected" && (
                <Step tone="bad" title={<>POST ID: {it.post_code} was revoked by Admin</>}>
                  {it.rejection_reason && <p className="mt-1 text-sm text-red-300">Reason: {it.rejection_reason}</p>}
                  <p className="mt-1 text-xs text-violet-200/70">Fix it in Content (⋯ menu, then Edit), then choose Send for approval.</p>
                </Step>
              )}
              {approved && (
                <Step tone="done" title={<>POST ID: {it.post_code} is approved by Admin</>} time={it.approved_at}>
                  {it.admin_note && <p className="mt-1 text-sm text-emerald-200">Message from Admin: {it.admin_note}</p>}
                </Step>
              )}
 
              {it.status === "publishing" && <Step tone="wait" title="The AI agent is posting it to your social media platforms…" />}
              {it.status === "published" && (
                <Step tone="done" title={<>POST ID: {it.post_code} was posted to {okCount} account{okCount === 1 ? "" : "s"}{it.business ? ` of ${it.business}` : ""}</>}>
                  <p className="mt-0.5 text-xs text-violet-200/60">Update from the AI agent{res.mode === "dry_run" ? " · test mode, simulated" : ""}</p>
                </Step>
              )}
              {it.status === "partly_failed" && (
                <Step tone="bad" title="Posting had problems">
                  <p className="mt-0.5 text-xs text-violet-200/60">Update from the AI agent</p>
                </Step>
              )}
              {it.status === "approved" && (
                <Step tone="warn" title="Approved, but nothing was posted yet">
                  <p className="mt-1 text-sm text-violet-200/80">
                    {res.connected === 0
                      ? <>No social media account is connected. <Link href="/app/integrations" className="text-cyan-300 underline">Go to Integrations</Link>, connect, then press Post now.</>
                      : "Press Post now to let the agent post it."}
                  </p>
                </Step>
              )}
            </ol>
 
            {(it.status === "published" || it.status === "partly_failed" || it.status === "approved") && it.platforms.length > 0 && (
              <div className="mt-3 flex flex-wrap gap-2">
                {chips.map((r) => {
                  const p = r.platform as Brand;
                  const state = r.status === "skipped" ? "off" : r.status === "failed" ? "bad" : "ok";
                  return (
                    <span key={`${r.platform}-${r.target}`} title={r.error ?? undefined}
                      className={`flex items-center gap-2 rounded-lg border px-2 py-1 text-xs ${
                        state === "ok" ? "border-emerald-400/40 bg-emerald-500/10" : state === "bad" ? "border-red-400/40 bg-red-500/10" : "border-violet-400/20 bg-white/5 opacity-60"}`}>
                      <BrandTile brand={p} size={20} />
                      {NAME[p] ?? r.platform}{r.account_name ? ` ${r.account_name}` : ""} · {state === "ok" ? (r.status === "simulated" ? "posted (test)" : r.error ? "posted (slideshow Short)" : "posted") : state === "bad" ? "failed" : r.error && r.error !== "Not connected" ? "skipped" : "not connected"}
                    </span>
                  );
                })}
              </div>
            )}
            {it.platforms.filter((p) => p.status === "failed" || (p.status === "skipped" && p.error && p.error !== "Not connected")).map((p) => (
              <p key={`${p.platform}-${p.target}`} className={`mt-1 text-xs ${p.status === "failed" ? "text-red-300" : "text-violet-200/70"}`}>
                {NAME[p.platform as Brand] ?? p.platform}{p.account_name ? ` ${p.account_name}` : ""}: {p.error}
              </p>
            ))}
 
            {(it.status === "approved" || it.status === "partly_failed") && res.connected > 0 && (
              <button type="button" onClick={() => postNow(it.id)} disabled={busy === it.id} className="sf-btn mt-3 px-5 py-2 text-sm">
                {busy === it.id ? "Posting…" : "Post now"}
              </button>
            )}
          </section>
        );
      })}
    </div>
  );
}
 