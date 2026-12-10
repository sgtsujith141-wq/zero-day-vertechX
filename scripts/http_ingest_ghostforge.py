"""Live HTTP ingestion of a real GhostForge (M2) export into a running M1 backend.

    .venv/bin/python scripts/http_ingest_ghostforge.py --ghostforge-dir data/ghostforge/EX-SIM500 \
        --workdir data/http_ingest --exam EX-SIM500

Starts `uvicorn backend.api.main:app` as a separate process on a free port with an isolated data dir,
registers 500 centres (credentials generated centre-side), creates the exam, POSTs the exported
`restricted/ingest_request.json` plus `reports/candidate_groups.json` (GhostForge shape, unmodified)
to /papers:ingest over TCP, allocates, and writes a measured JSON report. Never prints tokens.
"""

from __future__ import annotations

import argparse
import json
import os
import socket
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def _port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def run(gf: Path, workdir: Path, exam: str, n_centres: int = 500, n_offline: int = 100) -> dict:
    from offline_client.edge import create_credential
    from time_service.app import create_app as _ts  # noqa: F401  (time service runs as its own process below)

    workdir.mkdir(parents=True, exist_ok=True)
    data = workdir / "data"
    env = {**os.environ, "GHOST_DATA_DIR": str(data), "GHOST_DATABASE_PATH": str(data / "central.sqlite3"),
           "PYTHONPATH": str(ROOT)}
    out: dict = {"ghostforge_dir": str(gf) if gf else None, "exam_id": exam}
    api_port, ts_port = _port(), _port()
    env["GHOST_TIME_SERVICE_URL"] = f"http://127.0.0.1:{ts_port}"
    procs = []
    try:
        api = subprocess.Popen([sys.executable, "-m", "uvicorn", "backend.api.main:app", "--port", str(api_port),
                                "--log-level", "warning"], cwd=ROOT, env=env,
                               stdout=open(workdir / "api.log", "w"), stderr=subprocess.STDOUT)
        procs.append(api)
        base = f"http://127.0.0.1:{api_port}"
        for _ in range(100):
            try:
                if httpx.get(base + "/health", timeout=1).status_code == 200:
                    break
            except httpx.HTTPError:
                time.sleep(0.2)
        ts = subprocess.Popen([sys.executable, "-m", "time_service", "--port", str(ts_port), "--data-dir",
                               str(workdir / "ts"), "--authority-public-file", str(data / "central" / "trust_anchors.json")],
                              cwd=ROOT, env=env, stdout=open(workdir / "ts.log", "w"), stderr=subprocess.STDOUT)
        procs.append(ts)
        for _ in range(100):
            try:
                if httpx.get(f"http://127.0.0.1:{ts_port}/v1/health", timeout=1).status_code == 200:
                    break
            except httpx.HTTPError:
                time.sleep(0.2)
        tokens = json.loads((data / "central" / "api_tokens.json").read_text())
        h = {"Authorization": f"Bearer {tokens['admin']}"}
        c = httpx.Client(base_url=base, timeout=600)

        t = time.perf_counter()
        for i in range(1, n_centres + 1):
            cid = f"C{i:03d}"
            centre = create_credential(cid, workdir / "centres" / f"{cid}.json", offline=i > n_centres - n_offline)
            r = c.post("/api/v1/centres", json=centre.model_dump(mode="json"), headers=h)
            r.raise_for_status()
        out["centre_registration_http_s"] = round(time.perf_counter() - t, 2)

        release_at = (datetime.now(timezone.utc) + timedelta(days=30)).strftime("%Y-%m-%dT%H:%M:%SZ")
        r = c.post("/api/v1/exams", json={"exam_id": exam, "release_at": release_at}, headers=h)
        r.raise_for_status()

        t = time.perf_counter()
        if gf is None:  # server-side generation via the real M2 factories (papers:generate)
            out["mode"] = "papers:generate"
            r = c.post(f"/api/v1/exams/{exam}/papers:generate", json={"seed": 2026}, headers=h)
        else:
            out["mode"] = "papers:ingest (exported files)"
            body = json.loads((gf / "restricted" / "ingest_request.json").read_text(encoding="utf-8"))
            body["candidate_groups"] = json.loads((gf / "reports" / "candidate_groups.json").read_text(encoding="utf-8"))["groups"]
            payload = json.dumps(body).encode()
            out["payload_bytes"] = len(payload)
            r = c.post(f"/api/v1/exams/{exam}/papers:ingest", content=payload, headers=h | {"Content-Type": "application/json"})
        out["ingest_http_s"] = round(time.perf_counter() - t, 2)
        out["ingest_status"] = r.status_code
        out["ingest"] = r.json()
        r.raise_for_status()
        t = time.perf_counter()
        a = c.post(f"/api/v1/exams/{exam}/allocation", headers=h)
        out["allocation_http_s"] = round(time.perf_counter() - t, 2)
        a.raise_for_status()
        out["allocation"] = {k: v for k, v in a.json().items() if k != "allocation_commitment"}
        out["exam"] = c.get(f"/api/v1/exams/{exam}", headers=h).json().get("state")
        an = c.get(f"/api/v1/exams/{exam}/analytics/papers").json()
        out["analytics"] = {k: an.get(k) for k in ("candidate_papers", "selected_papers", "centre_overlap",
                                                   "generation_performance", "compliance_R03_R09")}
    finally:
        for p in procs:
            p.terminate()
            try:
                p.wait(timeout=10)
            except subprocess.TimeoutExpired:
                p.kill()
    (workdir / "http_ingest_report.json").write_text(json.dumps(out, indent=2))
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ghostforge-dir", type=Path, help="exported GhostForge dir; omit with --generate")
    ap.add_argument("--generate", action="store_true", help="server-side generation via papers:generate")
    ap.add_argument("--workdir", required=True, type=Path)
    ap.add_argument("--exam", default="EX-SIM500")
    a = ap.parse_args()
    if a.workdir.exists() and any(a.workdir.iterdir()):
        print(f"refusing to reuse non-empty workdir {a.workdir}", file=sys.stderr)
        return 2
    if not a.generate and not a.ghostforge_dir:
        ap.error("give --ghostforge-dir or --generate")
    print(json.dumps(run(None if a.generate else a.ghostforge_dir, a.workdir, a.exam), indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
