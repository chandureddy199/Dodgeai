from __future__ import annotations

import os
from contextlib import contextmanager

import psycopg


def connect():
    dsn = os.environ.get("DATABASE_URL")
    if not dsn:
        raise RuntimeError("DATABASE_URL is not set")
    return psycopg.connect(dsn)


@contextmanager
def transaction():
    conn = connect()
    try:
        with conn.transaction():
            yield conn
    finally:
        conn.close()
