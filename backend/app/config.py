from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache
from typing import Optional


@dataclass(frozen=True)
class Settings:
    database_url: str
    openai_api_key: Optional[str]
    openai_model: str
    statement_timeout_ms: int
    max_query_rows: int


@lru_cache
def get_settings() -> Settings:
    return Settings(
        database_url=os.environ["DATABASE_URL"],
        openai_api_key=os.environ.get("OPENAI_API_KEY"),
        openai_model=os.environ.get("OPENAI_MODEL", "gpt-4o-mini"),
        statement_timeout_ms=int(os.environ.get("STATEMENT_TIMEOUT_MS", "8000")),
        max_query_rows=int(os.environ.get("MAX_QUERY_ROWS", "500")),
    )
