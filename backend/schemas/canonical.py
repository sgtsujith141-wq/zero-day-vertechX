"""Canonical JSON encoding and hashing shared by every module.

All hashes/signatures over contract objects MUST use these helpers so that
Python, the offline client and the frontend agree byte-for-byte.
Canonical form: model_dump(mode="json"), keys sorted, no whitespace, UTF-8.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any

from pydantic import BaseModel


def canonical_json(obj: BaseModel | dict | list | Any, *, exclude: set[str] | None = None) -> bytes:
    if isinstance(obj, BaseModel):
        obj = obj.model_dump(mode="json", exclude=exclude)
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def canonical_sha256(obj: BaseModel | dict | list | Any, *, exclude: set[str] | None = None) -> str:
    return sha256_hex(canonical_json(obj, exclude=exclude))
