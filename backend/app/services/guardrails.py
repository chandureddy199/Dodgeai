"""Deterministic validation: JSON Schema → Pydantic → semantic rules. No LLM."""

from __future__ import annotations

import logging
from typing import Any

import jsonschema
from pydantic import ValidationError as PydanticValidationError

from app.config import Settings
from app.exceptions import IntentValidationError
from app.schemas import validate_intent_payload
from app.schemas.models import QueryIntent

logger = logging.getLogger("o2c.query")

# Client-safe copy; logs carry the precise reason.
PUBLIC_REJECT_MESSAGE = "This system only supports ERP dataset queries."

_ALLOWED_FILTER_KEYS = frozenset({"customer_id", "date_from", "date_to", "anomaly", "currency"})


def _format_jsonschema_error(err: jsonschema.ValidationError) -> str:
    parts = list(err.absolute_path)
    loc = ".".join(str(p) for p in parts) if parts else "(root)"
    return f"{loc}: {err.message}"


def validate_and_parse_intent(raw: dict[str, Any], settings: Settings) -> QueryIntent:
    """
    Strict pipeline. Raises IntentValidationError with machine-readable code + detail for logs.
    """
    if not isinstance(raw, dict):
        raise IntentValidationError("BODY_NOT_OBJECT", "request body must be a JSON object")

    try:
        validate_intent_payload(raw)
    except jsonschema.ValidationError as e:
        reason = _format_jsonschema_error(e)
        logger.warning("intent rejected: schema", extra={"code": "JSONSCHEMA", "reason": reason})
        raise IntentValidationError("JSONSCHEMA_INVALID", reason) from e

    try:
        model = QueryIntent.model_validate(raw)
    except PydanticValidationError as e:
        reason = e.errors().__repr__()
        logger.warning("intent rejected: pydantic", extra={"code": "PYDANTIC", "reason": reason})
        raise IntentValidationError("PYDANTIC_INVALID", str(e)) from e

    if model.limit > settings.max_query_rows:
        logger.warning(
            "intent rejected: limit",
            extra={"code": "LIMIT", "limit": model.limit, "cap": settings.max_query_rows},
        )
        raise IntentValidationError(
            "LIMIT_EXCEEDS_CAP",
            f"limit {model.limit} exceeds max_query_rows {settings.max_query_rows}",
        )

    for k in model.filters.keys():
        if k not in _ALLOWED_FILTER_KEYS:
            logger.warning("intent rejected: filter key", extra={"key": k})
            raise IntentValidationError("FILTER_KEY_NOT_ALLOWED", f"unknown filter key: {k}")

    _validate_intent_semantics(model)

    return model


def _validate_intent_semantics(model: QueryIntent) -> None:
    """Per-intent contracts (things JSON Schema cannot express cleanly)."""
    name = model.intent

    if name.startswith("aggregate."):
        if model.entity is not None:
            raise IntentValidationError(
                "AGGREGATE_ENTITY_FORBIDDEN",
                "aggregate intents require entity to be null",
            )

    if name == "anomaly.broken_flows":
        a = model.filters.get("anomaly")
        if a not in ("delivered_not_invoiced", "invoiced_not_paid"):
            raise IntentValidationError(
                "ANOMALY_FILTER_REQUIRED",
                "filters.anomaly must be delivered_not_invoiced or invoiced_not_paid",
            )
        if model.entity is not None:
            raise IntentValidationError(
                "ANOMALY_ENTITY_FORBIDDEN",
                "anomaly.broken_flows requires entity to be null",
            )

    if name == "trace.document_flow":
        if model.entity is None:
            raise IntentValidationError(
                "TRACE_ENTITY_REQUIRED",
                "trace.document_flow requires entity.kind and entity.id",
            )
