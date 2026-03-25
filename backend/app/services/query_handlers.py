"""One handler per intent: parameterized SQL only, typed result + graph highlights."""

from __future__ import annotations

from typing import Any, Optional

import psycopg

from app.schemas.models import EntityRef, QueryIntent
from app.services import node_refs as nr
from app.services.query_types import QueryExecutionResult


def _uniq(ids: list[str | None]) -> tuple[str, ...]:
    seen: set[str] = set()
    out: list[str] = []
    for i in ids:
        if i and i not in seen:
            seen.add(i)
            out.append(i)
    return tuple(out)


def handle_top_products(cur: psycopg.Cursor, intent: QueryIntent) -> QueryExecutionResult:
    lim = intent.limit
    customer_id = intent.filters.get("customer_id")
    date_from = intent.filters.get("date_from")
    date_to = intent.filters.get("date_to")
    sql = """
        SELECT
          ii.product_id,
          SUM(ii.net_amount) AS billing_amount,
          COUNT(*) AS line_count
        FROM invoice_items ii
        JOIN invoice_headers ih ON ih.invoice_id = ii.invoice_id
        WHERE ih.is_cancelled = FALSE
          AND (%(c)s IS NULL OR ih.customer_id = %(c)s)
          AND (%(df)s IS NULL OR ih.billing_document_date >= %(df)s::date)
          AND (%(dt)s IS NULL OR ih.billing_document_date <= %(dt)s::date)
        GROUP BY ii.product_id
        ORDER BY billing_amount DESC NULLS LAST
        LIMIT %(lim)s
    """
    cur.execute(
        sql,
        {"c": customer_id, "df": date_from, "dt": date_to, "lim": lim},
    )
    rows = list(cur.fetchall())
    highlights = _uniq([nr.product(r.get("product_id")) for r in rows])
    return QueryExecutionResult(
        intent=intent.intent,
        data={"rows": rows},
        highlight_node_ids=highlights,
    )


def handle_top_customers(cur: psycopg.Cursor, intent: QueryIntent) -> QueryExecutionResult:
    lim = intent.limit
    date_from = intent.filters.get("date_from")
    date_to = intent.filters.get("date_to")
    sql = """
        SELECT
          ih.customer_id,
          SUM(ih.total_net_amount) AS order_value
        FROM invoice_headers ih
        WHERE ih.is_cancelled = FALSE
          AND ih.customer_id IS NOT NULL
          AND (%(df)s IS NULL OR ih.billing_document_date >= %(df)s::date)
          AND (%(dt)s IS NULL OR ih.billing_document_date <= %(dt)s::date)
        GROUP BY ih.customer_id
        ORDER BY order_value DESC NULLS LAST
        LIMIT %(lim)s
    """
    cur.execute(sql, {"df": date_from, "dt": date_to, "lim": lim})
    rows = list(cur.fetchall())
    highlights = _uniq([nr.customer(r.get("customer_id")) for r in rows])
    return QueryExecutionResult(
        intent=intent.intent,
        data={"rows": rows},
        highlight_node_ids=highlights,
    )


def handle_broken_flows(cur: psycopg.Cursor, intent: QueryIntent) -> QueryExecutionResult:
    kind = intent.filters["anomaly"]
    lim = intent.limit
    if kind == "delivered_not_invoiced":
        sql = """
            SELECT order_id, customer_id, is_delivered, is_invoiced, is_paid,
                   link_missing_delivery, link_missing_invoice, link_missing_payment
            FROM orders
            WHERE is_delivered AND NOT is_invoiced
            ORDER BY order_id
            LIMIT %s
        """
    else:
        sql = """
            SELECT order_id, customer_id, is_delivered, is_invoiced, is_paid,
                   link_missing_delivery, link_missing_invoice, link_missing_payment
            FROM orders
            WHERE is_invoiced AND NOT is_paid
            ORDER BY order_id
            LIMIT %s
        """
    cur.execute(sql, (lim,))
    rows = list(cur.fetchall())
    highlights: list[str | None] = []
    for r in rows:
        highlights.append(nr.order(r.get("order_id")))
        highlights.append(nr.customer(r.get("customer_id")))
    return QueryExecutionResult(
        intent=intent.intent,
        data={"anomaly": kind, "rows": rows},
        highlight_node_ids=_uniq(highlights),
    )


def _highlights_from_order_trace(
    order: Optional[dict[str, Any]],
    deliveries: list[dict[str, Any]],
    invoice_lines: list[dict[str, Any]],
    invoices: list[dict[str, Any]],
    payments: list[dict[str, Any]],
) -> tuple[str, ...]:
    h: list[str | None] = []
    if order:
        h.append(nr.order(order.get("order_id")))
        h.append(nr.customer(order.get("customer_id")))
    for d in deliveries:
        h.append(nr.delivery(d.get("delivery_id")))
        h.append(nr.product(d.get("product_id")))
    for line in invoice_lines:
        h.append(nr.invoice(line.get("invoice_id")))
        h.append(nr.product(line.get("product_id")))
    for inv in invoices:
        h.append(nr.invoice(inv.get("invoice_id")))
        h.append(nr.customer(inv.get("customer_id")))
        cc = inv.get("company_code")
        fy = inv.get("fiscal_year")
        ad = inv.get("accounting_document")
        if cc and fy and ad:
            h.append(nr.payment(str(cc), str(fy), str(ad)))
    for p in payments:
        if p.get("company_code") and p.get("fiscal_year") and p.get("accounting_document"):
            h.append(
                nr.payment(
                    str(p["company_code"]),
                    str(p["fiscal_year"]),
                    str(p["accounting_document"]),
                )
            )
    return _uniq(h)


def _trace_by_order(cur: psycopg.Cursor, eid: str) -> QueryExecutionResult:
    cur.execute("SELECT * FROM orders WHERE order_id = %s", (eid,))
    order = cur.fetchone()
    if not order:
        raise LookupError("order not found")
    cur.execute(
        """
        SELECT DISTINCT di.delivery_id, di.delivery_line, di.order_line, di.product_id
        FROM delivery_items di
        WHERE di.order_id = %s
        ORDER BY di.delivery_id, di.delivery_line
        """,
        (eid,),
    )
    deliveries = list(cur.fetchall())
    cur.execute(
        """
        SELECT DISTINCT ii.invoice_id, ii.line_no, ii.reference_delivery_id, ii.net_amount, ii.product_id
        FROM delivery_items di
        JOIN invoice_items ii ON ii.reference_delivery_id = di.delivery_id
        WHERE di.order_id = %s
        ORDER BY ii.invoice_id, ii.line_no
        """,
        (eid,),
    )
    invoice_lines = list(cur.fetchall())
    inv_ids = sorted({r["invoice_id"] for r in invoice_lines if r.get("invoice_id")})
    invoices: list[dict[str, Any]] = []
    payments: list[dict[str, Any]] = []
    if inv_ids:
        cur.execute(
            "SELECT * FROM invoice_headers WHERE invoice_id = ANY(%s)",
            (inv_ids,),
        )
        invoices = list(cur.fetchall())
        cur.execute(
            """
            SELECT p.*
            FROM invoice_headers ih
            JOIN payments p
              ON p.company_code = ih.company_code
             AND p.fiscal_year = ih.fiscal_year
             AND p.accounting_document = ih.accounting_document
            WHERE ih.invoice_id = ANY(%s)
            ORDER BY p.accounting_document, p.accounting_document_item
            """,
            (inv_ids,),
        )
        payments = list(cur.fetchall())
    data = {
        "anchor": {"kind": "order", "id": eid},
        "order": order,
        "delivery_items": deliveries,
        "invoice_lines": invoice_lines,
        "invoices": invoices,
        "payments": payments,
    }
    highlights = _highlights_from_order_trace(order, deliveries, invoice_lines, invoices, payments)
    return QueryExecutionResult(
        intent="trace.document_flow",
        data=data,
        highlight_node_ids=highlights,
    )


def handle_trace(cur: psycopg.Cursor, intent: QueryIntent) -> QueryExecutionResult:
    assert intent.entity is not None
    kind = intent.entity.kind
    eid = intent.entity.id

    if kind == "order":
        return _trace_by_order(cur, eid)

    if kind == "delivery":
        cur.execute("SELECT * FROM delivery_headers WHERE delivery_id = %s", (eid,))
        dh = cur.fetchone()
        if not dh:
            raise LookupError("delivery not found")
        cur.execute(
            "SELECT DISTINCT order_id FROM delivery_items WHERE delivery_id = %s AND order_id IS NOT NULL LIMIT 2",
            (eid,),
        )
        orders = [r["order_id"] for r in cur.fetchall()]
        if len(orders) != 1:
            return QueryExecutionResult(
                intent=intent.intent,
                data={
                    "anchor": {"kind": "delivery", "id": eid},
                    "delivery": dh,
                    "warning": "delivery does not resolve to exactly one order",
                    "candidate_orders": orders,
                },
                highlight_node_ids=_uniq([nr.delivery(eid), *[nr.order(o) for o in orders]]),
            )
        base = _trace_by_order(cur, orders[0])
        merged = dict(base.data)
        merged["trace_resolution"] = {"from": "delivery", "id": eid}
        return QueryExecutionResult(
            intent=base.intent,
            data=merged,
            highlight_node_ids=base.highlight_node_ids,
        )

    if kind == "invoice":
        cur.execute("SELECT * FROM invoice_headers WHERE invoice_id = %s", (eid,))
        inv = cur.fetchone()
        if not inv:
            raise LookupError("invoice not found")
        cur.execute(
            """
            SELECT DISTINCT di.order_id
            FROM invoice_items ii
            JOIN delivery_items di ON di.delivery_id = ii.reference_delivery_id
            WHERE ii.invoice_id = %s AND di.order_id IS NOT NULL
            LIMIT 2
            """,
            (eid,),
        )
        orders = [r["order_id"] for r in cur.fetchall()]
        if len(orders) != 1:
            return QueryExecutionResult(
                intent=intent.intent,
                data={
                    "anchor": {"kind": "invoice", "id": eid},
                    "invoice": inv,
                    "warning": "invoice does not resolve to exactly one order via deliveries",
                    "candidate_orders": orders,
                },
                highlight_node_ids=_uniq([nr.invoice(eid), *[nr.order(o) for o in orders]]),
            )
        base = _trace_by_order(cur, orders[0])
        merged = dict(base.data)
        merged["trace_resolution"] = {"from": "invoice", "id": eid}
        return QueryExecutionResult(
            intent=base.intent,
            data=merged,
            highlight_node_ids=base.highlight_node_ids,
        )

    if kind == "payment":
        parts = eid.split("|")
        if len(parts) != 3:
            raise ValueError("payment id must be company|fiscal_year|accounting_document")
        company, fy, doc = parts
        cur.execute(
            """
            SELECT ih.*
            FROM invoice_headers ih
            WHERE ih.company_code = %s AND ih.fiscal_year = %s AND ih.accounting_document = %s
            """,
            (company, fy, doc),
        )
        invs = list(cur.fetchall())
        cur.execute(
            """
            SELECT * FROM payments
            WHERE company_code = %s AND fiscal_year = %s AND accounting_document = %s
            ORDER BY accounting_document_item
            """,
            (company, fy, doc),
        )
        pays = list(cur.fetchall())
        if not invs:
            return QueryExecutionResult(
                intent=intent.intent,
                data={
                    "anchor": {"kind": "payment", "id": eid},
                    "payments": pays,
                    "warning": "no invoice header rows for this accounting document",
                },
                highlight_node_ids=_uniq([nr.payment(company, fy, doc)]),
            )
        inv_id = invs[0]["invoice_id"]
        sub = QueryIntent(
            version=1,
            intent="trace.document_flow",
            entity=EntityRef(kind="invoice", id=str(inv_id)),
            filters={},
            metrics=[],
            limit=1,
        )
        traced = handle_trace(cur, sub)
        merged = dict(traced.data)
        merged["payment_lines"] = pays
        merged["anchor"] = {"kind": "payment", "id": eid}
        ph = nr.payment(company, fy, doc)
        combined = _uniq(list(traced.highlight_node_ids) + ([ph] if ph else []))
        return QueryExecutionResult(
            intent=intent.intent,
            data=merged,
            highlight_node_ids=tuple(combined),
        )

    raise ValueError("unsupported trace anchor kind")


HANDLERS = {
    "aggregate.top_products_by_billing": handle_top_products,
    "aggregate.top_customers_by_revenue": handle_top_customers,
    "anomaly.broken_flows": handle_broken_flows,
    "trace.document_flow": handle_trace,
}
