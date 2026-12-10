"""Main-host bootstrap helpers used by start_main.sh (idempotent; prints only public values).

    python -m deploy.bootstrap authority-pub --data-dir DIR   -> authority Ed25519 public key (base64)
    python -m deploy.bootstrap chain --rpc URL --out FILE      -> deploy GhostLedger once (skips if FILE exists)
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m deploy.bootstrap")
    sub = ap.add_subparsers(dest="cmd", required=True)
    a1 = sub.add_parser("authority-pub")
    a1.add_argument("--data-dir", required=True)
    a2 = sub.add_parser("chain")
    a2.add_argument("--rpc", required=True)
    a2.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    if a.cmd == "authority-pub":
        from backend.security.keystore import load_or_create_signing
        from backend.security.primitives import b64e
        ident = load_or_create_signing(Path(a.data_dir) / "central" / "authority.json", "authority")
        print(b64e(ident.public))
    else:
        out = Path(a.out)
        if out.exists():
            print(f"GhostLedger already deployed: {out}")
            return 0
        from backend.integrity.chain import GhostChain
        c = GhostChain.deploy(a.rpc, out)
        print(f"GhostLedger deployed at {c.deployment.get('address')} -> {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
