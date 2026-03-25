from __future__ import annotations

import psycopg

from app.config import Settings
from app.schemas.models import QueryIntent
from app.services.guardrails import validate_and_parse_intent
from app.services.llm import nl_to_intent
from app.services.query_dispatch import execute_intent
from app.services.query_response import build_query_envelope


def run_nl(
    conn: psycopg.Connection,
    settings: Settings,
    question: str,
) -> tuple[QueryIntent, dict]:
    raw = nl_to_intent(question, settings)
    intent = validate_and_parse_intent(raw, settings)
    with conn.cursor() as cur:
        execution = execute_intent(cur, intent)
    return intent, build_query_envelope(intent, execution)
