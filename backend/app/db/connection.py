from __future__ import annotations

from collections.abc import Generator

import psycopg
from psycopg.rows import dict_row

from app.config import Settings


def get_connection(settings: Settings) -> Generator[psycopg.Connection, None, None]:
    conn = psycopg.connect(settings.database_url, row_factory=dict_row)
    try:
        conn.execute("SET statement_timeout = %s", (f"{settings.statement_timeout_ms}ms",))
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
