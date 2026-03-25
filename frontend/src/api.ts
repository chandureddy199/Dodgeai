const API = import.meta.env.VITE_API_URL ?? "http://127.0.0.1:8000";

export type QueryEnvelope = {
  schema_version: number;
  intent: unknown;
  result: {
    intent: string;
    data: unknown;
    highlight_node_ids: string[];
    data_confidence: "HIGH" | "MEDIUM" | "LOW";
    confidence_notes: string[];
    source: string;
    grounding: string;
  };
};

export async function fetchGraph(nodeId: string) {
  const u = new URL("/graph", API);
  u.searchParams.set("node_id", nodeId);
  const r = await fetch(u.toString());
  if (!r.ok) throw new Error(await r.text());
  return r.json() as Promise<{
    center: string;
    nodes: { id: string; kind: string; label: string }[];
    links: { source: string; target: string; edge_type: string }[];
  }>;
}

export async function fetchNode(nodeId: string) {
  const r = await fetch(`${API}/node/${encodeURIComponent(nodeId)}`);
  if (!r.ok) throw new Error(await r.text());
  return r.json();
}

export async function postQuery(body: unknown): Promise<QueryEnvelope> {
  const r = await fetch(`${API}/query`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  const text = await r.text();
  if (!r.ok) throw new Error(text);
  return JSON.parse(text) as QueryEnvelope;
}

export async function postNl(question: string): Promise<QueryEnvelope> {
  const r = await fetch(`${API}/query/nl`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question }),
  });
  const text = await r.text();
  if (!r.ok) throw new Error(text);
  return JSON.parse(text) as QueryEnvelope;
}
