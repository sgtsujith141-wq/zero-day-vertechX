"""Institutional accounts and sessions for the six-workspace frontend (final full-stack integration).

* Accounts: exam_authority, trustee (1-5), centre_admin (one centre), paper_setter (one setter id),
  security_ops. Candidates are not accounts here: they authenticate against their centre's local server
  with the PIN whose scrypt hash travels in the signed centre bundle.
* Passwords are stored as scrypt hashes; unknown usernames run the same KDF (no username oracle by timing).
* Five consecutive failures lock the account for LOCKOUT_S. Locked/suspended accounts cannot sign in.
* Sessions: opaque 256-bit bearer tokens. Only SHA-256(token) is stored. Absolute lifetime SESSION_TTL_S,
  idle timeout IDLE_TIMEOUT_S, revocation on logout, rotation on refresh.
* Second factor (OTP) is NOT implemented: there is no SMS/e-mail channel in this deployment. Login returns
  required_factors=["password"] and the OTP routes answer 501 otp_not_enabled. This is stated, not hidden.
* An account's backend capabilities are derived server-side from its role (CAPABILITIES); the frontend's
  role selection is only a hint and a mismatch is rejected.
"""

from __future__ import annotations

import hashlib
import hmac
import re
import secrets
import sqlite3
import time
from dataclasses import dataclass

from backend.integrity.audit import utc_now

ROLES = ("exam_authority", "trustee", "centre_admin", "paper_setter", "security_ops")
# Backend route roles each institutional role may act as (route guards use these names).
CAPABILITIES: dict[str, tuple[str, ...]] = {
    "exam_authority": ("admin", "operator"),
    "security_ops": ("investigator",),
    "trustee": (),
    "centre_admin": (),
    "paper_setter": (),
}
SESSION_TTL_S = 8 * 3600
IDLE_TIMEOUT_S = 30 * 60
REAUTH_TTL_S = 5 * 60
MAX_FAILURES = 5
LOCKOUT_S = 15 * 60
REAUTH_SCOPES = ("trustee_approval", "release_execute", "early_forensic_grant", "maintenance_policy")
_SCRYPT = dict(n=2**14, r=8, p=1, dklen=32)
_DUMMY_SALT = b"\x00" * 16
USERNAME_RE = re.compile(r"^[a-z][a-z0-9._-]{1,63}$")


class AuthError(Exception):
    def __init__(self, status: int, code: str, detail: str):
        super().__init__(detail)
        self.status, self.code, self.detail = status, code, detail


@dataclass(frozen=True)
class Principal:
    user_id: str
    username: str
    display_name: str
    role: str
    exam_id: str | None
    centre_id: str | None
    setter_id: str | None
    trustee_number: int | None
    session_id: str
    expires_at: float

    @property
    def capabilities(self) -> tuple[str, ...]:
        return CAPABILITIES.get(self.role, ())

    def profile(self) -> dict:
        return {"user_id": self.user_id, "username": self.username, "display_name": self.display_name,
                "role": self.role, "assigned_exam_id": self.exam_id, "assigned_centre_id": self.centre_id,
                "assigned_setter_id": self.setter_id, "assigned_trustee_number": self.trustee_number,
                "security_capabilities": list(self.capabilities)}


def _hash_pw(password: str, salt: bytes) -> str:
    return hashlib.scrypt(password.encode("utf-8"), salt=salt, **_SCRYPT).hex()


def _sha(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _iso(t: float) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t))


class AccountService:
    def __init__(self, conn: sqlite3.Connection, *, clock=time.time):
        self.conn = conn
        self.clock = clock

    # ------------------------------------------------------------------ provisioning
    def create_account(self, *, username: str, display_name: str, role: str, password: str,
                       exam_id: str | None = None, centre_id: str | None = None, setter_id: str | None = None,
                       trustee_number: int | None = None, synthetic: bool = True) -> str:
        if not USERNAME_RE.match(username):
            raise AuthError(422, "invalid_username", "username must be 2-64 chars: a-z 0-9 . _ -")
        if role not in ROLES:
            raise AuthError(422, "invalid_role", f"role must be one of {ROLES}")
        if len(password) < 12:
            raise AuthError(422, "weak_password", "password must be at least 12 characters")
        needs = {"trustee": trustee_number, "centre_admin": centre_id, "paper_setter": setter_id}
        if role in needs and needs[role] is None:
            raise AuthError(422, "missing_binding", f"{role} accounts must be bound to a {role} scope")
        if trustee_number is not None and not 1 <= trustee_number <= 5:
            raise AuthError(422, "invalid_trustee", "trustee number must be 1-5")
        salt = secrets.token_bytes(16)
        user_id = "usr-" + secrets.token_hex(6)
        try:
            self.conn.execute(
                "INSERT INTO accounts(user_id, username, display_name, role, exam_id, centre_id, setter_id, "
                "trustee_number, salt_hex, pw_scrypt_hex, synthetic, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                (user_id, username, display_name, role, exam_id, centre_id, setter_id, trustee_number, salt.hex(),
                 _hash_pw(password, salt), int(synthetic), utc_now()))
            self.conn.commit()
        except sqlite3.IntegrityError as exc:
            raise AuthError(409, "account_exists", f"username {username!r} already exists") from exc
        return user_id

    def set_password(self, username: str, password: str) -> None:
        if len(password) < 12:
            raise AuthError(422, "weak_password", "password must be at least 12 characters")
        salt = secrets.token_bytes(16)
        cur = self.conn.execute("UPDATE accounts SET salt_hex=?, pw_scrypt_hex=?, failed_attempts=0, locked_until=NULL "
                                "WHERE username=?", (salt.hex(), _hash_pw(password, salt), username))
        if cur.rowcount == 0:
            raise AuthError(404, "unknown_account", username)
        row = self.conn.execute("SELECT user_id FROM accounts WHERE username=?", (username,)).fetchone()
        self.conn.execute("UPDATE auth_sessions SET revoked=1 WHERE user_id=?", (row[0],))
        self.conn.commit()

    def set_status(self, username: str, status: str) -> None:
        cur = self.conn.execute("UPDATE accounts SET status=? WHERE username=?", (status, username))
        if cur.rowcount == 0:
            raise AuthError(404, "unknown_account", username)
        if status != "active":
            self.conn.execute("UPDATE auth_sessions SET revoked=1 WHERE user_id=(SELECT user_id FROM accounts "
                              "WHERE username=?)", (username,))
        self.conn.commit()

    def list_accounts(self) -> list[dict]:
        rows = self.conn.execute("SELECT user_id, username, display_name, role, exam_id, centre_id, setter_id, "
                                 "trustee_number, status, synthetic FROM accounts ORDER BY role, username")
        return [dict(r) for r in rows]

    # ------------------------------------------------------------------ login / sessions
    def login(self, identifier: str, password: str, *, role_hint: str | None = None,
              centre_hint: str | None = None) -> tuple[Principal, str]:
        now = self.clock()
        row = self.conn.execute("SELECT * FROM accounts WHERE username=?", (identifier.strip().lower(),)).fetchone()
        if row is None:
            _hash_pw(password, _DUMMY_SALT)  # equalise timing for unknown usernames
            raise AuthError(401, "invalid_credentials", "invalid username or password")
        if row["locked_until"] and row["locked_until"] > now:
            raise AuthError(423, "account_locked", "account temporarily locked after repeated failures")
        if not hmac.compare_digest(_hash_pw(password, bytes.fromhex(row["salt_hex"])), row["pw_scrypt_hex"]):
            fails = row["failed_attempts"] + 1
            locked = now + LOCKOUT_S if fails >= MAX_FAILURES else None
            self.conn.execute("UPDATE accounts SET failed_attempts=?, locked_until=? WHERE user_id=?",
                              (0 if locked else fails, locked, row["user_id"]))
            self.conn.commit()
            if locked:
                raise AuthError(423, "account_locked", "account temporarily locked after repeated failures")
            raise AuthError(401, "invalid_credentials", "invalid username or password")
        if row["status"] != "active":
            raise AuthError(403, "account_suspended", "account is suspended")
        if role_hint and role_hint != row["role"]:
            raise AuthError(403, "role_mismatch", "credential does not belong to the selected user type")
        if centre_hint and row["centre_id"] and centre_hint != row["centre_id"]:
            raise AuthError(403, "role_mismatch", "credential does not belong to the selected centre")
        self.conn.execute("UPDATE accounts SET failed_attempts=0, locked_until=NULL WHERE user_id=?", (row["user_id"],))
        token, session_id = self._new_session(row["user_id"], now)
        return self._principal(row, session_id, now + SESSION_TTL_S), token

    def _new_session(self, user_id: str, now: float, expires_at: float | None = None) -> tuple[str, str]:
        token = "gps_" + secrets.token_urlsafe(32)
        session_id = "ses-" + secrets.token_hex(8)
        self.conn.execute("INSERT INTO auth_sessions VALUES (?,?,?,?,?,?,0)",
                          (_sha(token), session_id, user_id, now, expires_at or now + SESSION_TTL_S, now))
        self.conn.commit()
        return token, session_id

    @staticmethod
    def _principal(row, session_id: str, expires_at: float) -> Principal:
        return Principal(row["user_id"], row["username"], row["display_name"], row["role"], row["exam_id"],
                         row["centre_id"], row["setter_id"], row["trustee_number"], session_id, expires_at)

    def resolve(self, token: str) -> Principal | None:
        """Bearer token -> Principal, or None if unknown/expired/idle/revoked/suspended."""
        if not token.startswith("gps_"):
            return None
        now = self.clock()
        s = self.conn.execute("SELECT * FROM auth_sessions WHERE token_sha256=?", (_sha(token),)).fetchone()
        if s is None or s["revoked"] or s["expires_at"] <= now or now - s["last_seen"] > IDLE_TIMEOUT_S:
            return None
        row = self.conn.execute("SELECT * FROM accounts WHERE user_id=?", (s["user_id"],)).fetchone()
        if row is None or row["status"] != "active":
            return None
        self.conn.execute("UPDATE auth_sessions SET last_seen=? WHERE token_sha256=?", (now, s["token_sha256"]))
        self.conn.commit()
        return self._principal(row, s["session_id"], s["expires_at"])

    def refresh(self, token: str) -> tuple[Principal, str]:
        p = self.resolve(token)
        if p is None:
            raise AuthError(401, "session_expired", "session missing, expired or revoked")
        self.conn.execute("UPDATE auth_sessions SET revoked=1 WHERE token_sha256=?", (_sha(token),))
        # Rotation only: the new token inherits the ORIGINAL absolute expiry (refresh never extends a session).
        new_token, session_id = self._new_session(p.user_id, self.clock(), expires_at=p.expires_at)
        row = self.conn.execute("SELECT * FROM accounts WHERE user_id=?", (p.user_id,)).fetchone()
        return self._principal(row, session_id, p.expires_at), new_token

    def logout(self, token: str) -> None:
        self.conn.execute("UPDATE auth_sessions SET revoked=1 WHERE token_sha256=?", (_sha(token),))
        self.conn.commit()

    def reauthenticate(self, principal: Principal, password: str, scope: str) -> tuple[str, float]:
        if scope not in REAUTH_SCOPES:
            raise AuthError(422, "invalid_scope", f"action_scope must be one of {REAUTH_SCOPES}")
        allowed = {"trustee_approval": ("trustee",), "release_execute": ("exam_authority", "centre_admin"),
                   "early_forensic_grant": ("exam_authority",), "maintenance_policy": ()}[scope]
        if principal.role not in allowed:
            raise AuthError(403, "scope_not_permitted", "role not permitted for this action scope")
        row = self.conn.execute("SELECT salt_hex, pw_scrypt_hex FROM accounts WHERE user_id=?",
                                (principal.user_id,)).fetchone()
        if not hmac.compare_digest(_hash_pw(password, bytes.fromhex(row[0])), row[1]):
            raise AuthError(401, "invalid_credentials", "password incorrect")
        token = "gpr_" + secrets.token_urlsafe(24)
        until = self.clock() + REAUTH_TTL_S
        self.conn.execute("INSERT INTO auth_reauth VALUES (?,?,?,?)", (_sha(token), principal.user_id, scope, until))
        self.conn.commit()
        return token, until

    def iso(self, t: float) -> str:
        return _iso(t)
