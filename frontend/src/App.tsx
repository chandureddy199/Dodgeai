import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import ForceGraph2D from "react-force-graph-2d";
import { fetchGraph, fetchNode, postNl, postQuery, type QueryEnvelope } from "./api";
import "./App.css";

const API_BASE = import.meta.env.VITE_API_URL ?? "http://127.0.0.1:8000";

const DEFAULT_SEED = "order:740506";

const DEFAULT_STRUCTURED = `{
  "version": 1,
  "intent": "aggregate.top_products_by_billing",
  "entity": null,
  "filters": {},
  "metrics": ["billing_amount"],
  "limit": 10
}`;

export function App() {
  const [seed, setSeed] = useState(DEFAULT_SEED);
  const [graph, setGraph] = useState<{
    nodes: { id: string; kind: string; label: string }[];
    links: { source: string; target: string; edge_type: string }[];
  } | null>(null);
  const [meta, setMeta] = useState<unknown>(null);
  const [chat, setChat] = useState("");
  const [structured, setStructured] = useState(DEFAULT_STRUCTURED);
  const [out, setOut] = useState<string>("");
  const [err, setErr] = useState<string>("");
  const [highlightIds, setHighlightIds] = useState<Set<string>>(new Set());
  const [graphLoading, setGraphLoading] = useState(true);
  const [queryBusy, setQueryBusy] = useState(false);
  const [apiHealth, setApiHealth] = useState<"checking" | "ok" | "error">("checking");
  const prevApiHealth = useRef<"checking" | "ok" | "error">("checking");

  const checkHealth = useCallback(async () => {
    try {
      const r = await fetch(`${API_BASE}/health`, { method: "GET" });
      setApiHealth(r.ok ? "ok" : "error");
    } catch {
      setApiHealth("error");
    }
  }, []);

  useEffect(() => {
    checkHealth();
    const id = window.setInterval(checkHealth, 15000);
    return () => window.clearInterval(id);
  }, [checkHealth]);

  const loadGraph = useCallback(async (nodeId: string) => {
    setErr("");
    setGraphLoading(true);
    try {
      const g = await fetchGraph(nodeId);
      setGraph({ nodes: g.nodes, links: g.links });
    } catch (e) {
      setErr(friendlyFetchError(e));
      setGraph(null);
    } finally {
      setGraphLoading(false);
    }
  }, []);

  useEffect(() => {
    loadGraph(DEFAULT_SEED);
  }, [loadGraph]);

  /** If the API was down and comes back, clear stale "Failed to fetch" and reload the graph. */
  useEffect(() => {
    const prev = prevApiHealth.current;
    prevApiHealth.current = apiHealth;
    if (prev === "error" && apiHealth === "ok") {
      void loadGraph(seed);
    }
  }, [apiHealth, loadGraph, seed]);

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

  const runNl = async () => {
    setErr("");
    setQueryBusy(true);
    try {
      const env = await postNl(chat);
      setOut(JSON.stringify(env, null, 2));
      applyHighlights(env);
    } catch (e) {
      setErr(friendlyFetchError(e));
    } finally {
      setQueryBusy(false);
    }
  };

  const runStructured = async () => {
    setErr("");
    setQueryBusy(true);
    try {
      const parsed = JSON.parse(structured) as unknown;
      const env = await postQuery(parsed);
      setOut(JSON.stringify(env, null, 2));
      applyHighlights(env);
    } catch (e) {
      if (e instanceof SyntaxError) {
        setErr(`Invalid JSON: ${e.message}`);
      } else {
        setErr(friendlyFetchError(e));
      }
    } finally {
      setQueryBusy(false);
    }
  };

  const hasGraph = fgData.nodes.length > 0;

  return (
    <div className="app-shell">
      <div className="graph-column">
        <div className="graph-toolbar">
          <div className="toolbar-brand">
            <strong>O2C Graph</strong>
            <span>Explorer</span>
          </div>
          <div className="field-seed">
            <label htmlFor="seed-input">Seed node</label>
            <input
              id="seed-input"
              value={seed}
              onChange={(e) => setSeed(e.target.value)}
              placeholder="order:123"
              autoComplete="off"
              spellCheck={false}
            />
          </div>
          <button
            type="button"
            className="btn btn-primary"
            onClick={() => loadGraph(seed)}
            disabled={graphLoading}
          >
            {graphLoading ? "Loading…" : "Load graph"}
          </button>
          {highlightIds.size > 0 ? (
            <span className="hint-pill">{highlightIds.size} highlighted from query</span>
          ) : null}
          <span
            className={`api-pill ${apiHealth === "ok" ? "ok" : apiHealth === "error" ? "err" : "pending"}`}
            title={`API base: ${API_BASE}`}
          >
            {apiHealth === "ok" ? "API online" : apiHealth === "error" ? "API unreachable" : "…"}
          </span>
        </div>

        <div className="graph-host">
          {graphLoading ? (
            <div className="graph-loading" aria-busy="true">
              <div className="spinner" />
            </div>
          ) : null}
          {hasGraph ? (
            <ForceGraph2D
              graphData={fgData}
              nodeLabel="id"
              linkLabel="edge_type"
              backgroundColor="rgba(15,20,25,0)"
              nodeRelSize={5}
              linkWidth={1}
              linkColor={() => "rgba(148,163,184,0.35)"}
              nodeColor={(n: { __hl?: boolean }) => (n.__hl ? "#f472b6" : "#5eead4")}
              onNodeClick={(n) => {
                const id = String((n as { id?: string | number }).id ?? "");
                if (!id) return;
                setSeed(id);
                setErr("");
                void fetchNode(id).then(setMeta).catch((e) => setErr(friendlyFetchError(e)));
                void loadGraph(id);
              }}
            />
          ) : (
            !graphLoading && (
              <div className="graph-empty">
                <p className="empty-title">No graph to display</p>
                <p>
                  {apiHealth === "error"
                    ? "The API is not responding. Start the backend (uvicorn) and confirm the URL matches the app config."
                    : "Try another seed ID, or load data into Postgres and run ingest."}
                </p>
              </div>
            )
          )}
        </div>
      </div>

      <aside className="sidebar">
        <div className="sidebar-scroll">
          {err ? (
            <div className="alert-banner" role="alert">
              <div>
                <strong>Request failed</strong>
                {err.includes("fetch") || err.includes("Failed to fetch") ? (
                  <span>
                    {" "}
                    <span className="err-inline">{err}</span> — Is the API running at <code>{API_BASE}</code>? From{" "}
                    <code>backend/</code>, run{" "}
                    <code>uvicorn app.main:app --reload --port 8000</code>.
                  </span>
                ) : (
                  <span> {err}</span>
                )}
              </div>
            </div>
          ) : null}

          <div className="panel">
            <div className="panel-header">Node detail</div>
            <div className="panel-body">
              <pre className={meta ? "has-data" : ""}>
                {meta ? JSON.stringify(meta, null, 2) : "Click a node in the graph to load /node/{id}"}
              </pre>
            </div>
          </div>

          <div className="stack-gap">
            <div>
              <div className="section-label">Natural language → POST /query/nl</div>
              <textarea
                className="app-textarea"
                value={chat}
                onChange={(e) => setChat(e.target.value)}
                placeholder='e.g. "Top 10 products by billed amount"'
              />
              <button
                type="button"
                className="btn btn-primary btn-block"
                onClick={() => runNl()}
                disabled={queryBusy}
              >
                {queryBusy ? "Sending…" : "Send question"}
              </button>
            </div>

            <div>
              <div className="section-label">Structured intent → POST /query</div>
              <textarea
                className="app-textarea mono"
                value={structured}
                onChange={(e) => setStructured(e.target.value)}
                spellCheck={false}
              />
              <button
                type="button"
                className="btn btn-primary btn-block"
                onClick={() => runStructured()}
                disabled={queryBusy}
              >
                {queryBusy ? "Running…" : "Run JSON"}
              </button>
            </div>

            <div className="output-panel">
              <div className="section-label">Response</div>
              <pre>{out || "—"}</pre>
            </div>
          </div>
        </div>
      </aside>
    </div>
  );
}

function friendlyFetchError(e: unknown): string {
  if (e instanceof Error) return e.message;
  return String(e);
}
