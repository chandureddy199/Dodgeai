# System design (interview notes)

## Design principle

**Correctness and observability beat flexibility.** In ERP, a wrong number or a hidden ambiguity destroys trust faster than a narrow API. We surface uncertainty; we do not invent a single story when the data supports several or none.

---

## Why ambiguity is visible (not flattened)

### Limitation: traces are not always unique

**What:** One delivery can relate to multiple orders, billing can split, FI clearing keys do not always mirror SD documents 1:1.

**Why acceptable for v1:** Shipping a “best guess” chain would be fast to demo and expensive to defend. Returning `warning`, `candidate_orders`, and `data_confidence: LOW` makes the limitation operational: support and engineering see the same signal.

**Production evolution:** Business rules for tie-breaking (priority customer, latest order, org-specific keys) live in **policy tables** and versioned resolvers—still emitted as explicit fields, not silent defaults.

### Limitation: `graph_edges` is derived

**What:** Neighborhoods are rebuilt from relational joins; drift happens if rebuild is skipped.

**Why acceptable for v1:** One ingestion pipeline, one rebuild step—easy to reason about. Graph DB would duplicate the same truth unless kept in sync.

**Production evolution:** Incremental edge maintenance or materialized neighbors; ingest job emits **row counts + hash** so partial loads fail loudly.

### Limitation: LLM only proposes JSON

**What:** Natural language coverage is bounded by the intent vocabulary.

**Why acceptable for v1:** Prevents SQL injection and hallucinated aggregates. Failure mode is rejection, not wrong execution.

**Production evolution:** Intent catalog per tenant; optional “suggest intent” UI; still no free-text SQL.

### Limitation: Aggregates are billing-centric

**What:** Top products/customers use posted billing, not margin or COGS.

**Why acceptable for v1:** Matches extract shape and audit trail for revenue questions.

**Production evolution:** Separate intents with explicit cost joins and **separate confidence rules**—never overload one intent with hidden semantics.

---

## Why ERP data is messy

Integrations, partial replication, timing (delivery before billing), and master-data churn mean **keys align statistically, not absolutely**. Any system that assumes a single global key space for O2C is lying eventually.

---

## Why hiding ambiguity is dangerous

Users make finance and fulfillment decisions. A UI that always shows one chain teaches a false mental model; when reality diverges, they blame the tool—or worse, act on it. **Explicit ambiguity is cheaper than silent wrong.**

---

## How this system exposes uncertainty safely

- **Structured rejects:** `detail.code` + `detail.reason` (logs) + stable `message` (clients).
- **Trace warnings:** Non-unique resolution returns candidates, not a picked winner.
- **`data_confidence`:** HIGH / MEDIUM / LOW with `confidence_notes`—describes join directness and path ambiguity, not p-values.
- **Derived flags:** `link_missing_*` on orders materialize “we could not join this step” instead of inferring it away.

---

## Trust

Trust comes from **alignment between what the user asked, what the database can support, and what we say we did**. Numbers only appear under `result.data` from executed `SELECT`s; confidence explains *how hard* we had to work to get there. When we are unsure, we say so in the same payload.

---

## Postgres graph vs Neo4j (sharp)

- **Operations:** One database to secure, backup, migrate, and tune—non-negotiable for a small team.
- **Consistency:** Relational ERP extracts already fit rows and FK-shaped joins; `graph_edges` is a **cacheable view** of that truth, not a second source.
- **Iteration:** New questions become new **intent handlers** and indexes, not schema churn in two stores.
- **When to switch:** You need frequent ad-hoc multi-hop graph algorithms (community, variable-depth pattern mining) *across* constantly changing relationship types, and the team will own **sync + dual writes**. Until then, Postgres + intents wins.

---

## Debugging (practical)

### 1. Graph shows incorrect relationships

**First:** Compare `graph_edges` to a direct join query for one node pair. **Logs/metrics:** ingest `run_id`, `rebuild_graph_edges` duration, row counts. **Likely cause:** stale edges after ingest or bad key normalization in loaders.

### 2. Query results look inconsistent

**First:** Same filters in `psql` against base tables vs API. **Logs:** `o2c.query` rejections, `statement_timeout`. **Likely cause:** cancelled billing not filtered, date filter semantics, or derived flags not refreshed after partial ingest.

### 3. LLM keeps producing invalid JSON

**First:** Log raw model output (redacted) and the **JSON Schema** error path. **Metrics:** NL 400 rate by `detail.code`. **Likely cause:** prompt drift, temperature &gt; 0, or schema change without updating examples / `response_format`.

### 4. Missing links in lifecycle trace

**First:** `orders.link_missing_*` and raw `delivery_items` / `invoice_items` for that order. **Logs:** ingest errors per file. **Likely cause:** extract gap, reference keys not in another table, or line-key mismatch (normalized in ingest).

---

## Next five production items (high impact, realistic)

1. **Composite indexes** matching hot intents: `(billing_document_date)`, `(product_id)` on `invoice_items`, plus `EXPLAIN` baselines in CI.
2. **Ingestion manifest:** checksum per source folder, row counts, and **fail closed** if counts drop unexpectedly.
3. **Request correlation ID** on every API response header for log stitching.
4. **Read-only DB role** for the API; migrations separate from runtime.
5. **Golden-query fixtures:** pinned intents + expected row hashes on a scrubbed DB for regression.

---

## `data_confidence` field

| Level | Meaning |
|-------|---------|
| HIGH | Direct joins on authoritative keys; no ambiguity flags in this payload. |
| MEDIUM | Inferred anchor (e.g. invoice→order), anomaly query (gaps are the subject), or known partial path. |
| LOW | Multiple candidates, explicit `warning`, or missing billing header for a FI key. |

**Why it helps:** Users and auditors see **honesty in-band**. A LOW result is still “grounded” (SQL-derived); it is not “wrong,” it is **not pretending to be the only interpretation**.
