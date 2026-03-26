from __future__ import annotations

from collections.abc import Generator

import psycopg
from psycopg.rows import dict_row

from app.config import Settings


def get_connection(settings: Settings) -> Generator[psycopg.Connection, None, None]:
    conn = psycopg.connect(settings.database_url, row_factory=dict_row)
    try:
        # SET does not accept server-side parameters ($1); use a validated integer (milliseconds).
        ms = int(settings.statement_timeout_ms)
        conn.execute(f"SET statement_timeout = {ms}")
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
