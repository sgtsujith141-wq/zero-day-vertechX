"""Trustee signing tool (runs on the trustee's own device).

    # 1. once: create the key (prompts for a passphrase); give the printed public key to the authority
    python -m trustee_signer init --trustee-id 2 --keystore ~/ghost-trustee/t2.json \
        --central-url https://10.0.0.10:8443 --ca ~/ghost-trustee/lan-ca.pem
    # 2. at release: fetch + independently verify the statement, confirm, sign, submit
    python -m trustee_signer approve --keystore ~/ghost-trustee/t2.json --exam EX-LIVE01 \
        --central-url https://10.0.0.10:8443 --ca ~/ghost-trustee/lan-ca.pem --username trustee.02 [--chain-rpc http://10.0.0.10:8545 \
        --chain-deployment deployment.json] [--reject]
    # air-gapped alternative: sign files carried on removable media
    python -m trustee_signer sign-file --keystore K --statement statement.json --commitment commitment.json --out a.json
    python -m trustee_signer submit-file --approval a.json --central-url URL --ca CA --username trustee.02

The authority key is pinned at init (trust on first use from /api/v1/trust-anchors, or --authority-pub).
"""

from __future__ import annotations

import argparse
import getpass
import json
import sys
from pathlib import Path

import httpx

from .core import SignerError, check_statement, init_keystore, load_keystore, sign_approval


def _client(url: str, ca: str | None) -> httpx.Client:
    if url.startswith("https://") and not ca:
        print("note: using the system trust store for TLS; pass --ca for the LAN certificate authority",
              file=sys.stderr)
    return httpx.Client(base_url=url, timeout=10.0, verify=ca if ca else True)


def _submit(c: httpx.Client, username: str | None, approval: dict) -> httpx.Response:
    """Approvals are accepted only from the signed-in trustee whose number is in the approval (D051)."""
    headers = {}
    if username:
        r = c.post("/api/v1/auth/login", json={"identifier": username, "selected_role_hint": "trustee",
                                               "password": getpass.getpass(f"account password for {username}: ")})
        if r.status_code != 200:
            raise SignerError(f"sign-in refused ({r.status_code}): {r.text[:200]}")
        headers["Authorization"] = f"Bearer {r.json()['session']['access_token']}"
    try:
        return c.post(f"/api/v1/exams/{approval['exam_id']}/approvals", json=approval, headers=headers)
    finally:
        if headers:
            c.post("/api/v1/auth/logout", headers=headers)


def _onchain_root(args, exam_id: str) -> str | None:
    if not getattr(args, "chain_rpc", None):
        return None
    from backend.integrity.chain import GhostChain
    r = GhostChain.from_deployment(Path(args.chain_deployment), args.chain_rpc).get_root(exam_id)
    if not r["exists"]:
        raise SignerError("no root anchored on-chain for this exam")
    return r["root"]


def _confirm(statement: dict, checks: list[str], decision: str) -> None:
    print("\n=== RELEASE STATEMENT ===")
    for k in ("exam_id", "release_at", "num_assignments", "merkle_root_sha256"):
        print(f"  {k:20s} {statement[k]}")
    print("Independent checks:")
    for c in checks:
        print(f"  [ok] {c}")
    typed = input(f"\nType the exam id to {decision.upper()} this statement: ").strip()
    if typed != statement["exam_id"]:
        raise SignerError("confirmation did not match; nothing signed")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m trustee_signer")
    sub = ap.add_subparsers(dest="cmd", required=True)
    i = sub.add_parser("init")
    i.add_argument("--trustee-id", type=int, required=True)
    i.add_argument("--keystore", required=True)
    i.add_argument("--authority-pub", help="authority Ed25519 public key (base64); else fetched from --central-url")
    i.add_argument("--central-url")
    i.add_argument("--ca")
    a = sub.add_parser("approve")
    for p in (a,):
        p.add_argument("--keystore", required=True)
        p.add_argument("--exam", required=True)
        p.add_argument("--central-url", required=True)
        p.add_argument("--ca")
        p.add_argument("--chain-rpc")
        p.add_argument("--chain-deployment")
        p.add_argument("--reject", action="store_true")
        p.add_argument("--username", help="trustee account (e.g. trustee.02); required by live deployments")
    sf = sub.add_parser("sign-file")
    sf.add_argument("--keystore", required=True)
    sf.add_argument("--statement", required=True)
    sf.add_argument("--commitment", required=True)
    sf.add_argument("--out", required=True)
    sf.add_argument("--reject", action="store_true")
    sm = sub.add_parser("submit-file")
    sm.add_argument("--approval", required=True)
    sm.add_argument("--central-url", required=True)
    sm.add_argument("--ca")
    sm.add_argument("--username", help="trustee account (e.g. trustee.02); required by live deployments")
    sh = sub.add_parser("show")
    sh.add_argument("--keystore", required=True)
    args = ap.parse_args(argv)

    try:
        if args.cmd == "init":
            auth = args.authority_pub
            if not auth:
                if not args.central_url:
                    raise SignerError("give --authority-pub or --central-url to pin the authority key")
                auth = _client(args.central_url, args.ca).get("/api/v1/trust-anchors").json()["authority_public_b64"]
                print(f"pinned authority key (trust on first use): {auth}")
            pw = getpass.getpass("new keystore passphrase (>=12 chars): ")
            if getpass.getpass("repeat passphrase: ") != pw:
                raise SignerError("passphrases differ")
            ks = init_keystore(Path(args.keystore).expanduser(), args.trustee_id, pw, authority_public_b64=auth)
            print(json.dumps({"trustee_id": ks.trustee_id, "public_key_b64": __import__("base64").b64encode(
                ks.public).decode(), "key_id": ks.key_id,
                "next": "the Central Authority enrols this public key (Trustees page or POST /api/v1/trustees/{id}/key)"},
                indent=2))
        elif args.cmd == "show":
            ks = load_keystore(Path(args.keystore).expanduser())
            print(json.dumps({"trustee_id": ks.trustee_id, "key_id": ks.key_id}, indent=2))
        elif args.cmd == "approve":
            ks = load_keystore(Path(args.keystore).expanduser())
            c = _client(args.central_url, args.ca)
            st = c.get(f"/api/v1/exams/{args.exam}/approvals/statement")
            st.raise_for_status()
            com = c.get(f"/api/v1/exams/{args.exam}/assignments/commitment")
            com.raise_for_status()
            decision = "reject" if args.reject else "approve"
            checks = check_statement(ks, st.json(), com.json(), onchain_root=_onchain_root(args, args.exam))
            _confirm(st.json(), checks, decision)
            approval = sign_approval(ks, getpass.getpass("keystore passphrase: "), st.json(), decision=decision)
            r = _submit(c, args.username, approval.model_dump(mode="json"))
            print(f"central answered {r.status_code}: {r.text}")
            return 0 if r.status_code == 200 else 1
        elif args.cmd == "sign-file":
            ks = load_keystore(Path(args.keystore).expanduser())
            st = json.loads(Path(args.statement).read_text())
            checks = check_statement(ks, st, json.loads(Path(args.commitment).read_text()))
            decision = "reject" if args.reject else "approve"
            _confirm(st, checks, decision)
            approval = sign_approval(ks, getpass.getpass("keystore passphrase: "), st, decision=decision)
            Path(args.out).write_text(approval.model_dump_json(indent=2))
            print(f"signed approval written to {args.out} (contains no secret)")
        elif args.cmd == "submit-file":
            approval = json.loads(Path(args.approval).read_text())
            r = _submit(_client(args.central_url, args.ca), args.username, approval)
            print(f"central answered {r.status_code}: {r.text}")
            return 0 if r.status_code == 200 else 1
    except (SignerError, httpx.HTTPError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
