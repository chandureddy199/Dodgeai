"""
Data confidence: explicit signal for how directly the result maps to joined ERP facts.

HIGH   — Straight joins; no ambiguity flags in payload.
MEDIUM — Inferred anchors, partial paths, or anomaly queries (gaps are the point).
LOW    — Ambiguous resolution, warnings, or missing header joins.
"""

from __future__ import annotations

from typing import Any, Literal

from app.services.query_types import QueryExecutionResult

ConfidenceLevel = Literal["HIGH", "MEDIUM", "LOW"]


def assess_data_confidence(execution: QueryExecutionResult) -> tuple[ConfidenceLevel, tuple[str, ...]]:
    intent = execution.intent
    data: dict[str, Any] = execution.data

    if intent == "aggregate.top_products_by_billing" or intent == "aggregate.top_customers_by_revenue":
        return (
            "HIGH",
            (
                "Aggregates use parameterized joins on billing tables (invoice lines/headers); "
                "amounts are as stored for non-cancelled billing documents.",
            ),
        )

    if intent == "anomaly.broken_flows":
        return (
            "MEDIUM",
            (
                "Rows are orders matching derived lifecycle flags; the query is intentionally "
                "about exceptions, not a complete happy-path trace.",
            ),
        )

    if intent == "trace.document_flow":
        return _confidence_trace(data)

    return (
        "MEDIUM",
        ("Intent not classified for confidence; defaulting to MEDIUM.",),
    )


def _confidence_trace(data: dict[str, Any]) -> tuple[ConfidenceLevel, tuple[str, ...]]:
    if data.get("warning"):
        w = str(data.get("warning", ""))
        return (
            "LOW",
            (
                f"Path not uniquely resolved or billing header missing: {w}",
                "Review candidate_orders or payments; do not treat as a single definitive chain.",
            ),
        )

    tr = data.get("trace_resolution")
    if isinstance(tr, dict) and tr.get("from") and tr.get("id") is not None:
        return (
            "MEDIUM",
            (
                f"Trace expanded after resolving {tr['from']}:{tr['id']} to a single order; "
                "joins are direct but the entry point was inferred.",
            ),
        )

    order = data.get("order")
    if not isinstance(order, dict):
        return ("LOW", ("Trace payload missing order row; cannot assess lifecycle completeness.",))

    anchor = data.get("anchor") if isinstance(data.get("anchor"), dict) else {}
    anchor_kind = anchor.get("kind")

    # Payment-anchored trace: invoice chain is still joined, but the user did not start from order.
    if anchor_kind == "payment":
        return (
            "MEDIUM",
            (
                "Trace reached via FI payment key → invoice → order; payment anchor is not a sales-document id.",
            ),
        )

    lmd = bool(order.get("link_missing_delivery"))
    lmi = bool(order.get("link_missing_invoice"))
    lmp = bool(order.get("link_missing_payment"))

    if lmd or lmi or lmp:
        parts = []
        if lmd:
            parts.append("link_missing_delivery")
        if lmi:
            parts.append("link_missing_invoice")
        if lmp:
            parts.append("link_missing_payment")
        return (
            "MEDIUM",
            (
                "Order row flags indicate gaps versus a full O2C chain: " + ", ".join(parts) + ".",
                "Facts returned are still grounded in stored rows; the lifecycle is incomplete.",
            ),
        )

    deliveries = data.get("delivery_items") or []
    invoice_lines = data.get("invoice_lines") or []
    if not deliveries and not invoice_lines:
        return (
            "MEDIUM",
            (
                "No delivery or billing line rows returned for this order; may be extract gap or timing.",
            ),
        )

    return (
        "HIGH",
        (
            "Trace built from order → delivery items → invoice items → headers → payments using keyed joins; "
            "no missing-link flags on the order row.",
        ),
    )
