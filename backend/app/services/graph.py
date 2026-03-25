from __future__ import annotations

from typing import Any, Optional

import psycopg

from app.services.nodeid import compose_node_id, parse_node_id


def _row(cur: psycopg.Cursor, sql: str, params: tuple[Any, ...]) -> Optional[dict[str, Any]]:
    cur.execute(sql, params)
    return cur.fetchone()


def fetch_node(cur: psycopg.Cursor, typed_id: str) -> dict[str, Any]:
    kind, raw_id = parse_node_id(typed_id)
    if kind == "customer":
        r = _row(cur, "SELECT * FROM customers WHERE customer_id = %s", (raw_id,))
    elif kind == "order":
        r = _row(cur, "SELECT * FROM orders WHERE order_id = %s", (raw_id,))
    elif kind == "delivery":
        r = _row(cur, "SELECT * FROM delivery_headers WHERE delivery_id = %s", (raw_id,))
    elif kind == "invoice":
        r = _row(cur, "SELECT * FROM invoice_headers WHERE invoice_id = %s", (raw_id,))
    elif kind == "product":
        r = _row(cur, "SELECT * FROM products WHERE product_id = %s", (raw_id,))
    elif kind == "payment":
        parts = raw_id.split("|")
        if len(parts) != 3:
            raise ValueError("invalid payment id")
        company, fy, doc = parts
        cur.execute(
            """
            SELECT * FROM payments
            WHERE company_code = %s AND fiscal_year = %s AND accounting_document = %s
            ORDER BY accounting_document_item
            """,
            (company, fy, doc),
        )
        lines = list(cur.fetchall())
        if not lines:
            raise LookupError("node not found")
        r = {"lines": lines}
    elif kind == "address":
        cust, _, addr = raw_id.partition(":")
        if not cust or not addr:
            raise ValueError("invalid address id")
        r = _row(
            cur,
            "SELECT * FROM addresses WHERE customer_id = %s AND (address_id = %s OR id::text = %s) LIMIT 1",
            (cust, addr, addr),
        )
    else:
        raise ValueError("unknown node kind")
    if not r:
        raise LookupError("node not found")
    return {"id": typed_id, "kind": kind, "data": r}


def fetch_neighbors(cur: psycopg.Cursor, typed_id: str) -> dict[str, Any]:
    kind, raw_id = parse_node_id(typed_id)
    cur.execute(
        "SELECT * FROM expand_graph_neighbors(%s, %s)",
        (kind, raw_id),
    )
    edges = cur.fetchall()
    nodes: dict[str, dict[str, Any]] = {}
    links: list[dict[str, str]] = []

    center = compose_node_id(kind, raw_id)
    nodes[center] = {"id": center, "kind": kind, "label": raw_id}

    for e in edges:
        s = compose_node_id(e["src_type"], e["src_id"])
        t = compose_node_id(e["dst_type"], e["dst_id"])
        if s not in nodes:
            nodes[s] = {"id": s, "kind": e["src_type"], "label": e["src_id"]}
        if t not in nodes:
            nodes[t] = {"id": t, "kind": e["dst_type"], "label": e["dst_id"]}
        links.append({"source": s, "target": t, "edge_type": e["edge_type"]})

    return {"center": center, "nodes": list(nodes.values()), "links": links}
