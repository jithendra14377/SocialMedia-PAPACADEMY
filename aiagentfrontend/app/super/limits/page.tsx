"use client";
// Daily limits and credits, today's use, the queue, and which AI service is used first.
import { useState } from "react";
import { ArrowDown, ArrowUp, Trash2 } from "lucide-react";
import { Badge, Empty, ErrorNote, Loading, Meter, PageHeader, Panel, num, send, useApi, useFlash } from "@/components/admin/kit";

type Limits = Record<string, number>;
type Data = {
  day: string; labels: Record<string, string>; limits: Limits; today: Record<string, number>; queue: Record<string, number>;
  teams: { id: number; name: string; images: number; videos: number; published: number }[]; users: { id: number; name: string; admin_id: number | null }[];
  overrides: { scope: "user" | "admin"; id: number; name: string; limits: Limits }[];
};
type Order = Record<"image" | "video", { order: string[]; models: { id: string; label: string; note: string; ready: boolean }[] }>;
const HELP: Record<string, string> = {
  user_drafts: "How many times a day one user may press Generate.", user_publishes: "Extra posts wait and go out the next day at 09:00.",
  team_images: "Shared by all users of one admin.", team_videos: "Shared by all users of one admin.",
};

function Fields({ keys, labels, values, onChange, empty }: { keys: string[]; labels: Record<string, string>; values: Record<string, string>; onChange: (k: string, v: string) => void; empty?: Limits }) {
  return (
    <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-5">
      {keys.map((k) => (
        <label key={k} className="block text-xs text-violet-200/80">{labels[k]}
          <input type="number" min={-1} value={values[k] ?? ""} placeholder={empty ? `Normal: ${empty[k]}` : ""} onChange={(e) => onChange(k, e.target.value)} className="sf-input mt-1 h-10 w-full" />
          {!empty && HELP[k] && <span className="mt-1 block text-violet-200/60">{HELP[k]}</span>}
        </label>
      ))}
    </div>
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
  const [edit, setEdit] = useState<Record<string, string>>({});
  const [who, setWho] = useState("");
  const [own, setOwn] = useState<Record<string, string>>({});
  if (!d) return error ? <ErrorNote text={error} /> : <Loading />;
  const keys = Object.keys(d.labels);
  const values = Object.fromEntries(keys.map((k) => [k, edit[k] ?? String(d.limits[k])]));
  const [scope, sid] = who.split(":");
  const ownKeys = keys.filter((k) => !k.startsWith("app_") && (scope === "admin" || !k.startsWith("team_")));

  async function act(fn: () => Promise<unknown>, text: string) {
    try { await fn(); await reload(); flash.ok(text); return true; } catch (e) { flash.fail(e); return false; }
  }
  const choose = (v: string) => {
    setWho(v);
    const [s, id] = v.split(":");
    const o = d.overrides.find((x) => x.scope === s && x.id === Number(id));
    setOwn(Object.fromEntries(Object.entries(o?.limits ?? {}).map(([k, n]) => [k, String(n)])));
  };
  const use: [string, number, string][] = [["AI images", d.today.image ?? 0, "app_images"], ["AI videos", d.today.video ?? 0, "app_videos"]];
  return (
    <div className="space-y-4 pb-4">
      {flash.node}
      <PageHeader title="Limits and Credits" subtitle="Everything here starts again at midnight, India time. Write -1 for no limit." />
      <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
        {use.map(([l, n, k]) => <section key={k} className="sf-panel p-4"><div className="text-sm">{l} today</div><div className="mb-2 text-2xl font-bold">{n} <span className="text-sm font-normal">of {d.limits[k] < 0 ? "no limit" : d.limits[k]}</span></div>{d.limits[k] >= 0 && <Meter used={n} limit={d.limits[k]} />}</section>)}
        <section className="sf-panel p-4 text-sm"><div className="mb-1">Queue now</div>
          {([["Waiting to be made", "waiting"], ["Being made", "making"], ["Waiting to be posted", "to_post"], ["Being posted", "posting"], ["Scheduled for later", "scheduled"]] as const).map(([l, k]) => <div key={k} className="flex justify-between"><span>{l}</span><b>{d.queue[k]}</b></div>)}
        </section>
      </div>
      <Panel title="Daily limits for everyone" actions={<button type="button" disabled={!Object.keys(edit).length} className="sf-btn px-5 py-2 text-sm disabled:opacity-50"
        onClick={async () => { if (await act(() => send("/super/limits", "PUT", values), "The limits are saved.")) setEdit({}); }}>Save limits</button>}>
        <Fields keys={keys} labels={d.labels} values={values} onChange={(k, v) => setEdit((e) => ({ ...e, [k]: v }))} />
      </Panel>
      <Panel title="Other limits for one admin or one user">
        <label className="mb-3 block max-w-md text-xs text-violet-200/80">Who
          <select value={who} onChange={(e) => choose(e.target.value)} className="sf-input mt-1 h-10 w-full"><option value="">Choose…</option>
            <optgroup label="Admins (whole team)">{d.teams.map((t) => <option key={t.id} value={`admin:${t.id}`}>{t.name} (ID {t.id})</option>)}</optgroup>
            <optgroup label="Users">{d.users.map((u) => <option key={u.id} value={`user:${u.id}`}>{u.name} (ID {u.id})</option>)}</optgroup>
          </select>
        </label>
        {who && (
          <>
            <Fields keys={ownKeys} labels={d.labels} values={own} empty={d.limits} onChange={(k, v) => setOwn((o) => ({ ...o, [k]: v }))} />
            <button type="button" onClick={() => act(() => send(`/super/limits/${scope}/${sid}`, "PUT", Object.fromEntries(ownKeys.filter((k) => own[k] !== undefined && own[k] !== "").map((k) => [k, own[k]]))), "Saved.")} className="sf-btn mt-3 px-5 py-2 text-sm">Save for this account</button>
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
