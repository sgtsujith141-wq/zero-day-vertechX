"""GhostEdge CLI (runs at the centre; never contacts central, chain or time service
except `serve --central-url`, which is optional).

    python -m offline_client keygen   --centre-id C001 --out cred.json --public-out centre.json
    python -m offline_client verify   --bundle C001.bundle.json
    python -m offline_client release  --bundle B --credential C (--token T | --sms-outbox F)
    python -m offline_client batch-release --manifest M     # simulation helper
    python -m offline_client operator-add --data-dir D --username supt.c001   # password prompted
    python -m offline_client serve    --bundle B --credential C --data-dir D [--central-url U] [--port 8200]
    python -m offline_client serve    --credential C --data-dir D --exam EX --central-url https://MAIN:8443 \
        --ca lan-ca.pem --authority-pub KEY --host 0.0.0.0 --port 8443 --tls-cert c.pem --tls-key c.key \
        --static-dir frontend/dist          # centre laptop on the LAN, before distribution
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
    o = sub.add_parser("operator-add", help="create/reset a centre-local superintendent login (password prompted)")
    o.add_argument("--data-dir", required=True)
    o.add_argument("--username", required=True)
    s = sub.add_parser("serve")
    s.add_argument("--bundle", help="pre-staged bundle; omit to start before distribution")
    s.add_argument("--credential", required=True)
    s.add_argument("--data-dir", required=True)
    s.add_argument("--exam", help="exam id (required when starting without a bundle)")
    s.add_argument("--central-url")
    s.add_argument("--ca", help="PEM CA bundle that signed the central server's LAN certificate")
    s.add_argument("--authority-pub", help="authority Ed25519 public key (base64) pinned at provisioning")
    s.add_argument("--host", default="127.0.0.1")
    s.add_argument("--port", type=int, default=8200)
    s.add_argument("--tls-cert")
    s.add_argument("--tls-key")
    s.add_argument("--cors-origin", action="append", default=[])
    s.add_argument("--static-dir", help="serve the built frontend (frontend/dist) on the same origin")
    s.add_argument("--sync-interval", type=float, default=60.0)
    s.add_argument("--duration-min", type=int, default=180, help="examination duration enforced by this server")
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
    if a.cmd == "operator-add":
        import getpass
        import sqlite3
        import threading

        from .local_auth import LocalAuth, LocalClock
        pw = getpass.getpass("New superintendent password (min 12 chars): ")
        if pw != getpass.getpass("Repeat: "):
            print(json.dumps({"ok": False, "error": "passwords differ"}))
            return 1
        Path(a.data_dir).mkdir(parents=True, exist_ok=True)
        db = sqlite3.connect(str(Path(a.data_dir) / "local.sqlite3"))
        lock = threading.RLock()
        try:
            LocalAuth(db, lock, LocalClock(db, lock)).add_operator(a.username, pw)
        except ValueError as exc:
            print(json.dumps({"ok": False, "error": str(exc)}))
            return 1
        print(json.dumps({"ok": True, "username": a.username, "note": "existing sessions for this user revoked"}))
        return 0
    if a.cmd == "serve":
        import uvicorn

        from .server import create_local_app
        if a.host not in ("127.0.0.1", "localhost", "::1") and not (a.tls_cert and a.tls_key):
            print("refusing to listen on a network interface without TLS (--tls-cert/--tls-key): operator tokens "
                  "and candidate PINs would cross the LAN in clear text", file=sys.stderr)
            return 2
        app = create_local_app(Path(a.bundle) if a.bundle else None, Path(a.credential), Path(a.data_dir),
                               central_url=a.central_url, exam_id=a.exam, authority_public_b64=a.authority_pub,
                               ca_file=a.ca, cors_origins=a.cors_origin or None,
                               static_dir=Path(a.static_dir) if a.static_dir else None,
                               sync_interval_s=a.sync_interval, duration_minutes=a.duration_min)
        print(f"operator token file (0600): {app.state.operator_token_path}", file=sys.stderr)
        uvicorn.run(app, host=a.host, port=a.port, log_level="warning",
                    ssl_certfile=a.tls_cert, ssl_keyfile=a.tls_key)
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
