from __future__ import annotations

import logging
from typing import Any

import psycopg
from fastapi import APIRouter, Body, Depends, HTTPException

from app.config import Settings, get_settings
from app.deps import get_db
from app.exceptions import IntentValidationError
from app.schemas.models import NaturalLanguageQuery
from app.services.guardrails import PUBLIC_REJECT_MESSAGE, validate_and_parse_intent
from app.services.nl import run_nl
from app.services.query_dispatch import execute_intent
from app.services.query_response import build_query_envelope

router = APIRouter(tags=["query"])
logger = logging.getLogger("o2c.query")


@router.post("/query")
def post_structured_query(
    body: dict[str, Any] = Body(...),
    conn: psycopg.Connection = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    try:
        intent = validate_and_parse_intent(body, settings)
        with conn.cursor() as cur:
            execution = execute_intent(cur, intent)
        return build_query_envelope(intent, execution)
    except IntentValidationError as e:
        logger.warning(
            "query rejected",
            extra={"code": e.code, "reason": e.reason, "path": "structured"},
        )
        raise HTTPException(
            status_code=400,
            detail={
                "code": e.code,
                "reason": e.reason,
                "message": PUBLIC_REJECT_MESSAGE,
            },
        ) from None
    except LookupError:
        raise HTTPException(status_code=404, detail="referenced document not found") from None
    except ValueError as e:
        logger.warning("query failed", extra={"reason": str(e)})
        raise HTTPException(
            status_code=400,
            detail={"code": "EXECUTION_ERROR", "reason": str(e), "message": PUBLIC_REJECT_MESSAGE},
        ) from None


@router.post("/query/nl")
def post_nl_query(
    body: NaturalLanguageQuery,
    conn: psycopg.Connection = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    try:
        _, envelope = run_nl(conn, settings, body.question)
        return envelope
    except IntentValidationError as e:
        logger.warning(
            "nl query rejected",
            extra={"code": e.code, "reason": e.reason, "path": "nl"},
        )
        raise HTTPException(
            status_code=400,
            detail={
                "code": e.code,
                "reason": e.reason,
                "message": PUBLIC_REJECT_MESSAGE,
            },
        ) from None
    except RuntimeError:
        raise HTTPException(status_code=503, detail="LLM is not configured (set OPENAI_API_KEY)") from None
    except LookupError:
        raise HTTPException(status_code=404, detail="referenced document not found") from None
    except ValueError as e:
        logger.warning("nl execution failed", extra={"reason": str(e)})
        raise HTTPException(
            status_code=400,
            detail={"code": "EXECUTION_ERROR", "reason": str(e), "message": PUBLIC_REJECT_MESSAGE},
        ) from None
