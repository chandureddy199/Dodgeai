"""OpenAI wrapper: natural language → strict JSON intent only (no SQL)."""

from __future__ import annotations

import json
import re
from typing import Any

import httpx

from app.config import Settings

SYSTEM_PROMPT = """You map user questions to a single JSON object that matches the O2C query schema.
Rules:
- Output VALID JSON ONLY. No markdown fences. No commentary.
- Never invent entity ids. If the user does not supply an id, set entity to null and choose an aggregate/anomaly intent instead.
- Allowed intents:
  - aggregate.top_products_by_billing
  - aggregate.top_customers_by_revenue
  - trace.document_flow  (requires entity.kind + entity.id)
  - anomaly.broken_flows (requires filters.anomaly)
- version must always be 1.
- limit must be between 1 and 500.
- metrics may be empty; when used only include: billing_amount, order_value, payment_amount, line_count.
- filters keys allowed: customer_id, date_from, date_to, anomaly, currency.
- anomaly must be one of: delivered_not_invoiced, invoiced_not_paid.
- For payment anchors use id format: COMPANY|FISCAL_YEAR|ACCOUNTING_DOC (example: ABCD|2025|9400000220).
"""


def _extract_json_object(text: str) -> dict[str, Any]:
    text = text.strip()
    m = re.search(r"\{[\s\S]*\}\s*$", text)
    if not m:
        raise ValueError("no json object in model output")
    return json.loads(m.group(0))


def nl_to_intent(question: str, settings: Settings) -> dict[str, Any]:
    if not settings.openai_api_key:
        raise RuntimeError("OPENAI_API_KEY is not configured")
    payload = {
        "model": settings.openai_model,
        "temperature": 0,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {
                "role": "user",
                "content": (
                    "Schema (illustrative):\n"
                    + json.dumps(
                        {
                            "version": 1,
                            "intent": "aggregate.top_products_by_billing",
                            "entity": None,
                            "filters": {},
                            "metrics": ["billing_amount"],
                            "limit": 20,
                        }
                    )
                    + "\nQuestion:\n"
                    + question
                ),
            },
        ],
    }
    headers = {"Authorization": f"Bearer {settings.openai_api_key}"}
    with httpx.Client(timeout=30.0) as client:
        r = client.post("https://api.openai.com/v1/chat/completions", headers=headers, json=payload)
        try:
            r.raise_for_status()
        except httpx.HTTPStatusError as e:
            raise ValueError(f"OpenAI HTTP error: {e.response.status_code}") from e
        data = r.json()
    content = data["choices"][0]["message"]["content"]
    try:
        return json.loads(content)
    except json.JSONDecodeError:
        return _extract_json_object(content)
