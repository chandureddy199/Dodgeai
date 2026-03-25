"""Deterministic API envelope: intent + DB payload + graph highlights + data confidence."""

from __future__ import annotations

from app.schemas.models import QueryIntent
from app.services.query_confidence import assess_data_confidence
from app.services.query_types import QueryExecutionResult


def build_query_envelope(intent: QueryIntent, execution: QueryExecutionResult) -> dict:
    """All quantitative fields live under result.data (SQL-derived)."""
    level, notes = assess_data_confidence(execution)
    return {
        "schema_version": 1,
        "intent": intent.model_dump(),
        "result": {
            "intent": execution.intent,
            "data": execution.data,
            "highlight_node_ids": list(execution.highlight_node_ids),
            "data_confidence": level,
            "confidence_notes": list(notes),
            "source": "postgres",
            "grounding": (
                "All facts in result.data come from parameterized SELECTs; no LLM numerics. "
                "data_confidence describes join directness and path ambiguity, not statistical certainty."
            ),
        },
    }
