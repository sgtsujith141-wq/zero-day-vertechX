"""Owner-only protection of every secret file M1 writes (POSIX modes / Windows ACLs)."""

import sys

import pytest

from backend.security import secure_files
from backend.security.secure_files import SecretFileError, protection_status, write_secret
from tests.harness import EXAM, build, to_state
from tests.secret_files import assert_owner_only


def test_write_secret_owner_only_atomic_and_exclusive(tmp_path):
    p = tmp_path / "k.json"
    write_secret(p, {"k": 1})
    assert_owner_only(p)
    write_secret(p, {"k": 2})  # atomic replace keeps protection
    assert_owner_only(p)
    assert p.read_text() == '{"k": 2}' and not (tmp_path / "k.json.tmp").exists()
    with pytest.raises(FileExistsError):
        write_secret(p, "x", exclusive=True)


def test_every_generated_secret_is_owner_only(tmp_path):
    env = to_state(build(tmp_path, 4, 1), "DISTRIBUTED")
    data = tmp_path / "data"
    files = [data / "central" / n for n in ("authority.json", "coordinator.json", "audit.json")]
    files += [data / "trustees" / f"T{i}" / n for i in range(1, 6) for n in ("signing.json", "sealing.json")]
    files += [env.creds[c] for c in env.creds]
    files += [tmp_path / "ts" / "epochs.sqlite3"] if (tmp_path / "ts" / "epochs.sqlite3").exists() else []
    for f in files:
        assert f.exists(), f
        assert_owner_only(f)
    assert EXAM


def test_api_tokens_and_vault_key_owner_only(tmp_path):
    from fastapi.testclient import TestClient
    from tests.forensics.helpers import central_api
    env = build(tmp_path, 2, 0)
    with TestClient(central_api(env)):
        pass
    assert_owner_only(tmp_path / "data" / "central" / "api_tokens.json")
    assert_owner_only(tmp_path / "data" / "evidence" / "vault_key.json")


def test_detects_exposed_file(tmp_path):
    p = tmp_path / "loose.txt"
    p.write_text("not secret")
    if sys.platform == "win32":
        pytest.skip("Windows: default inherited ACLs vary by machine; restriction is covered by other tests")
    p.chmod(0o644)
    assert protection_status(p)["status"] == "exposed"


def test_fails_closed_when_protection_impossible(tmp_path, monkeypatch):
    def boom(path, *, directory=False):
        raise SecretFileError("simulated ACL failure")
    monkeypatch.setattr(secure_files, "restrict", boom)
    p = tmp_path / "secret.json"
    with pytest.raises(SecretFileError):
        secure_files.write_secret(p, {"private_b64": "x"})
    assert not p.exists() and not (tmp_path / "secret.json.tmp").exists()  # nothing left readable


def test_windows_acl_parsing(monkeypatch, tmp_path):
    """Exercise the Windows branch's icacls interpretation on any OS (parser only; not ACL enforcement)."""
    import subprocess
    p = tmp_path / "C" / "Users" / "bob" / "k.json"
    monkeypatch.setattr(secure_files, "IS_WINDOWS", True)
    monkeypatch.setenv("USERDOMAIN", "PC")
    monkeypatch.setenv("USERNAME", "bob")

    def fake(out, code=0):
        return lambda *a: subprocess.CompletedProcess(a, code, stdout=out, stderr="")
    ok = f"{p} PC\\bob:(F)\n\nSuccessfully processed 1 files; Failed processing 0 files\n"
    monkeypatch.setattr(secure_files, "_icacls", fake(ok))
    assert protection_status(p)["status"] == "restricted"  # "\\Users\\" in the PATH must not count
    inherited = f"{p} PC\\bob:(I)(F)\n         BUILTIN\\Users:(I)(RX)\n\nSuccessfully processed 1 files\n"
    monkeypatch.setattr(secure_files, "_icacls", fake(inherited))
    assert protection_status(p)["status"] == "exposed"
    other = f"{p} PC\\bob:(F)\n         PC\\eve:(R)\n\nSuccessfully processed 1 files\n"
    monkeypatch.setattr(secure_files, "_icacls", fake(other))
    assert protection_status(p)["status"] == "exposed"
    monkeypatch.setattr(secure_files, "_icacls", fake("", 5))
    assert protection_status(p)["status"] == "unverifiable"
