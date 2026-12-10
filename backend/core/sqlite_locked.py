"""Thread-safe wrapper for ONE sqlite3 connection shared by a FastAPI thread pool.

The central API, the centre server and the time service each open one connection with check_same_thread=False
and use it from uvicorn's worker threads. Concurrent use of a single Python sqlite3 connection is not safe:
under load it raised `sqlite3.InterfaceError: bad parameter or other API misuse` and HTTP 500s (found in the
Phase 1 browser walkthrough, two dashboards polling at once).

LockedConnection serialises every statement on a re-entrant lock and materialises results while holding it,
so no cursor is read concurrently with another statement. `with conn:` holds the lock for the whole
transaction, so another thread can neither interleave statements into it nor be rolled back with it.
"""

from __future__ import annotations

import sqlite3
import threading
from typing import Any, Iterator


class _Result:
    """Materialised cursor: rows fetched under the lock; the cursor API the code base uses."""

    __slots__ = ("_rows", "_i", "rowcount", "lastrowid", "description")

    def __init__(self, cur: sqlite3.Cursor):
        self.description = cur.description
        self._rows = cur.fetchall() if cur.description is not None else []
        self.rowcount = cur.rowcount
        self.lastrowid = cur.lastrowid
        self._i = 0

    def fetchone(self) -> Any:
        if self._i >= len(self._rows):
            return None
        r = self._rows[self._i]
        self._i += 1
        return r

    def fetchall(self) -> list:
        out = self._rows[self._i:]
        self._i = len(self._rows)
        return out

    def fetchmany(self, size: int = 1) -> list:
        out = self._rows[self._i:self._i + size]
        self._i += len(out)
        return out

    def __iter__(self) -> Iterator:
        while (r := self.fetchone()) is not None:
            yield r


class LockedConnection:
    def __init__(self, conn: sqlite3.Connection):
        object.__setattr__(self, "_conn", conn)
        object.__setattr__(self, "_lock", threading.RLock())

    @property
    def raw(self) -> sqlite3.Connection:
        return self._conn

    def execute(self, sql: str, params: Any = ()) -> _Result:
        with self._lock:
            return _Result(self._conn.execute(sql, params))

    def executemany(self, sql: str, seq: Any) -> _Result:
        with self._lock:
            return _Result(self._conn.executemany(sql, seq))

    def executescript(self, script: str) -> _Result:
        with self._lock:
            return _Result(self._conn.executescript(script))

    def commit(self) -> None:
        with self._lock:
            self._conn.commit()

    def rollback(self) -> None:
        with self._lock:
            self._conn.rollback()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def __enter__(self) -> "LockedConnection":
        self._lock.acquire()
        try:
            self._conn.__enter__()
        except BaseException:
            self._lock.release()
            raise
        return self

    def __exit__(self, *exc: Any) -> Any:
        try:
            return self._conn.__exit__(*exc)
        finally:
            self._lock.release()

    def __getattr__(self, name: str) -> Any:  # row_factory, in_transaction, total_changes, ...
        return getattr(self._conn, name)

    def __setattr__(self, name: str, value: Any) -> None:
        setattr(self._conn, name, value)


def locked(conn: sqlite3.Connection) -> LockedConnection:
    return conn if isinstance(conn, LockedConnection) else LockedConnection(conn)
