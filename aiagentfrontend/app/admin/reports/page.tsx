"use client";
// Reports & Analytics (design image 13). One period selector drives every chart; Export downloads the numbers.
import { useState } from "react";
import { CheckCircle2, CreditCard, Download, FileText, IndianRupee, Users, Zap } from "lucide-react";
import {
  Bars, BarList, Delta, Donut, Empty, ErrorNote, Kpi, Legend, LineChart, Loading, PAP, PageHeader, Panel, SERIES,
  downloadCsv, money, num, useApi,
} from "@/components/admin/kit";
 
type Data = {
  days: number; labels: string[];
  kpi: { users: number; users_delta: number | null; subs: number; subs_delta: number | null; revenue: number; revenue_delta: number | null;
    content: number; content_delta: number | null; executions: number; executions_delta: number | null; success_rate: number | null; success_delta: number | null };
  revenue_by_plan: Record<string, number[]>; user_growth: number[]; new_users: number[];
  usage_table: { label: string; value: number; delta: number | null }[];
  subscriptions: { plan: string; n: number }[]; features: { label: string; value: number }[];
  trends: { content: number[]; executions: number[]; active_users: number[] };
  top_plans: { plan: string; subscribers: number; revenue: number }[];
  top_users: { id: number; name: string; plan: string; content: number; runs: number }[];
};
 
export default function ReportsPage() {
  const [days, setDays] = useState(30);
  const { data: d, error } = useApi<Data>(`/admin/reports?days=${days}`, 60000);
  if (!d) return <>{error ? <ErrorNote text={error} /> : <Loading />}</>;
 
  const revSeries = Object.entries(d.revenue_by_plan).map(([plan, data], i) => ({ label: plan, data, color: SERIES[i % SERIES.length] }));
  const subs = d.subscriptions.map((s) => ({ label: s.plan, value: s.n }));
  function exportCsv() {
    if (!d) return;
    downloadCsv(`report-${d.days}d.csv`, [
      ["Metric", "Value", "Change %"],
      ["New users", d.kpi.users, d.kpi.users_delta], ["New subscriptions", d.kpi.subs, d.kpi.subs_delta], ["Revenue (INR)", d.kpi.revenue, d.kpi.revenue_delta],
      ["Content generated", d.kpi.content, d.kpi.content_delta], ["AI executions", d.kpi.executions, d.kpi.executions_delta], ["Success rate %", d.kpi.success_rate, d.kpi.success_delta],
      ...d.usage_table.map((u) => [u.label, u.value, u.delta]),
      [], ["Date", "New users", "Content", "Executions", "Active users"],
      ...d.labels.map((l, i) => [l, d.new_users[i], d.trends.content[i], d.trends.executions[i], d.trends.active_users[i]]),
    ]);
  }
 
  return (
    <div className="space-y-4 pb-4">
      <PageHeader title="Reports & Analytics" subtitle="Growth, revenue and usage."
        actions={<>
          <select aria-label="Period" className="sf-input w-auto" value={days} onChange={(e) => setDays(Number(e.target.value))}>
            <option value={7}>Last 7 days</option><option value={30}>Last 30 days</option><option value={90}>Last 90 days</option><option value={365}>Last 12 months</option></select>
          <button type="button" onClick={exportCsv} className="sf-btn inline-flex h-10 items-center gap-2 px-4 text-sm"><Download className="h-4 w-4" /> Export Report</button>
        </>} />
      <ErrorNote text={error} />
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3 2xl:grid-cols-6">
        <Kpi icon={Users} label="New Users" href="/admin/users" value={num(d.kpi.users)} delta={d.kpi.users_delta} spark={d.new_users} />
        <Kpi icon={CreditCard} label="New Subscriptions" href="/admin/plans" value={num(d.kpi.subs)} delta={d.kpi.subs_delta} color={PAP.gold} />
        <Kpi icon={IndianRupee} label="Revenue" href="/admin/plans" value={money(d.kpi.revenue)} delta={d.kpi.revenue_delta} color={PAP.green} />
        <Kpi icon={FileText} label="Content Generated" href="/admin/moderation" value={num(d.kpi.content)} delta={d.kpi.content_delta} spark={d.trends.content} color={PAP.blue} />
        <Kpi icon={Zap} label="AI Executions" href="/admin/usage" value={num(d.kpi.executions)} delta={d.kpi.executions_delta} spark={d.trends.executions} color={PAP.mint} />
        <Kpi icon={CheckCircle2} label="Success Rate" value={d.kpi.success_rate == null ? "—" : `${d.kpi.success_rate}%`} delta={d.kpi.success_delta} color={PAP.amber} />
      </div>
 
      <div className="grid gap-4 xl:grid-cols-2">
        <Panel title="Revenue by Plan">
          {revSeries.length === 0 ? <Empty text="No paid revenue in this period." /> : <Bars labels={d.labels} height={220} series={revSeries} format={(n) => "₹" + num(n)} />}
        </Panel>
        <Panel title="User Growth">
          <LineChart labels={d.labels} height={220} series={[{ label: "Total users", data: d.user_growth, color: PAP.teal }, { label: "New users", data: d.new_users, color: PAP.gold }]} />
        </Panel>
      </div>
 
      <div className="grid gap-4 lg:grid-cols-2 2xl:grid-cols-4">
        <Panel title="Usage Summary">
          <table className="sf-table w-full"><tbody>{d.usage_table.map((u) => (
            <tr key={u.label}><td>{u.label}</td><td className="text-right font-semibold">{num(u.value)}</td><td className="text-right"><Delta v={u.delta} suffix="" /></td></tr>
          ))}</tbody></table>
        </Panel>
        <Panel title="Active Subscriptions by Plan">
          {subs.length === 0 ? <Empty text="No active subscriptions." /> : <div className="flex items-center gap-3"><Donut items={subs} size={120} sub="Subs" /><Legend items={subs} /></div>}
        </Panel>
        <Panel title="Feature Usage"><BarList items={d.features} /></Panel>
        <Panel title="Top Plans">
          {d.top_plans.length === 0 ? <Empty text="No subscriptions yet." /> : (
            <table className="sf-table w-full"><thead><tr><th>Plan</th><th className="text-right">Subs</th><th className="text-right">Revenue</th></tr></thead>
              <tbody>{d.top_plans.map((p) => <tr key={p.plan}><td>{p.plan}</td><td className="text-right">{num(p.subscribers)}</td><td className="text-right">{money(p.revenue)}</td></tr>)}</tbody></table>
          )}
        </Panel>
      </div>
 
      <div className="grid gap-4 xl:grid-cols-[1.4fr_1fr]">
        <Panel title="Engagement Trends">
          <LineChart labels={d.labels} height={220} area={false} series={[
            { label: "Content", data: d.trends.content, color: PAP.teal }, { label: "AI executions", data: d.trends.executions, color: PAP.blue },
            { label: "Active users", data: d.trends.active_users, color: PAP.gold, dashed: true }]} />
        </Panel>
        <Panel title="Top Users">
          {d.top_users.length === 0 ? <Empty text="No activity in this period." /> : (
            <table className="sf-table w-full"><thead><tr><th>User</th><th>Plan</th><th className="text-right">Content</th><th className="text-right">Runs</th></tr></thead>
              <tbody>{d.top_users.map((u) => <tr key={u.id}><td>{u.name}</td><td>{u.plan}</td><td className="text-right">{num(u.content)}</td><td className="text-right">{num(u.runs)}</td></tr>)}</tbody></table>
          )}
        </Panel>
      </div>
    </div>
  );
}
 