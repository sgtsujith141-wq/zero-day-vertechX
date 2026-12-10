"""Owner-only protection for secret files (keys, credentials, role/operator tokens), cross-platform.

* POSIX (Linux/macOS): files created with mode 0600 (directories 0700) at open time, then re-asserted.
* Windows: POSIX mode bits are NOT access control (os.chmod only toggles read-only), so after writing we
  call ``icacls`` to remove inherited ACEs and grant Full control to the current user only.
  If that fails we FAIL CLOSED (raise and remove the just-written secret) rather than leave a secret
  readable by other local accounts.
* ``protection_status(path)`` reports what was actually verified: ``restricted``, ``exposed`` or
  ``unverifiable``. Tests treat ``unverifiable`` as SKIPPED (unsupported), never as passed.

Limitations: Windows protection relies on the ``icacls`` tool shipped with Windows and on NTFS ACLs;
Administrators and SYSTEM can always read files. M1 developed and verified this on macOS; the Windows
branch is exercised by teammates' Windows runs (see docs/TESTING.md).
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

IS_WINDOWS = sys.platform == "win32"
_BROAD_PRINCIPALS = ("everyone", "users", "authenticated users", "\\users", "builtin\\users", "guests")


class SecretFileError(RuntimeError):
    pass


def _windows_user() -> str:
    dom, user = os.environ.get("USERDOMAIN"), os.environ.get("USERNAME")
    if not user:
        raise SecretFileError("cannot determine current Windows user for ACL")
    return f"{dom}\\{user}" if dom else user


def _icacls(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["icacls", *args], capture_output=True, text=True, timeout=30)


def restrict(path: Path | str, *, directory: bool = False) -> None:
    """Make ``path`` accessible to the current user only. Raises SecretFileError if impossible."""
    path = Path(path)
    if IS_WINDOWS:
        grant = f"{_windows_user()}:(OI)(CI)F" if directory else f"{_windows_user()}:F"
        try:
            r = _icacls(str(path), "/inheritance:r", "/grant:r", grant)
        except (OSError, subprocess.SubprocessError) as exc:
            raise SecretFileError(f"icacls failed for {path.name}: {type(exc).__name__}") from exc
        if r.returncode != 0:
            raise SecretFileError(f"icacls failed for {path.name} (exit {r.returncode})")
    else:
        os.chmod(path, 0o700 if directory else 0o600)


def secure_dir(path: Path | str) -> Path:
    path = Path(path)
    path.mkdir(parents=True, exist_ok=True)
    restrict(path, directory=True)
    return path


def write_secret(path: Path | str, data: bytes | str | dict, *, exclusive: bool = False) -> None:
    """Write a secret file with owner-only access. ``exclusive`` refuses to overwrite an existing file.
    Non-exclusive writes are atomic (temp file + replace)."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(data, dict):
        data = json.dumps(data)
    raw = data.encode() if isinstance(data, str) else bytes(data)
    target = path if exclusive else path.with_name(path.name + ".tmp")
    flags = os.O_WRONLY | os.O_CREAT | (os.O_EXCL if exclusive else os.O_TRUNC) | getattr(os, "O_BINARY", 0)
    fd = os.open(target, flags, 0o600)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(raw)
        restrict(target)          # before the secret becomes visible under its final name
        if not exclusive:
            os.replace(target, path)
            restrict(path)        # Windows: replace may re-apply parent inheritance; re-assert
    except Exception:
        for p in {target, path} if not exclusive else {target}:
            try:
                p.unlink()
            except OSError:
                pass
        raise


def protection_status(path: Path | str) -> dict:
    """What can actually be verified about ``path``'s access control on this platform."""
    path = Path(path)
    if not IS_WINDOWS:
        mode = path.stat().st_mode & 0o777
        return {"platform": "posix", "status": "restricted" if mode & 0o077 == 0 else "exposed",
                "detail": f"mode {mode:o}"}
    try:
        r = _icacls(str(path))
    except (OSError, subprocess.SubprocessError) as exc:
        return {"platform": "windows", "status": "unverifiable", "detail": f"icacls unavailable: {type(exc).__name__}"}
    if r.returncode != 0:
        return {"platform": "windows", "status": "unverifiable", "detail": f"icacls exit {r.returncode}"}
    out = r.stdout.lower()
    prefix = str(path).lower()
    aces = []
    for ln in out.splitlines():
        ln = ln.strip()
        if ln.startswith(prefix):      # first line is "<path> <first ACE>"; the path may contain "\\users\\"
            ln = ln[len(prefix):].strip()
        if ":(" in ln:
            aces.append(ln)
    inherited = any("(i)" in a for a in aces)
    broad = any(any(p in a.split(":(")[0] for p in _BROAD_PRINCIPALS) for a in aces)
    user = _windows_user().lower()
    others = [a for a in aces if user not in a and not a.split(":(")[0].strip().endswith(("system", "administrators"))]
    status = "restricted" if aces and not inherited and not broad and not others else "exposed"
    return {"platform": "windows", "status": status, "detail": f"{len(aces)} ACEs, inherited={inherited}"}
