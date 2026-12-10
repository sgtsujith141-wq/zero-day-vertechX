"""FastAPI application. Phase 1: health + contract discovery only.

Run:  uvicorn backend.api.main:app --reload
Planned endpoints (not implemented) are listed in docs/API_CONTRACTS.md.
"""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from backend.core.config import get_settings
from backend.core.database import connect, init_db
from backend.schemas.common import SCHEMA_VERSION
from backend.schemas.models import CONTRACT_MODELS

API_VERSION = "0.1.0"


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    conn = connect(settings.database_path)
    app.state.db_migration = init_db(conn)
    app.state.db = conn
    try:
        yield
    finally:
        conn.close()


app = FastAPI(title="Ghost Paper API", version=API_VERSION, lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().cors_origins,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


@app.get("/health")
def health() -> dict:
    db_ok = True
    try:
        app.state.db.execute("SELECT 1").fetchone()
    except Exception:  # pragma: no cover - surfaced in response
        db_ok = False
    return {
        "status": "ok" if db_ok else "degraded",
        "api_version": API_VERSION,
        "schema_version": SCHEMA_VERSION,
        "database": "ok" if db_ok else "error",
        "db_migration": getattr(app.state, "db_migration", None),
    }


@app.get("/api/v1/schemas")
def list_schemas() -> dict:
    return {"schema_version": SCHEMA_VERSION, "schemas": sorted(CONTRACT_MODELS)}


@app.get("/api/v1/schemas/{name}")
def get_schema(name: str) -> dict:
    model = CONTRACT_MODELS.get(name)
    if model is None:
        raise HTTPException(status_code=404, detail=f"unknown schema {name!r}")
    return model.model_json_schema()
