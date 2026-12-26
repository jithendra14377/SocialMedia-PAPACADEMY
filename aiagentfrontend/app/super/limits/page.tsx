"use client";
// Limits for a day, a week and a month: automatic from the picture and video models, or the Super Admin's own numbers. Also today's use, the queue, and which AI
// service is used first.
import { useState } from "react";
import { ArrowDown, ArrowUp, Trash2 } from "lucide-react";
import { Badge, Empty, ErrorNote, Loading, Meter, PageHeader, Panel, num, send, useApi, useFlash } from "@/components/admin/kit";

type Limits = Record<string, number>;
type Basis = { first: string; first_service: string; free_a_day: number; paid: string; price: number; bought_a_month: number };
type Data = {
  day: string; names: Record<string, string>; labels: Record<string, string>; limits: Limits; automatic: Limits; own: Limits; budget: number; plan: { users: number; admins: number };
  basis: { image: Basis; video: Basis; users: number; admins: number; now_users: number; now_admins: number };
  today: Record<string, number>; week: Record<string, number>; month: Record<string, number>; queue: Record<string, number>;
  teams: { id: number; name: string; images: number; videos: number; published: number }[]; users: { id: number; name: string; admin_id: number | null }[];
  overrides: { scope: "user" | "admin"; id: number; name: string; limits: Limits }[];
};
type Order = Record<"image" | "video", { order: string[]; models: { id: string; label: string; note: string; ready: boolean }[] }>;
const PERIODS = [["day", "Day"], ["week", "Week"], ["month", "Month"]] as const;
const keyOf = (name: string, period: string) => (period === "day" ? name : `${name}_${period}`);
const show = (n: number | undefined) => (n === undefined ? "" : n < 0 ? "no limit" : num(n));
const HELP: Record<string, string> = {
  user_drafts: "How often one user may press Generate.", user_publishes: "Posts over the limit wait and go out at 09:00 on the next free day.",
  team_images: "Shared by all users of one admin.", team_videos: "Shared by all users of one admin.", app_images: "All users of all admins together.", app_videos: "All users of all admins together.",
};

/** One row for each limit, for the day, the week and the month: plain numbers, and boxes while you edit. An empty box shows the number that counts then. */
function Fields({ names, all, values, normal, word, editing, onChange }: { names: string[]; all: Record<string, string>; values: Record<string, string>; normal: Limits; word: string; editing: boolean; onChange: (k: string, v: string) => void }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[640px] text-sm">
        <thead><tr className="text-left text-xs text-violet-200/70"><th className="py-1 pr-3">Limit</th>{PERIODS.map(([p, l]) => <th key={p} className="w-40 px-1 py-1">In one {l.toLowerCase()}</th>)}</tr></thead>
        <tbody>
          {names.map((n) => (
            <tr key={n} className="align-top">
              <td className="py-1.5 pr-3">{all[n]}{HELP[n] && <span className="block text-xs text-violet-200/60">{HELP[n]}</span>}</td>
              {PERIODS.map(([p, l]) => {
                const k = keyOf(n, p);
                if (!editing) {
                  const written = values[k] !== undefined && values[k] !== "";
                  return <td key={p} className="px-1 py-1.5"><b className="text-base">{show(written ? Number(values[k]) : normal[k])}</b><span className="block text-xs text-violet-200/60">{written ? "Your number" : word}</span></td>;
                }
                return <td key={p} className="px-1 py-1.5"><input type="number" min={-1} aria-label={`${all[n]}, ${l}`} value={values[k] ?? ""} placeholder={`${word}: ${show(normal[k])}`} onChange={(e) => onChange(k, e.target.value)} className="sf-input h-10 w-full" /></td>;
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Why({ b, kind }: { b: Basis; kind: "image" | "video" }) {
  const word = kind === "image" ? "picture" : "video";
  if (!b.first) return <li>No {word} service is switched on yet, so the smallest numbers are used. Add a key on AI Models and Integrations.</li>;
  return (
    <li><b>{kind === "image" ? "Pictures" : "Videos"}:</b> {b.first} ({b.first_service}) is used first.
      {b.free_a_day > 0 && ` About ${num(b.free_a_day)} a day are free.`}
      {b.paid && ` ${b.paid} costs about $${b.price} for one ${word}, so the budget pays about ${num(b.bought_a_month)} a month.`}</li>
  );
}

function OrderPanel() {
  const { data, error, reload } = useApi<Order>("/super/media-order");
  const [mine, setMine] = useState<Partial<Record<"image" | "video", string[]>>>({});
  const flash = useFlash();
  if (!data) return error ? <ErrorNote text={error} /> : <Loading />;
  async function save(kind: "image" | "video") {
    try { await send("/super/media-order", "PUT", { [kind]: mine[kind] }); setMine((m) => ({ ...m, [kind]: undefined })); await reload(); flash.ok("The order is saved. New posts use it at once."); }
    catch (e) { flash.fail(e); }
  }
  return (
    <div className="grid gap-4 xl:grid-cols-2">
      {flash.node}
      {(["image", "video"] as const).map((kind) => {
        const saved = [...data[kind].order.filter((id) => data[kind].models.some((m) => m.id === id))];
        const list = mine[kind] ?? saved;
        const rest = data[kind].models.filter((m) => !list.includes(m.id));
        const set = (l: string[]) => setMine((m) => ({ ...m, [kind]: l }));
        const move = (i: number, n: number) => { const l = [...list]; [l[i], l[i + n]] = [l[i + n], l[i]]; set(l); };
        const row = (id: string, i: number | null) => {
          const m = data[kind].models.find((x) => x.id === id)!;
          return (
            <li key={id} className="flex items-center gap-3 rounded-xl border border-violet-400/25 bg-white/5 px-3 py-2 text-sm">
              <b className="w-5 text-center">{i === null ? "" : i + 1}</b>
              <span className="min-w-0 flex-1"><b>{m.label}</b><br /><span className="text-xs text-violet-200/70">{m.note}</span></span>
              {m.ready ? <Badge tone="green">Key is set</Badge> : <Badge tone="amber">No key</Badge>}
              {i === null ? <button type="button" onClick={() => set([...list, id])} className="sf-btn-ghost px-2 py-1 text-xs">Use</button> : (
                <span className="flex gap-1">
                  <button type="button" aria-label={`Move ${m.label} up`} disabled={!i} onClick={() => move(i, -1)} className="sf-btn-ghost p-1.5 disabled:opacity-30"><ArrowUp className="h-4 w-4" /></button>
                  <button type="button" aria-label={`Move ${m.label} down`} disabled={i === list.length - 1} onClick={() => move(i, 1)} className="sf-btn-ghost p-1.5 disabled:opacity-30"><ArrowDown className="h-4 w-4" /></button>
                  <button type="button" aria-label={`Do not use ${m.label}`} disabled={list.length === 1} onClick={() => set(list.filter((x) => x !== id))} className="sf-btn-ghost p-1.5 disabled:opacity-30"><Trash2 className="h-4 w-4" /></button>
                </span>
              )}
            </li>
          );
        };
        return (
          <Panel key={kind} title={kind === "image" ? "Image services, in order" : "Video services, in order"} actions={<button type="button" disabled={!mine[kind]} onClick={() => save(kind)} className="sf-btn px-4 py-2 text-sm disabled:opacity-50">Save order</button>}>
            <p className="mb-2 text-sm text-violet-200/70">The first one with a key is used. When it fails or is full, the next one is tried.</p>
            <ol className="space-y-2">{list.map((id, i) => row(id, i))}</ol>
            {rest.length > 0 && <><p className="mb-2 mt-4 text-sm font-semibold">Not used by Auto</p><ul className="space-y-2">{rest.map((m) => row(m.id, null))}</ul></>}
          </Panel>
        );
      })}
    </div>
  );
}

export default function LimitsPage() {
  const { data: d, error, reload } = useApi<Data>("/super/limits", 20000);
  const flash = useFlash();
  const [edit, setEdit] = useState<Record<string, string> | null>(null);      // null = only looking
  const [was, setWas] = useState<Record<string, string>>({});                 // the numbers at the moment when Edit was pressed
  const [plan, setPlan] = useState<{ budget: string; users: string; admins: string } | null>(null);
  const [who, setWho] = useState("");
  const [own, setOwn] = useState<Record<string, string>>({});
  if (!d) return error ? <ErrorNote text={error} /> : <Loading />;
  const names = Object.keys(d.names);
  const saved = Object.fromEntries(Object.entries(d.own).map(([k, n]) => [k, String(n)]));
  const values = edit ?? saved;
  // What the boxes show when you press Edit: the numbers that count now. A box that still holds the automatic number stays automatic.
  const now = Object.fromEntries(names.flatMap((n) => PERIODS.map(([p]) => [keyOf(n, p), String(d.limits[keyOf(n, p)])])));
  const written = Object.fromEntries(Object.entries(values).filter(([k, v]) => v !== "" && (k in d.own || v !== was[k])));
  const [scope, sid] = who.split(":");
  const ownNames = names.filter((k) => !k.startsWith("app_") && (scope === "admin" || !k.startsWith("team_")));
  const save = (body: unknown, text: string) => act(() => send("/super/limits", "PUT", body), text);

  async function act(fn: () => Promise<unknown>, text: string) {
    try { await fn(); await reload(); flash.ok(text); return true; } catch (e) { flash.fail(e); return false; }
  }
  const choose = (v: string) => {
    setWho(v);
    const [s, id] = v.split(":");
    const o = d.overrides.find((x) => x.scope === s && x.id === Number(id));
    setOwn(Object.fromEntries(Object.entries(o?.limits ?? {}).map(([k, n]) => [k, String(n)])));
  };
  return (
    <div className="space-y-4 pb-4">
      {flash.node}
      <PageHeader title="Limits and Credits" subtitle="A day starts at midnight (India time), a week on Monday, a month on the 1st. Write -1 for no limit." />
      <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
        {([["AI images", "image", "app_images"], ["AI videos", "video", "app_videos"]] as const).map(([l, kind, k]) => (
          <section key={k} className="sf-panel space-y-2 p-4"><div className="text-sm font-semibold">{l} of the whole app</div>
            {([["Today", d.today, "day"], ["This week", d.week, "week"], ["This month", d.month, "month"]] as const).map(([when, used, p]) => {
              const cap = d.limits[keyOf(k, p)];
              return <div key={p}><div className="flex justify-between text-sm"><span>{when}</span><span><b>{num(used[kind] ?? 0)}</b> of {show(cap)}</span></div>{cap >= 0 && <Meter used={used[kind] ?? 0} limit={cap} />}</div>;
            })}
          </section>))}
        <section className="sf-panel p-4 text-sm"><div className="mb-1">Queue now</div>
          {([["Waiting to be made", "waiting"], ["Being made", "making"], ["Waiting to be posted", "to_post"], ["Being posted", "posting"], ["Scheduled for later", "scheduled"]] as const).map(([l, k]) => <div key={k} className="flex justify-between"><span>{l}</span><b>{d.queue[k]}</b></div>)}
        </section>
      </div>
      <Panel title="Automatic limits from your picture and video models">
        <ul className="list-disc space-y-1 pl-5 text-sm">
          <Why b={d.basis.image} kind="image" /><Why b={d.basis.video} kind="video" />
          <li>The numbers are shared between {num(d.basis.users)} user{d.basis.users === 1 ? "" : "s"} of {num(d.basis.admins)} admin{d.basis.admins === 1 ? "" : "s"}. They change by themselves when you add a key, change the order below, or get more users.
            {(d.basis.users > d.basis.now_users || d.basis.admins > d.basis.now_admins) && ` This is your plan. There now: users ${num(d.basis.now_users)}, admins ${num(d.basis.now_admins)}.`}</li>
        </ul>
        {!plan ? (
          <div className="mt-3 flex flex-wrap items-end gap-x-8 gap-y-3 text-sm">
            <div><span className="block text-xs text-violet-200/70">Budget for one month</span><b>${num(d.budget)}</b></div>
            <div><span className="block text-xs text-violet-200/70">Planned for</span><b>{d.plan.users ? `${num(d.plan.users)} users` : "the users who are there now"}, {d.plan.admins ? `${num(d.plan.admins)} admins` : "the admins who are there now"}</b></div>
            <button type="button" onClick={() => setPlan({ budget: String(d.budget), users: d.plan.users ? String(d.plan.users) : "", admins: d.plan.admins ? String(d.plan.admins) : "" })} className="sf-btn px-5 py-2 text-sm">Edit budget and number of users</button>
          </div>
        ) : (
          <form className="mt-3 space-y-3" onSubmit={async (e) => { e.preventDefault(); if (await save({ budget: Number(plan.budget), plan_users: Number(plan.users), plan_admins: Number(plan.admins) }, "Saved. The automatic numbers are new.")) setPlan(null); }}>
            <div className="grid gap-3 md:grid-cols-3">
              {([["budget", "Most you want to pay for pictures and videos in one month, in US dollars", "any", ""], ["users", "Plan for how many users, all admins together", "1", `Empty: the ${num(d.basis.now_users)} of now`], ["admins", "Plan for how many admins (clients)", "1", `Empty: the ${num(d.basis.now_admins)} of now`]] as const).map(([k, l, step, hint]) => (
                <label key={k} className="flex flex-col justify-end text-xs text-violet-200/80">{l}
                  <input type="number" min={0} step={step} required={k === "budget"} value={plan[k]} placeholder={hint} onChange={(e) => setPlan({ ...plan, [k]: e.target.value })} className="sf-input mt-1 h-10 w-full" /></label>
              ))}
            </div>
            <p className="text-xs text-violet-200/70">You do not know how many users the first client brings? Write your best guess, for example 100. When more people come than planned, the real number counts.</p>
            <div className="flex gap-2"><button type="submit" className="sf-btn px-5 py-2 text-sm">Save</button><button type="button" onClick={() => setPlan(null)} className="sf-btn-ghost px-4 py-2 text-sm">Cancel</button></div>
          </form>
        )}
      </Panel>
      <Panel title="Limits for everyone" actions={<div className="flex flex-wrap gap-2">
        {edit ? <>
          <button type="button" className="sf-btn-ghost px-4 py-2 text-sm" onClick={() => setEdit(null)}>Cancel</button>
          <button type="button" className="sf-btn px-5 py-2 text-sm" onClick={async () => { if (await save({ limits: written }, "The limits are saved.")) setEdit(null); }}>Save limits</button>
        </> : <>
          {Object.keys(d.own).length > 0 && <button type="button" className="sf-btn-ghost px-4 py-2 text-sm" onClick={() => save({ limits: {} }, "All limits are automatic again.")}>Back to automatic</button>}
          <button type="button" className="sf-btn px-5 py-2 text-sm" onClick={() => { setWas(now); setEdit({ ...now, ...saved }); }}>Edit limits</button>
        </>}</div>}>
        <p className="mb-2 text-sm text-violet-200/70">{edit ? "Write your own numbers and press Save limits. Write -1 for no limit. Empty a box to make it automatic again." : "Press Edit limits to write your own numbers. All others stay automatic."}</p>
        <Fields names={names} all={d.names} values={values} normal={{ ...d.limits, ...Object.fromEntries(Object.keys(d.own).map((k) => [k, d.automatic[k]])) }} word="Automatic" editing={!!edit} onChange={(k, v) => setEdit((e) => ({ ...e, [k]: v }))} />
      </Panel>
      <Panel title="Other limits for one admin or one user">
        <p className="mb-3 text-sm text-violet-200/70">For a client who needs more or less than the others. Choose the admin or the user, write the numbers and save.</p>
        <label className="mb-3 block max-w-md text-xs text-violet-200/80">Who
          <select value={who} onChange={(e) => choose(e.target.value)} className="sf-input mt-1 h-10 w-full"><option value="">Choose…</option>
            <optgroup label="Admins (whole team)">{d.teams.map((t) => <option key={t.id} value={`admin:${t.id}`}>{t.name} (ID {t.id})</option>)}</optgroup>
            <optgroup label="Users">{d.users.map((u) => <option key={u.id} value={`user:${u.id}`}>{u.name} (ID {u.id})</option>)}</optgroup>
          </select>
        </label>
        {who && (
          <>
            <Fields names={ownNames} all={d.names} values={own} normal={d.limits} word="Normal" editing onChange={(k, v) => setOwn((o) => ({ ...o, [k]: v }))} />
            <button type="button" onClick={() => act(() => send(`/super/limits/${scope}/${sid}`, "PUT", Object.fromEntries(Object.entries(own).filter(([k, v]) => v !== "" && ownNames.some((n) => k === n || k.startsWith(n + "_"))))), "Saved.")} className="sf-btn mt-3 px-5 py-2 text-sm">Save for this account</button>
            <button type="button" onClick={() => choose("")} className="sf-btn-ghost ml-2 mt-3 px-4 py-2 text-sm">Cancel</button>
          </>
        )}
        <div className="mt-4 space-y-2">
          {d.overrides.map((o) => (
            <div key={o.scope + o.id} className="flex flex-wrap items-center gap-3 rounded-xl border border-violet-400/25 bg-white/5 px-3 py-2 text-sm">
              <Badge tone="blue">{o.scope === "user" ? "User" : "Admin"}</Badge><b>{o.name}</b>
              <span className="flex-1 text-violet-200/80">{Object.entries(o.limits).map(([k, v]) => `${d.labels[k]}: ${v < 0 ? "no limit" : v}`).join(", ")}</span>
              <button type="button" onClick={() => choose(`${o.scope}:${o.id}`)} className="sf-btn-ghost px-3 py-1 text-xs">Change</button>
              <button type="button" onClick={async () => { if (await act(() => send(`/super/limits/${o.scope}/${o.id}`, "PUT", {}), "The normal limits are used again.")) setWho(""); }} className="sf-btn-ghost px-3 py-1 text-xs">Use normal limits</button>
            </div>
          ))}
        </div>
      </Panel>
      <Panel title="Today by admin">
        {!d.teams.length ? <Empty text="No admins yet." /> : (
          <div className="overflow-x-auto"><table className="sf-table w-full text-sm"><thead><tr className="text-left">{["Admin", "AI images", "AI videos", "Posts published"].map((h) => <th key={h} className="px-3 py-2">{h}</th>)}</tr></thead>
            <tbody>{d.teams.map((t) => <tr key={t.id}><td className="px-3 py-2">{t.name} <span className="text-xs text-violet-200/60">ID {t.id}</span></td><td className="px-3 py-2">{num(t.images)}</td><td className="px-3 py-2">{num(t.videos)}</td><td className="px-3 py-2">{num(t.published)}</td></tr>)}</tbody></table></div>
        )}
      </Panel>
      <OrderPanel />
    </div>
  );
}
