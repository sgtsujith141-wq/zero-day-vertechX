"""SQLite initialisation. Phase 1: metadata + audit chain tables only.

Other tables are added by their owners via new migration entries appended to
MIGRATIONS (never edit an applied migration).
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

from backend.schemas.common import SCHEMA_VERSION

MIGRATIONS: list[tuple[int, str]] = [
    (
        1,
        """
        CREATE TABLE IF NOT EXISTS schema_meta (
            key   TEXT PRIMARY KEY,
            value TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS audit_events (
            sequence          INTEGER NOT NULL,
            exam_id           TEXT    NOT NULL,
            event_id          TEXT    NOT NULL UNIQUE,
            event_sha256      TEXT    NOT NULL,
            prev_event_sha256 TEXT    NOT NULL,
            body_json         TEXT    NOT NULL,
            PRIMARY KEY (exam_id, sequence)
        );
        """,
    ),
]


def connect(path: Path | str) -> sqlite3.Connection:
    if str(path) != ":memory:":
        Path(path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    if str(path) != ":memory:":
        conn.execute("PRAGMA journal_mode = WAL")
    return conn


def init_db(conn: sqlite3.Connection) -> int:
    """Apply pending migrations. Returns the resulting migration version."""
    conn.execute("CREATE TABLE IF NOT EXISTS _migrations (version INTEGER PRIMARY KEY)")
    applied = {r[0] for r in conn.execute("SELECT version FROM _migrations")}
    for version, sql in MIGRATIONS:
        if version in applied:
            continue
        conn.executescript(sql)
        conn.execute("INSERT INTO _migrations(version) VALUES (?)", (version,))
    conn.execute(
        "INSERT OR REPLACE INTO schema_meta(key, value) VALUES ('contract_schema_version', ?)", (SCHEMA_VERSION,)
    )
    conn.commit()
    return max(v for v, _ in MIGRATIONS)
