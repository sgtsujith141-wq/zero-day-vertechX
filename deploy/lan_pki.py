"""Private-LAN TLS for a Ghost Paper deployment (no internet, no public CA).

    python -m deploy.lan_pki init  --dir ~/ghost-deploy/pki
    python -m deploy.lan_pki issue --dir ~/ghost-deploy/pki --name main   --ip 192.168.50.10
    python -m deploy.lan_pki issue --dir ~/ghost-deploy/pki --name centre --ip 192.168.50.20

* The CA private key stays in --dir (0600) on the machine that runs this; it is not needed on any server.
* Copy ONLY <name>.crt + <name>.key to the host that serves that name, and ca.crt to every device
  (install it in the OS / browser trust store so the frontend and APIs are trusted).
* Refuses to write inside the git repository and never overwrites existing keys.
"""
from __future__ import annotations

import argparse
import datetime as dt
import ipaddress
import os
import subprocess
import sys
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID


def _outside_repo(d: Path) -> None:
    try:
        top = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True,
                             cwd=Path(__file__).parent, check=True).stdout.strip()
    except Exception:
        return
    if top and Path(d).resolve().is_relative_to(Path(top).resolve()):
        raise SystemExit(f"refusing to write key material inside the repository ({top})")


def _write_key(path: Path, key) -> None:
    if path.exists():
        raise SystemExit(f"{path} exists; refusing to overwrite a key")
    pem = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                            serialization.NoEncryption())
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(pem)


def _name(cn: str) -> x509.Name:
    return x509.Name([x509.NameAttribute(NameOID.ORGANIZATION_NAME, "Ghost Paper LAN"),
                      x509.NameAttribute(NameOID.COMMON_NAME, cn)])


def init(d: Path, days: int) -> None:
    d.mkdir(parents=True, exist_ok=True)
    os.chmod(d, 0o700)
    key = ec.generate_private_key(ec.SECP256R1())
    now = dt.datetime.now(dt.timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(_name("Ghost Paper LAN CA")).issuer_name(_name("Ghost Paper LAN CA"))
            .public_key(key.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(now - dt.timedelta(minutes=5)).not_valid_after(now + dt.timedelta(days=days))
            .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
            .add_extension(x509.KeyUsage(digital_signature=True, key_cert_sign=True, crl_sign=True,
                                         content_commitment=False, key_encipherment=False, data_encipherment=False,
                                         key_agreement=False, encipher_only=False, decipher_only=False), critical=True)
            .sign(key, hashes.SHA256()))
    _write_key(d / "ca.key", key)
    (d / "ca.crt").write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    print(f"CA created: {d / 'ca.crt'} (distribute) · {d / 'ca.key'} (keep private)")


def issue(d: Path, name: str, ips: list[str], dns: list[str], days: int) -> None:
    ca_key = serialization.load_pem_private_key((d / "ca.key").read_bytes(), None)
    ca = x509.load_pem_x509_certificate((d / "ca.crt").read_bytes())
    key = ec.generate_private_key(ec.SECP256R1())
    san = [x509.IPAddress(ipaddress.ip_address(i)) for i in ips] + [x509.DNSName(n) for n in dns]
    if not san:
        raise SystemExit("give at least one --ip or --dns")
    now = dt.datetime.now(dt.timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(_name(f"ghost-{name}")).issuer_name(ca.subject)
            .public_key(key.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(now - dt.timedelta(minutes=5)).not_valid_after(now + dt.timedelta(days=days))
            .add_extension(x509.SubjectAlternativeName(san), critical=False)
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
            .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
            .sign(ca_key, hashes.SHA256()))
    _write_key(d / f"{name}.key", key)
    (d / f"{name}.crt").write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    print(f"issued {d / (name + '.crt')} for {', '.join(ips + dns)}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m deploy.lan_pki")
    sub = ap.add_subparsers(dest="cmd", required=True)
    i = sub.add_parser("init")
    i.add_argument("--dir", required=True)
    i.add_argument("--days", type=int, default=30)
    s = sub.add_parser("issue")
    s.add_argument("--dir", required=True)
    s.add_argument("--name", required=True, choices=["main", "centre", "time", "trustee"])
    s.add_argument("--ip", action="append", default=[])
    s.add_argument("--dns", action="append", default=[])
    s.add_argument("--days", type=int, default=30)
    a = ap.parse_args(argv)
    d = Path(a.dir).expanduser()
    _outside_repo(d)
    if a.cmd == "init":
        init(d, a.days)
    else:
        issue(d, a.name, a.ip, a.dns, a.days)
    return 0


if __name__ == "__main__":
    sys.exit(main())
