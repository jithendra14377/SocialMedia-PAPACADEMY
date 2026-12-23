"use client";
// A live map of the agent: which accounts are connected and which tools are ready. Every box opens the page behind it.
import "@xyflow/react/dist/style.css";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo, useState } from "react";
import {
  ReactFlow, ReactFlowProvider, Background, Controls, Handle, Position, useEdgesState, useNodesState, useReactFlow,
  type Edge, type Node, type NodeProps,
} from "@xyflow/react";
import { Bot, CheckCircle2, CircleAlert, FileText, Film, Image as ImageIcon, Play, RotateCcw, Save, Send } from "lucide-react";
import { BrandLogo, type Brand } from "@/components/BrandLogo";
import { Credits, useCredits } from "@/components/Credits";
import { api } from "@/lib/api";

type Part = { ready: boolean; detail: string };
type ToolKey = "content" | "image" | "video" | "publisher";
type Live = Record<ToolKey, Part> & { platforms: Record<string, boolean> };

const SOURCES: [string, Brand][] = [["Instagram", "instagram"], ["Facebook", "facebook"], ["YouTube", "youtube"], ["LinkedIn", "linkedin"], ["X (Twitter)", "x"], ["TikTok", "tiktok"]];
const TOOLS: Record<ToolKey, { title: string; sub: string; Icon: typeof FileText; href: string }> = {
  content: { title: "Writer", sub: "Understands your words, writes captions and hashtags", Icon: FileText, href: "/app/content" },
  image: { title: "Image maker", sub: "Makes the pictures you ask for", Icon: ImageIcon, href: "/app/content?format=image" },
  video: { title: "Video maker", sub: "Makes real AI videos", Icon: Film, href: "/app/content?format=video" },
  publisher: { title: "Publisher", sub: "Posts after your admin approves", Icon: Send, href: "/app/pending" },
};
const KEYS = Object.keys(TOOLS) as ToolKey[];
const NODES: Node[] = [
  ...SOURCES.map(([label, brand], i): Node => ({ id: `s-${brand}`, type: "source", position: { x: 0, y: i * 84 }, data: { label, brand } })),
  { id: "hub", type: "hub", position: { x: 350, y: 165 }, data: {} },
  ...KEYS.map((key, i): Node => ({ id: `t-${key}`, type: "tool", position: { x: 640, y: i * 125 }, data: { key } })),
];
const EDGES: Edge[] = [
  ...SOURCES.map(([, b]): Edge => ({ id: `${b}-hub`, source: `s-${b}`, target: "hub", animated: true })),
  ...KEYS.map((k): Edge => ({ id: `hub-${k}`, source: "hub", target: `t-${k}`, animated: true })),
];
const dot = "!h-2 !w-2 !border-0 !bg-cyan-300";

function SourceNode({ data }: NodeProps) {
  const d = data as unknown as { label: string; brand: Brand; on?: boolean };
  return (
    <div className="flex w-56 cursor-pointer items-center gap-3 rounded-full border border-violet-400/60 bg-[#0e1f3d] py-1.5 pl-1.5 pr-4 text-white">
      <BrandLogo brand={d.brand} size={38} />
      <span className="flex-1 text-sm font-semibold leading-tight">{d.label}<br /><span className="text-xs font-normal" style={{ color: d.on ? "#6ee7b7" : "#fde68a" }}>{d.on ? "Connected" : "Click to connect"}</span></span>
      <Handle type="source" position={Position.Right} className={dot} />
    </div>
  );
}
function HubNode() {
  return (
    <div className="grid h-40 w-40 cursor-pointer place-items-center rounded-3xl border-2 border-cyan-300 bg-[#0e1f3d] text-center text-white">
      <div><Bot className="mx-auto mb-1 h-12 w-12 text-cyan-300" /><b>Your AI agent</b><div className="text-xs">Click to make a post</div></div>
      <Handle type="target" position={Position.Left} className={dot} /><Handle type="source" position={Position.Right} className={dot} />
    </div>
  );
}
function ToolNode({ data }: NodeProps) {
  const d = data as unknown as { key: ToolKey; part?: Part };
  const T = TOOLS[d.key];
  return (
    <div className={`flex w-80 cursor-pointer items-center gap-3 rounded-2xl border bg-[#0e1f3d] px-4 py-3 text-white ${d.part?.ready ? "border-emerald-400/60" : "border-amber-300/60"}`}>
      <Handle type="target" position={Position.Left} className={dot} />
      <T.Icon className="h-8 w-8 shrink-0 text-cyan-200" />
      <div className="min-w-0 flex-1"><b>{T.title}</b><div className="text-xs">{T.sub}</div><div className="text-xs" style={{ color: d.part?.ready ? "#6ee7b7" : "#fde68a" }}>{d.part?.detail ?? "Checking…"}</div></div>
      {d.part?.ready ? <CheckCircle2 className="h-5 w-5 text-emerald-400" /> : <CircleAlert className="h-5 w-5 text-amber-300" />}
    </div>
  );
}
const nodeTypes = { source: SourceNode, hub: HubNode, tool: ToolNode };

function Inner() {
  const router = useRouter();
  const { fitView } = useReactFlow();
  const [nodes, setNodes, onNodesChange] = useNodesState<Node>(NODES);
  const [edges, , onEdgesChange] = useEdgesState<Edge>(EDGES);
  const [live, setLive] = useState<Live | null>(null);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const { items: credits } = useCredits();

  const check = useCallback(() => { api<Live>("/agents/status").then(setLive).catch((e) => setMsg({ ok: false, text: (e as Error).message })); }, []);
  useEffect(() => {
    check();
    const t = setInterval(check, 20000);
    api<{ nodes: Node[] }>("/workflows/agents").then((w) => {      // only the places of the boxes are taken from the saved layout
      const pos = new Map(w.nodes.map((n) => [n.id, n.position]));
      setNodes((all) => all.map((n) => ({ ...n, position: pos.get(n.id) ?? n.position })));
    }).catch(() => {});
    return () => clearInterval(t);
  }, [check, setNodes]);

  const shown = useMemo(() => nodes.map((n) => ({
    ...n, data: n.type === "source" ? { ...n.data, on: live?.platforms[(n.data as { brand: string }).brand] }
      : n.type === "tool" ? { ...n.data, part: live?.[(n.data as { key: ToolKey }).key] } : n.data,
  })), [nodes, live]);

  function open(n: Node) {
    if (n.type === "source") router.push("/app/integrations");
    else router.push(n.type === "hub" ? "/app/content" : TOOLS[(n.data as { key: ToolKey }).key].href);
  }
  async function save() {
    try { await api("/workflows/agents", { method: "PUT", body: JSON.stringify({ nodes, edges }) }); setMsg({ ok: true, text: "Layout saved." }); }
    catch (e) { setMsg({ ok: false, text: (e as Error).message }); }
  }
  const ghost = "flex h-10 items-center gap-2 rounded-xl border border-violet-400/40 bg-white/5 px-4 text-sm hover:bg-white/10";
  return (
    <div className="pb-4">
      <div className="sf-panel mb-3 flex flex-wrap items-center justify-between gap-3 px-5 py-3">
        <div><h1 className="text-2xl font-bold leading-tight">AI Agents</h1><p className="text-sm text-violet-200/70">What your agent can do right now. Click a box to open it, or drag it to move it.</p></div>
        <div className="flex flex-wrap items-center gap-2">
          {msg && <span role="status" className={`text-sm ${msg.ok ? "text-emerald-300" : "text-red-300"}`}>{msg.text}</span>}
          <button type="button" onClick={() => { setNodes(NODES); setTimeout(() => fitView({ padding: 0.1, duration: 300 }), 50); }} className={ghost}><RotateCcw className="h-4 w-4" /> Reset layout</button>
          <button type="button" onClick={save} className={ghost}><Save className="h-4 w-4" /> Save layout</button>
          <button type="button" onClick={() => router.push("/app/workflow")} className="sf-btn flex h-10 items-center gap-2 px-4 text-sm"><Play className="h-4 w-4" /> Run a workflow</button>
        </div>
      </div>
      <div className="mb-3"><Credits items={credits} /></div>
      <div className="sf-panel h-[600px] overflow-hidden p-0">
        <ReactFlow nodes={shown} edges={edges} nodeTypes={nodeTypes} fitView fitViewOptions={{ padding: 0.1 }} onNodesChange={onNodesChange} onEdgesChange={onEdgesChange}
          onNodeClick={(_, n) => open(n)} nodesConnectable={false} minZoom={0.3} maxZoom={1.6} proOptions={{ hideAttribution: true }}>
          <Background gap={26} /><Controls showInteractive={false} />
        </ReactFlow>
      </div>
    </div>
  );
}

export default function AgentsPage() {
  return <ReactFlowProvider><Inner /></ReactFlowProvider>;
}
