"""Run the independent time service as its own process.

    python -m time_service --port 8100 --data-dir data/time_service \
        --authority-public-file data/central/trust_anchors.json
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import uvicorn

from backend.security.primitives import b64d

from .app import create_app


def main() -> None:
    ap = argparse.ArgumentParser(description="Ghost Paper independent time-release service")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8100)
    ap.add_argument("--tls-cert")
    ap.add_argument("--tls-key")
    ap.add_argument("--data-dir", default="data/time_service")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--authority-public-b64", help="central provisioning authority Ed25519 public key")
    g.add_argument("--authority-public-file", help="trust_anchors.json written by the central authority")
    args = ap.parse_args()
    if args.authority_public_b64:
        pub = b64d(args.authority_public_b64, expected_len=32, what="authority key")
    else:
        pub = b64d(json.loads(Path(args.authority_public_file).read_text())["authority_public_b64"], expected_len=32)
    app = create_app(Path(args.data_dir), pub)
    if args.host not in ("127.0.0.1", "localhost", "::1") and not (args.tls_cert and args.tls_key):
        raise SystemExit("refusing to listen on a network interface without TLS (--tls-cert/--tls-key)")
    uvicorn.run(app, host=args.host, port=args.port, log_level="warning",
                ssl_certfile=args.tls_cert, ssl_keyfile=args.tls_key)


if __name__ == "__main__":
    main()
