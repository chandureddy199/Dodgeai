import { useCallback, useEffect, useMemo, useState } from "react";
import ForceGraph2D from "react-force-graph-2d";
import { fetchGraph, fetchNode, postNl, postQuery, type QueryEnvelope } from "./api";

const DEFAULT_SEED = "order:740506";

export function App() {
  const [seed, setSeed] = useState(DEFAULT_SEED);
  const [graph, setGraph] = useState<{
    nodes: { id: string; kind: string; label: string }[];
    links: { source: string; target: string; edge_type: string }[];
  } | null>(null);
  const [meta, setMeta] = useState<unknown>(null);
  const [chat, setChat] = useState("");
  const [out, setOut] = useState<string>("");
  const [err, setErr] = useState<string>("");
  const [highlightIds, setHighlightIds] = useState<Set<string>>(new Set());

  const load = useCallback(async () => {
    setErr("");
    const g = await fetchGraph(seed);
    setGraph({ nodes: g.nodes, links: g.links });
  }, [seed]);

  useEffect(() => {
    load().catch((e) => setErr(String(e)));
  }, [load]);

  const applyHighlights = useCallback((env: QueryEnvelope) => {
    const ids = env.result?.highlight_node_ids ?? [];
    setHighlightIds(new Set(ids));
  }, []);

  const fgData = useMemo(() => {
    if (!graph) return { nodes: [], links: [] };
    return {
      nodes: graph.nodes.map((n) => ({
        ...n,
        __hl: highlightIds.has(n.id),
      })),
      links: graph.links.map((l) => ({
        ...l,
        source: l.source,
        target: l.target,
      })),
    };
  }, [graph, highlightIds]);

  return (
    <div style={{ display: "flex", height: "100vh", fontFamily: "system-ui, sans-serif" }}>
      <div style={{ flex: 1, position: "relative", borderRight: "1px solid #ddd" }}>
        <div style={{ padding: 8, display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
          <label>
            seed{" "}
            <input value={seed} onChange={(e) => setSeed(e.target.value)} size={28} />
          </label>
          <button type="button" onClick={() => load().catch((e) => setErr(String(e)))}>
            Load / refresh
          </button>
          {highlightIds.size > 0 ? (
            <span style={{ fontSize: 12, color: "#555" }}>Highlighted: {highlightIds.size} nodes (from last query)</span>
          ) : null}
        </div>
        {fgData.nodes.length ? (
          <ForceGraph2D
            graphData={fgData}
            nodeLabel="id"
            linkLabel="edge_type"
            nodeColor={(n: { __hl?: boolean }) => (n.__hl ? "#c62828" : "#546e7a")}
            onNodeClick={(n: any) => {
              const id = n.id as string;
              setSeed(id);
              fetchNode(id)
                .then(setMeta)
                .catch((e) => setErr(String(e)));
            }}
          />
        ) : (
          <div style={{ padding: 12 }}>No graph data. Check API + seed id.</div>
        )}
      </div>
      <div style={{ width: 420, display: "flex", flexDirection: "column" }}>
        <div style={{ padding: 8, borderBottom: "1px solid #eee" }}>
          <div style={{ fontWeight: 600 }}>Node</div>
          <pre style={{ whiteSpace: "pre-wrap", fontSize: 12, maxHeight: "35vh", overflow: "auto" }}>
            {meta ? JSON.stringify(meta, null, 2) : "Click a node (or load) to fetch /node/{id}"}
          </pre>
        </div>
        <div style={{ padding: 8, flex: 1, display: "flex", flexDirection: "column", gap: 8 }}>
          <div style={{ fontWeight: 600 }}>Chat → /query/nl</div>
          <textarea
            style={{ width: "100%", minHeight: 90 }}
            value={chat}
            onChange={(e) => setChat(e.target.value)}
            placeholder='Example: "Top 10 products by billed amount"'
          />
          <button
            type="button"
            onClick={() => {
              setErr("");
              postNl(chat)
                .then((env) => {
                  setOut(JSON.stringify(env, null, 2));
                  applyHighlights(env);
                })
                .catch((e) => setErr(String(e)));
            }}
          >
            Send (NL)
          </button>
          <div style={{ fontWeight: 600 }}>Structured → /query</div>
          <textarea
            style={{ width: "100%", minHeight: 120, fontFamily: "monospace", fontSize: 12 }}
            defaultValue={`{
  "version": 1,
  "intent": "aggregate.top_products_by_billing",
  "entity": null,
  "filters": {},
  "metrics": ["billing_amount"],
  "limit": 10
}`}
            id="structured"
          />
          <button
            type="button"
            onClick={() => {
              setErr("");
              const raw = (document.getElementById("structured") as HTMLTextAreaElement).value;
              postQuery(JSON.parse(raw))
                .then((env) => {
                  setOut(JSON.stringify(env, null, 2));
                  applyHighlights(env);
                })
                .catch((e) => setErr(String(e)));
            }}
          >
            Run JSON
          </button>
          <div style={{ fontWeight: 600 }}>Output</div>
          <pre style={{ whiteSpace: "pre-wrap", fontSize: 12, flex: 1, overflow: "auto" }}>{out}</pre>
          {err ? <pre style={{ color: "crimson", fontSize: 12 }}>{err}</pre> : null}
        </div>
      </div>
    </div>
  );
}
