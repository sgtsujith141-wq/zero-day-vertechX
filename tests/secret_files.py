"""Platform-aware assertion for owner-only secret files. 'unverifiable' => SKIP (unsupported), never PASS."""

import pytest

from backend.security.secure_files import protection_status


def assert_owner_only(path) -> None:
    st = protection_status(path)
    if st["status"] == "unverifiable":
        pytest.skip(f"UNSUPPORTED on {st['platform']}: cannot verify access control of {path.name} ({st['detail']})")
    assert st["status"] == "restricted", f"{path.name} is not owner-only on {st['platform']}: {st['detail']}"
