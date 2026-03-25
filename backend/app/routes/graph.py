from __future__ import annotations

import psycopg
from fastapi import APIRouter, Depends, HTTPException, Query

from app.deps import get_db
from app.services import graph as graph_service

router = APIRouter(tags=["graph"])


@router.get("/node/{node_id:path}")
def get_node(
    node_id: str,
    conn: psycopg.Connection = Depends(get_db),
):
    try:
        with conn.cursor() as cur:
            return graph_service.fetch_node(cur, node_id)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except LookupError as e:
        raise HTTPException(status_code=404, detail="node not found") from e


@router.get("/graph")
def get_graph(
    node_id: str = Query(..., description="Typed id, e.g. order:740506"),
    conn: psycopg.Connection = Depends(get_db),
):
    try:
        with conn.cursor() as cur:
            return graph_service.fetch_neighbors(cur, node_id)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
