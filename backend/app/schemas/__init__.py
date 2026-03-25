import json
from pathlib import Path

import jsonschema

_SCHEMA_PATH = Path(__file__).with_name("query_intent.schema.json")
_INTENT_SCHEMA = json.loads(_SCHEMA_PATH.read_text(encoding="utf-8"))


def get_intent_schema() -> dict:
    return _INTENT_SCHEMA


def validate_intent_payload(data: dict) -> None:
    jsonschema.validate(instance=data, schema=_INTENT_SCHEMA)
