"""Serve a built single-page frontend (frontend/dist) from a FastAPI app on the same origin as its API.

Same-origin serving avoids cross-origin credential traffic on the LAN. Unknown non-API paths return
index.html so client-side routes (e.g. /candidate/exam) survive a reload. API paths are never shadowed.
"""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse


def mount_spa(app: FastAPI, dist: Path, *, api_prefixes: tuple[str, ...], runtime_config: dict) -> None:
    """runtime_config is served at /runtime-config.json: the frontend's API addresses for THIS host and the
    explicit live data mode (a host-served build can never fall back to mock data)."""
    dist = Path(dist).resolve()
    index = dist / "index.html"
    if not index.is_file():
        raise FileNotFoundError(f"{index} not found; run `npm run build` in frontend/")

    @app.get("/runtime-config.json", include_in_schema=False)
    def runtime_config_json():
        return JSONResponse({"data_mode": "live", **runtime_config}, headers={"Cache-Control": "no-store"})

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str, request: Request):
        if any(request.url.path.startswith(p) for p in api_prefixes) or request.url.path == "/health":
            return JSONResponse(status_code=404, content={"detail": "Not Found"})
        target = (dist / path).resolve()
        if path and dist in target.parents and target.is_file():
            headers = {"Cache-Control": "public, max-age=31536000, immutable"} if "/assets/" in f"/{path}" else {}
            return FileResponse(target, headers=headers)
        return FileResponse(index, headers={"Cache-Control": "no-store"})
