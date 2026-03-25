from __future__ import annotations

import json
import logging
import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logging.getLogger("o2c.query").setLevel(logging.INFO)

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.routes.graph import router as graph_router
from app.routes.query import router as query_router

if "DATABASE_URL" not in os.environ:
    raise RuntimeError("DATABASE_URL must be set before starting the API")

app = FastAPI(title="O2C Graph API", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://127.0.0.1:5173",
        "http://localhost:5173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(graph_router, prefix="")
app.include_router(query_router, prefix="")


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/schema/intent")
def intent_schema():
    path = Path(__file__).resolve().parent / "schemas" / "query_intent.schema.json"
    return json.loads(path.read_text(encoding="utf-8"))
