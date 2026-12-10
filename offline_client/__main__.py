"""GhostEdge CLI (runs at the centre; never contacts central, chain or time service
except `serve --central-url`, which is optional).

    python -m offline_client keygen   --centre-id C001 --out cred.json --public-out centre.json
    python -m offline_client verify   --bundle C001.bundle.json
    python -m offline_client release  --bundle B --credential C (--token T | --sms-outbox F)
    python -m offline_client batch-release --manifest M     # simulation helper
    python -m offline_client serve    --bundle B --credential C --data-dir D [--central-url U] [--port 8200]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

from backend.schemas.canonical import canonical_json

from .edge import CentreCredential, EdgeError, create_credential, release_locally, verify_bundle
from .sms import SimulatedSmsGateway


def _release(bundle_path: str, cred_path: str, token: str) -> dict:
    t0 = time.perf_counter()
    vb = verify_bundle(json.loads(Path(bundle_path).read_text()))
    t1 = time.perf_counter()
    paper = release_locally(vb, CentreCredential.load(Path(cred_path)), token)
    t2 = time.perf_counter()
    return {"ok": True, "centre_id": vb.centre_id, "paper_id": paper.paper_id, "questions": len(paper.questions),
            "plaintext_sha256": hashlib.sha256(canonical_json(paper)).hexdigest(),
            "token_chars": len(token.strip()), "verify_ms": round((t1 - t0) * 1000, 2),
            "decrypt_ms": round((t2 - t1) * 1000, 2)}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="offline_client")
    sub = ap.add_subparsers(dest="cmd", required=True)
    k = sub.add_parser("keygen")
    k.add_argument("--centre-id", required=True)
    k.add_argument("--out", required=True)
    k.add_argument("--public-out", required=True)
    k.add_argument("--offline", action="store_true")
    v = sub.add_parser("verify")
    v.add_argument("--bundle", required=True)
    r = sub.add_parser("release")
    r.add_argument("--bundle", required=True)
    r.add_argument("--credential", required=True)
    g = r.add_mutually_exclusive_group(required=True)
    g.add_argument("--token")
    g.add_argument("--sms-outbox")
    b = sub.add_parser("batch-release")
    b.add_argument("--manifest", required=True)
    s = sub.add_parser("serve")
    s.add_argument("--bundle", required=True)
    s.add_argument("--credential", required=True)
    s.add_argument("--data-dir", required=True)
    s.add_argument("--central-url")
    s.add_argument("--host", default="127.0.0.1")
    s.add_argument("--port", type=int, default=8200)
    a = ap.parse_args(argv)

    if a.cmd == "keygen":
        centre = create_credential(a.centre_id, Path(a.out), offline=a.offline)
        Path(a.public_out).write_text(centre.model_dump_json(indent=2))
        print(json.dumps({"centre_id": a.centre_id, "public_record": a.public_out}))
        return 0
    if a.cmd == "verify":
        try:
            vb = verify_bundle(json.loads(Path(a.bundle).read_text()))
        except EdgeError as exc:
            print(json.dumps({"ok": False, "error": str(exc)}))
            return 1
        print(json.dumps({"ok": True, "exam_id": vb.exam_id, "centre_id": vb.centre_id,
                          "merkle_root": vb.commitment.merkle_root_sha256}))
        return 0
    if a.cmd == "release":
        token = a.token
        if a.sms_outbox:
            cid = json.loads(Path(a.bundle).read_text())["centre_id"]
            token = SimulatedSmsGateway(Path(a.sms_outbox)).receive(cid)
            if token is None:
                print(json.dumps({"ok": False, "error": "no SMS for this centre"}))
                return 1
        try:
            print(json.dumps(_release(a.bundle, a.credential, token)))
            return 0
        except EdgeError as exc:
            print(json.dumps({"ok": False, "error": str(exc)}))
            return 1
    if a.cmd == "batch-release":
        items = json.loads(Path(a.manifest).read_text())
        out = []
        t0 = time.perf_counter()
        for it in items:
            try:
                out.append(_release(it["bundle"], it["credential"], it["token"]))
            except Exception as exc:  # report every failure, keep going
                out.append({"ok": False, "centre_id": it.get("centre_id"), "error": f"{type(exc).__name__}: {exc}"})
        print(json.dumps({"results": out, "total_s": round(time.perf_counter() - t0, 3)}))
        return 0 if all(r["ok"] for r in out) else 1
    if a.cmd == "serve":
        import uvicorn

        from .server import create_local_app
        app = create_local_app(Path(a.bundle), Path(a.credential), Path(a.data_dir), central_url=a.central_url)
        print(f"operator token file (0600): {app.state.operator_token_path}", file=sys.stderr)
        uvicorn.run(app, host=a.host, port=a.port, log_level="warning")
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
