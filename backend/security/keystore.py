"""File-based identity key storage (prototype).

Each identity lives in its own directory with 0600 key files, so the central
release database never contains trustee, centre or time-service private keys.
Production would use HSMs / smart cards; this is a logical-isolation model only.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path

from .primitives import (
    CryptoError,
    b64d,
    b64e,
    ed25519_generate,
    ed25519_public_from_private,
    key_id,
    x25519_generate,
    x25519_public_from_private,
)


@dataclass(frozen=True)
class SigningIdentity:
    name: str
    private: bytes
    public: bytes

    @property
    def key_id(self) -> str:
        return key_id(self.public)

    def __repr__(self) -> str:  # never print private material
        return f"SigningIdentity(name={self.name!r}, key_id={self.key_id})"


@dataclass(frozen=True)
class AgreementIdentity:
    name: str
    private: bytes
    public: bytes

    def __repr__(self) -> str:
        return f"AgreementIdentity(name={self.name!r}, public={b64e(self.public)[:12]}...)"


def _write_secret(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as fh:
        json.dump(data, fh)
    os.replace(tmp, path)


def load_or_create_signing(path: Path, name: str) -> SigningIdentity:
    if path.exists():
        d = json.loads(path.read_text())
        if d.get("kind") != "ed25519":
            raise CryptoError(f"{path}: not an ed25519 key")
        priv = b64d(d["private_b64"], expected_len=32, what="ed25519 private")
        pub = ed25519_public_from_private(priv)
        if b64e(pub) != d["public_b64"]:
            raise CryptoError(f"{path}: public key mismatch")
        return SigningIdentity(name, priv, pub)
    priv, pub = ed25519_generate()
    _write_secret(path, {"kind": "ed25519", "name": name, "private_b64": b64e(priv), "public_b64": b64e(pub)})
    return SigningIdentity(name, priv, pub)


def load_or_create_agreement(path: Path, name: str) -> AgreementIdentity:
    if path.exists():
        d = json.loads(path.read_text())
        if d.get("kind") != "x25519":
            raise CryptoError(f"{path}: not an x25519 key")
        priv = b64d(d["private_b64"], expected_len=32, what="x25519 private")
        pub = x25519_public_from_private(priv)
        if b64e(pub) != d["public_b64"]:
            raise CryptoError(f"{path}: public key mismatch")
        return AgreementIdentity(name, priv, pub)
    priv, pub = x25519_generate()
    _write_secret(path, {"kind": "x25519", "name": name, "private_b64": b64e(priv), "public_b64": b64e(pub)})
    return AgreementIdentity(name, priv, pub)


def new_signing(name: str) -> SigningIdentity:
    priv, pub = ed25519_generate()
    return SigningIdentity(name, priv, pub)


def new_agreement(name: str) -> AgreementIdentity:
    priv, pub = x25519_generate()
    return AgreementIdentity(name, priv, pub)
