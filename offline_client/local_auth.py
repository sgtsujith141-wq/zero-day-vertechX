"""Centre-local authentication (D051). Works with the central link disconnected.

* Operators (superintendents) have centre-local accounts: scrypt password hashes in the centre DB, created
  with ``python -m offline_client operator-add``. Login yields a random session secret delivered as an
  HttpOnly, SameSite=Strict cookie (Secure over HTTPS); only its SHA-256 is stored. 8 h absolute and 30 min
  idle lifetime, lockout after 5 failures for 15 min. The static operator token remains for CLI/scripts.
* Candidates: admit-card PIN (verified against the signed roster) with per-candidate lockout. Each login
  issues a fresh session secret (cookie) and invalidates the previous one, so a session id alone never
  authorizes anything and an older browser/terminal loses access when the candidate resumes elsewhere.
* Clock: a persisted high-water mark; time used for deadlines never moves backwards on this server.
"""
from __future__ import annotations

import hashlib
import hmac
import secrets
import sqlite3
import threading
from datetime import datetime, timedelta, timezone

OP_COOKIE = "gp_op"
CAND_COOKIE = "gp_cand"
SESSION_TTL = timedelta(hours=8)
IDLE_TTL = timedelta(minutes=30)
MAX_FAILURES = 5
LOCKOUT = timedelta(minutes=15)
USERNAME_CHARS = set("abcdefghijklmnopqrstuvwxyz0123456789._-")

SCHEMA = """
CREATE TABLE IF NOT EXISTS operators (username TEXT PRIMARY KEY, salt_hex TEXT NOT NULL, pw_hex TEXT NOT NULL,
    created_at TEXT NOT NULL, failures INTEGER NOT NULL DEFAULT 0, locked_until TEXT, status TEXT NOT NULL DEFAULT 'active');
CREATE TABLE IF NOT EXISTS operator_sessions (token_sha TEXT PRIMARY KEY, username TEXT NOT NULL,
    created_at TEXT NOT NULL, expires_at TEXT NOT NULL, last_seen TEXT NOT NULL, revoked INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS candidate_auth (candidate_id TEXT PRIMARY KEY, failures INTEGER NOT NULL DEFAULT 0,
    locked_until TEXT);
CREATE TABLE IF NOT EXISTS clock_hwm (id INTEGER PRIMARY KEY CHECK (id = 1), hwm TEXT NOT NULL);
"""


def iso(t: datetime) -> str:
    return t.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def parse(ts: str) -> datetime:
    return datetime.fromisoformat(ts.replace("Z", "+00:00"))


def sha(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()


def _pw_hash(password: str, salt: bytes) -> str:
    return hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1).hex()


class LocalClock:
    """Monotonic wall clock for deadlines: max(system UTC, persisted high-water mark)."""

    def __init__(self, db: sqlite3.Connection, lock: threading.RLock, source=None):
        self.db, self.lock = db, lock
        self.source = source or (lambda: datetime.now(timezone.utc))

    def now(self) -> datetime:
        with self.lock:
            t = self.source()
            row = self.db.execute("SELECT hwm FROM clock_hwm WHERE id=1").fetchone()
            if row and parse(row[0]) > t:
                return parse(row[0])  # system clock moved backwards: never go back in time
            self.db.execute("INSERT INTO clock_hwm VALUES (1, ?) ON CONFLICT(id) DO UPDATE SET hwm=excluded.hwm",
                            (iso(t),))
            self.db.commit()
            return t


class AuthFailure(Exception):
    def __init__(self, status: int, code: str, detail: str):
        super().__init__(detail)
        self.status, self.code, self.detail = status, code, detail


class LocalAuth:
    def __init__(self, db: sqlite3.Connection, lock: threading.RLock, clock: LocalClock):
        self.db, self.lock, self.clock = db, lock, clock
        with lock:
            db.executescript(SCHEMA)
            db.commit()

    # ------------------------------------------------------------------ operators
    def add_operator(self, username: str, password: str) -> None:
        if not (2 <= len(username) <= 64 and set(username) <= USERNAME_CHARS):
            raise ValueError("username must be 2-64 chars of a-z 0-9 . _ -")
        if len(password) < 12:
            raise ValueError("password must be at least 12 characters")
        salt = secrets.token_bytes(16)
        with self.lock:
            self.db.execute("INSERT INTO operators(username, salt_hex, pw_hex, created_at) VALUES (?,?,?,?) "
                            "ON CONFLICT(username) DO UPDATE SET salt_hex=excluded.salt_hex, pw_hex=excluded.pw_hex, "
                            "failures=0, locked_until=NULL",
                            (username, salt.hex(), _pw_hash(password, salt), iso(self.clock.now())))
            self.db.execute("UPDATE operator_sessions SET revoked=1 WHERE username=?", (username,))
            self.db.commit()

    def operator_count(self) -> int:
        return self.db.execute("SELECT COUNT(*) FROM operators WHERE status='active'").fetchone()[0]

    def operator_login(self, username: str, password: str) -> tuple[str, str]:
        with self.lock:
            now = self.clock.now()
            row = self.db.execute("SELECT salt_hex, pw_hex, failures, locked_until, status FROM operators "
                                  "WHERE username=?", (username,)).fetchone()
            if row is None:
                _pw_hash(password, b"\0" * 16)  # equalise timing for unknown users
                raise AuthFailure(401, "invalid_credentials", "invalid username or password")
            if row[4] != "active":
                raise AuthFailure(403, "account_suspended", "account suspended")
            if row[3] and parse(row[3]) > now:
                raise AuthFailure(423, "account_locked", "account temporarily locked after repeated failures")
            if not hmac.compare_digest(_pw_hash(password, bytes.fromhex(row[0])), row[1]):
                fails = row[2] + 1
                locked = iso(now + LOCKOUT) if fails >= MAX_FAILURES else None
                self.db.execute("UPDATE operators SET failures=?, locked_until=? WHERE username=?",
                                (0 if locked else fails, locked, username))
                self.db.commit()
                raise AuthFailure(401, "invalid_credentials", "invalid username or password")
            self.db.execute("UPDATE operators SET failures=0, locked_until=NULL WHERE username=?", (username,))
            token = "gpo_" + secrets.token_urlsafe(32)
            self.db.execute("INSERT INTO operator_sessions VALUES (?,?,?,?,?,0)",
                            (sha(token), username, iso(now), iso(now + SESSION_TTL), iso(now)))
            self.db.commit()
            return token, iso(now + SESSION_TTL)

    def operator_resolve(self, token: str | None) -> str | None:
        if not token or not token.startswith("gpo_"):
            return None
        with self.lock:
            now = self.clock.now()
            r = self.db.execute("SELECT username, expires_at, last_seen, revoked FROM operator_sessions "
                                "WHERE token_sha=?", (sha(token),)).fetchone()
            if r is None or r[3] or parse(r[1]) <= now or now - parse(r[2]) > IDLE_TTL:
                return None
            st = self.db.execute("SELECT status FROM operators WHERE username=?", (r[0],)).fetchone()
            if st is None or st[0] != "active":
                return None
            self.db.execute("UPDATE operator_sessions SET last_seen=? WHERE token_sha=?", (iso(now), sha(token)))
            self.db.commit()
            return r[0]

    def operator_logout(self, token: str | None) -> None:
        if token:
            with self.lock:
                self.db.execute("UPDATE operator_sessions SET revoked=1 WHERE token_sha=?", (sha(token),))
                self.db.commit()

    # ------------------------------------------------------------------ candidates
    def candidate_check_lock(self, candidate_id: str) -> None:
        r = self.db.execute("SELECT locked_until FROM candidate_auth WHERE candidate_id=?", (candidate_id,)).fetchone()
        if r and r[0] and parse(r[0]) > self.clock.now():
            raise AuthFailure(423, "candidate_locked",
                              "too many failed attempts; ask the superintendent or wait 15 minutes")

    def candidate_failure(self, candidate_id: str) -> None:
        with self.lock:
            r = self.db.execute("SELECT failures FROM candidate_auth WHERE candidate_id=?", (candidate_id,)).fetchone()
            fails = (r[0] if r else 0) + 1
            locked = iso(self.clock.now() + LOCKOUT) if fails >= MAX_FAILURES else None
            self.db.execute("INSERT INTO candidate_auth VALUES (?,?,?) ON CONFLICT(candidate_id) DO UPDATE SET "
                            "failures=excluded.failures, locked_until=excluded.locked_until",
                            (candidate_id, 0 if locked else fails, locked))
            self.db.commit()

    def candidate_success(self, candidate_id: str) -> None:
        with self.lock:
            self.db.execute("DELETE FROM candidate_auth WHERE candidate_id=?", (candidate_id,))
            self.db.commit()

    def unlock_candidate(self, candidate_id: str) -> None:
        self.candidate_success(candidate_id)


def new_candidate_secret() -> str:
    return "gpc_" + secrets.token_urlsafe(32)
