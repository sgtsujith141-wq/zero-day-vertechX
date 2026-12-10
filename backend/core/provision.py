"""Provision institutional demo accounts (synthetic identities) for a live deployment.

    python -m backend.core.provision accounts --exam EX-LIVE01 --centres C001,C002 --setters S01,S05 \\
        --out ~/ghostpaper-secrets/credentials.json
    python -m backend.core.provision list
    python -m backend.core.provision set-password --username supt.c001
    python -m backend.core.provision suspend --username setter.s05

* Passwords are random (secrets.token_urlsafe), stored only as scrypt hashes in the central database.
* The one-time credential sheet is written with mode 0600 and refuses to overwrite an existing file.
  Keep it OUTSIDE the repository and hand each person only their own line. Delete it after the demo.
* All accounts are flagged synthetic=1: identities are fictional demo users, not real people.
"""

from __future__ import annotations

import argparse
import getpass
import json
import secrets
import sys
from pathlib import Path

from backend.core.accounts import AccountService, AuthError
from backend.core.config import get_settings
from backend.core.database import connect, init_db
from backend.security.secure_files import write_secret


def _pw() -> str:
    return secrets.token_urlsafe(15)  # 20 chars, ~120 bits


def _plan(exam: str, centres: list[str], setters: list[str]) -> list[dict]:
    plan = [{"username": "authority.01", "display_name": "Central Authority (synthetic)", "role": "exam_authority",
             "exam_id": exam},
            {"username": "investigator.01", "display_name": "Investigator (synthetic)", "role": "security_ops",
             "exam_id": exam}]
    plan += [{"username": f"trustee.0{i}", "display_name": f"Exam Trustee {i} (synthetic)", "role": "trustee",
              "trustee_number": i} for i in range(1, 6)]
    plan += [{"username": f"supt.{c.lower()}", "display_name": f"Superintendent {c} (synthetic)",
              "role": "centre_admin", "exam_id": exam, "centre_id": c} for c in centres]
    plan += [{"username": f"setter.{s.lower()}", "display_name": f"Question Setter {s} (synthetic)",
              "role": "paper_setter", "exam_id": exam, "setter_id": s} for s in setters]
    return plan


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m backend.core.provision")
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("accounts")
    a.add_argument("--exam", required=True)
    a.add_argument("--centres", default="C001")
    a.add_argument("--setters", default="S01")
    a.add_argument("--out", required=True, help="credential sheet path (0600, outside the repository)")
    sub.add_parser("list")
    sp = sub.add_parser("set-password")
    sp.add_argument("--username", required=True)
    su = sub.add_parser("suspend")
    su.add_argument("--username", required=True)
    args = ap.parse_args(argv)

    settings = get_settings()
    conn = connect(settings.database_path)
    init_db(conn)
    svc = AccountService(conn)
    try:
        if args.cmd == "accounts":
            out = Path(args.out).expanduser().resolve()
            if Path.cwd().resolve() in out.parents and (Path.cwd() / ".git").exists():
                print("refusing to write credentials inside the repository; choose a path outside it",
                      file=sys.stderr)
                return 2
            if out.exists():
                print(f"{out} exists; refusing to overwrite a credential sheet", file=sys.stderr)
                return 2
            centres = [c.strip() for c in args.centres.split(",") if c.strip()]
            setters = [s.strip() for s in args.setters.split(",") if s.strip()]
            sheet = []
            for item in _plan(args.exam, centres, setters):
                pw = _pw()
                svc.create_account(password=pw, synthetic=True, **item)
                sheet.append({**{k: v for k, v in item.items() if k != "display_name"}, "password": pw})
            out.parent.mkdir(parents=True, exist_ok=True)
            write_secret(out, {"warning": "SYNTHETIC demo identities. One-time sheet: distribute each line only "
                                          "to its holder, then delete.", "exam_id": args.exam,
                               "accounts": sheet}, exclusive=True)
            print(f"created {len(sheet)} accounts; credential sheet written to {out} (0600)")
        elif args.cmd == "list":
            print(json.dumps(svc.list_accounts(), indent=2))
        elif args.cmd == "set-password":
            pw = getpass.getpass("new password (>=12 chars): ")
            svc.set_password(args.username, pw)
            print("password changed; existing sessions revoked")
        elif args.cmd == "suspend":
            svc.set_status(args.username, "suspended")
            print("account suspended; sessions revoked")
    except AuthError as exc:
        print(f"error: {exc.code}: {exc.detail}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
