"""Test-only stand-in for a trustee at their own device, driving the SAME trustee_signer code as the CLI.

The CLI reads passphrases from the terminal (getpass), which a browser test cannot type into. This helper calls
trustee_signer.core directly with a random per-run passphrase kept in a 0600 file inside the test's own keystore
directory (an isolated deployment, never a live keystore). It prints only public data.

  python trustee_helper.py init    KEYDIR TID CENTRAL_URL CA
  python trustee_helper.py approve KEYDIR TID EXAM CENTRAL_URL CA CREDENTIALS_JSON
"""

from __future__ import annotations

import base64
import json
import os
import secrets
import sys
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from trustee_signer.core import check_statement, init_keystore, load_keystore, sign_approval  # noqa: E402


def _pass_file(keydir: Path, tid: int) -> Path:
    return keydir / f"T{tid}.passphrase"


def init(keydir: Path, tid: int, central: str, ca: str) -> None:
    keydir.mkdir(parents=True, exist_ok=True, mode=0o700)
    ks_path = keydir / f"T{tid}.keystore.json"
    if ks_path.exists():
        ks = load_keystore(ks_path)
    else:
        auth = httpx.get(f"{central}/api/v1/trust-anchors", verify=ca).json()["authority_public_b64"]
        pw = secrets.token_urlsafe(18)
        pf = _pass_file(keydir, tid)
        pf.write_text(pw)
        os.chmod(pf, 0o600)
        ks = init_keystore(ks_path, tid, pw, authority_public_b64=auth)
    print(json.dumps({"trustee_id": tid, "public_key_b64": base64.b64encode(ks.public).decode(), "key_id": ks.key_id}))


def approve(keydir: Path, tid: int, exam: str, central: str, ca: str, creds: str) -> None:
    ks = load_keystore(keydir / f"T{tid}.keystore.json")
    pw = _pass_file(keydir, tid).read_text()
    username = f"trustee.0{tid}"
    sheet = json.loads(Path(creds).read_text())
    password = next(a["password"] for a in sheet["accounts"] if a["username"] == username)
    with httpx.Client(base_url=central, verify=ca, timeout=15) as c:
        st = c.get(f"/api/v1/exams/{exam}/approvals/statement").raise_for_status().json()
        com = c.get(f"/api/v1/exams/{exam}/assignments/commitment").raise_for_status().json()
        checks = check_statement(ks, st, com)
        approval = sign_approval(ks, pw, st).model_dump(mode="json")
        tok = c.post("/api/v1/auth/login", json={"identifier": username, "password": password,
                                                 "selected_role_hint": "trustee"}).raise_for_status().json()
        h = {"Authorization": f"Bearer {tok['session']['access_token']}"}
        r = c.post(f"/api/v1/exams/{exam}/approvals", json=approval, headers=h)
        c.post("/api/v1/auth/logout", headers=h)
    print(json.dumps({"trustee_id": tid, "status": r.status_code, "checks": len(checks),
                      "body": r.json() if r.headers.get("content-type", "").startswith("application/json") else r.text[:200]}))
    sys.exit(0 if r.status_code == 200 else 1)


if __name__ == "__main__":
    cmd, *a = sys.argv[1:]
    if cmd == "init":
        init(Path(a[0]), int(a[1]), a[2], a[3])
    elif cmd == "approve":
        approve(Path(a[0]), int(a[1]), a[2], a[3], a[4], a[5])
    else:
        raise SystemExit("usage: init|approve ...")
