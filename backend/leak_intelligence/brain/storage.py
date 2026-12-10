"""Separate Member 3 SQLite persistence layer for GhostBrain incidents and evidence."""

from __future__ import annotations

import json
import sqlite3
import threading
from pathlib import Path
from typing import Any


class GhostBrainStorage:
    """Parameterized, transactional SQLite store isolated from Member 1's DB."""

    def __init__(self, db_path: str | Path = ":memory:") -> None:
        self.db_path = str(db_path)
        if self.db_path != ":memory:":
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        with self._lock, self._conn:
            self._conn.execute("PRAGMA foreign_keys = ON;")
            self._conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS incidents (
                    incident_id TEXT PRIMARY KEY,
                    exam_id TEXT NOT NULL,
                    state TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    retry_count INTEGER NOT NULL DEFAULT 0,
                    last_error TEXT,
                    latest_assessment_version INTEGER NOT NULL DEFAULT 0
                );

                CREATE TABLE IF NOT EXISTS incident_transitions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    incident_id TEXT NOT NULL REFERENCES incidents(incident_id),
                    from_state TEXT,
                    to_state TEXT NOT NULL,
                    reason TEXT NOT NULL,
                    timestamp TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS security_events (
                    event_id TEXT PRIMARY KEY,
                    content_sha256 TEXT NOT NULL,
                    exam_id TEXT NOT NULL,
                    category TEXT NOT NULL,
                    provenance TEXT NOT NULL,
                    received_at TEXT NOT NULL,
                    event_json TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS incident_events (
                    incident_id TEXT NOT NULL REFERENCES incidents(incident_id),
                    event_id TEXT NOT NULL REFERENCES security_events(event_id),
                    PRIMARY KEY (incident_id, event_id)
                );

                CREATE TABLE IF NOT EXISTS custody_records (
                    evidence_id TEXT NOT NULL,
                    incident_id TEXT NOT NULL REFERENCES incidents(incident_id),
                    original_sha256 TEXT NOT NULL,
                    record_json TEXT NOT NULL,
                    PRIMARY KEY (evidence_id, incident_id)
                );

                CREATE TABLE IF NOT EXISTS assessments (
                    incident_id TEXT NOT NULL REFERENCES incidents(incident_id),
                    version INTEGER NOT NULL,
                    created_at TEXT NOT NULL,
                    assessment_json TEXT NOT NULL,
                    leak_report_json TEXT,
                    PRIMARY KEY (incident_id, version)
                );

                CREATE TABLE IF NOT EXISTS recommendations (
                    action_id TEXT PRIMARY KEY,
                    incident_id TEXT NOT NULL REFERENCES incidents(incident_id),
                    idempotency_key TEXT NOT NULL UNIQUE,
                    rec_json TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS pending_jobs (
                    job_id TEXT PRIMARY KEY,
                    incident_id TEXT NOT NULL REFERENCES incidents(incident_id),
                    leak_submission_json TEXT,
                    status TEXT NOT NULL,
                    retry_count INTEGER NOT NULL DEFAULT 0,
                    last_error TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                """
            )

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def create_incident(self, incident_id: str, exam_id: str, state: str, now: str, reason: str) -> None:
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT INTO incidents (incident_id, exam_id, state, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
                (incident_id, exam_id, state, now, now),
            )
            self._conn.execute(
                "INSERT INTO incident_transitions (incident_id, from_state, to_state, reason, timestamp) VALUES (?, ?, ?, ?, ?)",
                (incident_id, None, state, reason, now),
            )

    def get_incident(self, incident_id: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM incidents WHERE incident_id = ?", (incident_id,)
            ).fetchone()
            return dict(row) if row else None

    def list_incidents(self, *, exam_id: str | None = None) -> list[dict[str, Any]]:
        with self._lock:
            if exam_id:
                rows = self._conn.execute(
                    "SELECT * FROM incidents WHERE exam_id = ? ORDER BY created_at ASC", (exam_id,)
                ).fetchall()
            else:
                rows = self._conn.execute("SELECT * FROM incidents ORDER BY created_at ASC").fetchall()
            return [dict(r) for r in rows]

    def update_incident_state(
        self,
        incident_id: str,
        from_state: str,
        to_state: str,
        reason: str,
        now: str,
        *,
        increment_retry: bool = False,
        last_error: str | None = None,
    ) -> None:
        with self._lock, self._conn:
            if increment_retry:
                self._conn.execute(
                    "UPDATE incidents SET state = ?, updated_at = ?, retry_count = retry_count + 1, last_error = ? WHERE incident_id = ?",
                    (to_state, now, last_error, incident_id),
                )
            else:
                self._conn.execute(
                    "UPDATE incidents SET state = ?, updated_at = ?, last_error = ? WHERE incident_id = ?",
                    (to_state, now, last_error, incident_id),
                )
            self._conn.execute(
                "INSERT INTO incident_transitions (incident_id, from_state, to_state, reason, timestamp) VALUES (?, ?, ?, ?, ?)",
                (incident_id, from_state, to_state, reason, now),
            )

    def get_transitions(self, incident_id: str) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT from_state, to_state, reason, timestamp FROM incident_transitions WHERE incident_id = ? ORDER BY id ASC",
                (incident_id,),
            ).fetchall()
            return [dict(r) for r in rows]

    def save_event(
        self,
        *,
        event_id: str,
        content_sha256: str,
        exam_id: str,
        category: str,
        provenance: str,
        received_at: str,
        event_dict: dict[str, Any],
    ) -> None:
        with self._lock, self._conn:
            self._conn.execute(
                """
                INSERT OR IGNORE INTO security_events
                (event_id, content_sha256, exam_id, category, provenance, received_at, event_json)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (event_id, content_sha256, exam_id, category, provenance, received_at, json.dumps(event_dict, sort_keys=True)),
            )

    def link_event(self, incident_id: str, event_id: str) -> None:
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT OR IGNORE INTO incident_events (incident_id, event_id) VALUES (?, ?)",
                (incident_id, event_id),
            )

    def get_incident_events(self, incident_id: str) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT e.event_json FROM security_events e
                JOIN incident_events ie ON e.event_id = ie.event_id
                WHERE ie.incident_id = ?
                ORDER BY e.received_at ASC, e.event_id ASC
                """,
                (incident_id,),
            ).fetchall()
            return [json.loads(r["event_json"]) for r in rows]

    def save_custody_record(
        self, *, evidence_id: str, incident_id: str, original_sha256: str, record_dict: dict[str, Any]
    ) -> None:
        with self._lock, self._conn:
            self._conn.execute(
                """
                INSERT OR IGNORE INTO custody_records (evidence_id, incident_id, original_sha256, record_json)
                VALUES (?, ?, ?, ?)
                """,
                (evidence_id, incident_id, original_sha256, json.dumps(record_dict, sort_keys=True)),
            )

    def save_assessment(
        self,
        *,
        incident_id: str,
        now: str,
        assessment_dict: dict[str, Any],
        leak_report_dict: dict[str, Any] | None = None,
    ) -> int:
        with self._lock, self._conn:
            row = self._conn.execute(
                "SELECT latest_assessment_version FROM incidents WHERE incident_id = ?", (incident_id,)
            ).fetchone()
            next_ver = (row["latest_assessment_version"] if row else 0) + 1
            self._conn.execute(
                """
                INSERT INTO assessments (incident_id, version, created_at, assessment_json, leak_report_json)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    incident_id,
                    next_ver,
                    now,
                    json.dumps(assessment_dict, sort_keys=True),
                    json.dumps(leak_report_dict, sort_keys=True) if leak_report_dict else None,
                ),
            )
            self._conn.execute(
                "UPDATE incidents SET latest_assessment_version = ?, updated_at = ? WHERE incident_id = ?",
                (next_ver, now, incident_id),
            )
            return next_ver

    def get_assessments(self, incident_id: str) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT version, created_at, assessment_json, leak_report_json FROM assessments WHERE incident_id = ? ORDER BY version ASC",
                (incident_id,),
            ).fetchall()
            out = []
            for r in rows:
                out.append({
                    "version": r["version"],
                    "created_at": r["created_at"],
                    "assessment": json.loads(r["assessment_json"]),
                    "leak_report": json.loads(r["leak_report_json"]) if r["leak_report_json"] else None,
                })
            return out

    def save_recommendations(self, incident_id: str, recs: list[dict[str, Any]]) -> None:
        with self._lock, self._conn:
            for rec in recs:
                self._conn.execute(
                    """
                    INSERT OR IGNORE INTO recommendations (action_id, incident_id, idempotency_key, rec_json)
                    VALUES (?, ?, ?, ?)
                    """,
                    (rec["action_id"], incident_id, rec["idempotency_key"], json.dumps(rec, sort_keys=True)),
                )

    def get_recommendations(self, incident_id: str) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT rec_json FROM recommendations WHERE incident_id = ? ORDER BY action_id ASC",
                (incident_id,),
            ).fetchall()
            return [json.loads(r["rec_json"]) for r in rows]

    def enqueue_job(self, *, job_id: str, incident_id: str, leak_submission_dict: dict[str, Any] | None, now: str) -> None:
        with self._lock, self._conn:
            self._conn.execute(
                """
                INSERT OR IGNORE INTO pending_jobs
                (job_id, incident_id, leak_submission_json, status, retry_count, created_at, updated_at)
                VALUES (?, ?, ?, 'pending', 0, ?, ?)
                """,
                (
                    job_id,
                    incident_id,
                    json.dumps(leak_submission_dict, sort_keys=True) if leak_submission_dict else None,
                    now,
                    now,
                ),
            )

    def list_pending_jobs(self, *, max_retries: int = 3) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM pending_jobs WHERE status IN ('pending', 'retryable_failed') AND retry_count < ? ORDER BY created_at ASC",
                (max_retries,),
            ).fetchall()
            return [dict(r) for r in rows]

    def mark_job_done(self, job_id: str, now: str) -> None:
        with self._lock, self._conn:
            self._conn.execute(
                "UPDATE pending_jobs SET status = 'done', updated_at = ? WHERE job_id = ?",
                (now, job_id),
            )

    def mark_job_failed(self, job_id: str, error: str, now: str, *, retryable: bool = True) -> None:
        status = "retryable_failed" if retryable else "failed"
        with self._lock, self._conn:
            self._conn.execute(
                "UPDATE pending_jobs SET status = ?, retry_count = retry_count + 1, last_error = ?, updated_at = ? WHERE job_id = ?",
                (status, error, now, job_id),
            )
