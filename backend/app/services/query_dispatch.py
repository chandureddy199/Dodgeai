"""Central dispatcher: intent string → handler. No dynamic SQL."""

from __future__ import annotations

import psycopg

from app.exceptions import IntentValidationError
from app.schemas.models import QueryIntent
from app.services.query_handlers import HANDLERS
from app.services.query_types import QueryExecutionResult


def execute_intent(cur: psycopg.Cursor, intent: QueryIntent) -> QueryExecutionResult:
    fn = HANDLERS.get(intent.intent)
    if fn is None:
        raise IntentValidationError("UNKNOWN_INTENT", intent.intent)
    return fn(cur, intent)
