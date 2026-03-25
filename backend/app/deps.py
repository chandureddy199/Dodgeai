from __future__ import annotations

from collections.abc import Generator

import psycopg
from fastapi import Depends

from app.config import Settings, get_settings
from app.db.connection import get_connection


def get_db(settings: Settings = Depends(get_settings)) -> Generator[psycopg.Connection, None, None]:
    yield from get_connection(settings)
