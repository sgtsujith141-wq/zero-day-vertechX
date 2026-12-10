"""SQLite initialisation and append-only migrations for the central authority.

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
    (
        2,
        """
        -- v1 audit_events was never written; replaced by a multi-chain layout.
        DROP TABLE IF EXISTS audit_events;
        CREATE TABLE audit_events (
            chain_id TEXT NOT NULL, sequence INTEGER NOT NULL, exam_id TEXT NOT NULL,
            event_id TEXT NOT NULL UNIQUE, event_sha256 TEXT NOT NULL, prev_event_sha256 TEXT NOT NULL,
            body_json TEXT NOT NULL, received_at TEXT NOT NULL, PRIMARY KEY (chain_id, sequence));
        CREATE TRIGGER audit_events_no_update BEFORE UPDATE ON audit_events
            BEGIN SELECT RAISE(ABORT, 'audit events are append-only'); END;
        CREATE TRIGGER audit_events_no_delete BEFORE DELETE ON audit_events
            BEGIN SELECT RAISE(ABORT, 'audit events are append-only'); END;
        CREATE TABLE audit_checkpoints (
            chain_id TEXT NOT NULL, sequence INTEGER NOT NULL, head_sha256 TEXT NOT NULL,
            created_at TEXT NOT NULL, tx_hash TEXT, PRIMARY KEY (chain_id, sequence));
        CREATE TABLE audit_conflicts (
            id INTEGER PRIMARY KEY AUTOINCREMENT, chain_id TEXT, sequence INTEGER, event_id TEXT,
            received_sha256 TEXT, existing_sha256 TEXT, reason TEXT, received_at TEXT);

        CREATE TABLE exams (
            exam_id TEXT PRIMARY KEY, release_at TEXT NOT NULL, state TEXT NOT NULL,
            synthetic INTEGER NOT NULL DEFAULT 0, time_epoch_public_b64 TEXT, time_commitment TEXT,
            created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
        CREATE TABLE exam_transitions (
            id INTEGER PRIMARY KEY AUTOINCREMENT, exam_id TEXT NOT NULL, from_state TEXT, to_state TEXT NOT NULL,
            actor TEXT NOT NULL, at TEXT NOT NULL);
        CREATE TABLE centres (
            centre_id TEXT PRIMARY KEY, json TEXT NOT NULL, connectivity TEXT NOT NULL, registered_at TEXT NOT NULL);
        CREATE TABLE centre_status (
            exam_id TEXT NOT NULL, centre_id TEXT NOT NULL, status TEXT NOT NULL, updated_at TEXT NOT NULL,
            PRIMARY KEY (exam_id, centre_id));

        -- CENTRAL-ONLY content
        CREATE TABLE questions (exam_id TEXT NOT NULL, question_id TEXT NOT NULL, json TEXT NOT NULL,
            PRIMARY KEY (exam_id, question_id));
        CREATE TABLE papers (exam_id TEXT NOT NULL, paper_id TEXT NOT NULL, json TEXT NOT NULL,
            paper_sha256 TEXT NOT NULL, PRIMARY KEY (exam_id, paper_id));
        CREATE TABLE fairness_reports (exam_id TEXT PRIMARY KEY, json TEXT NOT NULL);

        CREATE TABLE allocation_meta (
            exam_id TEXT PRIMARY KEY, allocation_commitment TEXT NOT NULL, fallback_commitment TEXT NOT NULL,
            fallback_seed_hex TEXT NOT NULL, fallback_revealed INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL);
        CREATE TRIGGER allocation_meta_immutable BEFORE UPDATE OF allocation_commitment, fallback_commitment,
            fallback_seed_hex ON allocation_meta BEGIN SELECT RAISE(ABORT, 'allocation is committed'); END;
        CREATE TRIGGER allocation_meta_no_delete BEFORE DELETE ON allocation_meta
            BEGIN SELECT RAISE(ABORT, 'allocation is committed'); END;
        CREATE TABLE allocations (
            exam_id TEXT NOT NULL, centre_id TEXT NOT NULL, paper_a TEXT NOT NULL, paper_b TEXT NOT NULL,
            paper_c TEXT NOT NULL, salt_hex TEXT NOT NULL, label_commitment TEXT NOT NULL,
            PRIMARY KEY (exam_id, centre_id));
        -- one row per allocated candidate: a paper can be allocated to at most one centre, in any slot
        CREATE TABLE allocation_papers (exam_id TEXT NOT NULL, paper_id TEXT NOT NULL, centre_id TEXT NOT NULL,
            slot TEXT NOT NULL, PRIMARY KEY (exam_id, paper_id));
        CREATE TRIGGER allocation_papers_no_update BEFORE UPDATE ON allocation_papers
            BEGIN SELECT RAISE(ABORT, 'allocations are committed'); END;
        CREATE TRIGGER allocation_papers_no_delete BEFORE DELETE ON allocation_papers
            BEGIN SELECT RAISE(ABORT, 'allocations are committed'); END;
        CREATE TRIGGER allocations_no_update BEFORE UPDATE ON allocations
            BEGIN SELECT RAISE(ABORT, 'allocations are committed'); END;
        CREATE TRIGGER allocations_no_delete BEFORE DELETE ON allocations
            BEGIN SELECT RAISE(ABORT, 'allocations are committed'); END;
        CREATE TABLE selections (
            exam_id TEXT NOT NULL, centre_id TEXT NOT NULL, label TEXT NOT NULL CHECK (label IN ('A','B','C')),
            method TEXT NOT NULL, signature_b64 TEXT, selected_at TEXT NOT NULL, PRIMARY KEY (exam_id, centre_id));
        CREATE TRIGGER selections_no_update BEFORE UPDATE ON selections
            BEGIN SELECT RAISE(ABORT, 'selection is final'); END;
        CREATE TRIGGER selections_no_delete BEFORE DELETE ON selections
            BEGIN SELECT RAISE(ABORT, 'selection is final'); END;
        CREATE TABLE selection_attempts (
            id INTEGER PRIMARY KEY AUTOINCREMENT, exam_id TEXT, centre_id TEXT, kind TEXT, at TEXT);

        CREATE TABLE assignments (exam_id TEXT NOT NULL, centre_id TEXT NOT NULL, json TEXT NOT NULL,
            PRIMARY KEY (exam_id, centre_id));
        CREATE TABLE packages (
            exam_id TEXT NOT NULL, centre_id TEXT NOT NULL, package_id TEXT NOT NULL UNIQUE, json TEXT NOT NULL,
            package_sha256 TEXT NOT NULL, PRIMARY KEY (exam_id, centre_id));
        CREATE TRIGGER packages_no_update BEFORE UPDATE ON packages
            BEGIN SELECT RAISE(ABORT, 'packages are immutable'); END;
        CREATE TABLE assignment_roots (exam_id TEXT PRIMARY KEY, json TEXT NOT NULL, created_at TEXT NOT NULL);
        CREATE TRIGGER assignment_roots_no_update BEFORE UPDATE ON assignment_roots
            BEGIN SELECT RAISE(ABORT, 'original assignment root is immutable'); END;
        CREATE TRIGGER assignment_roots_no_delete BEFORE DELETE ON assignment_roots
            BEGIN SELECT RAISE(ABORT, 'original assignment root is immutable'); END;

        CREATE TABLE approvals (exam_id TEXT NOT NULL, trustee_id INTEGER NOT NULL, json TEXT NOT NULL,
            received_at TEXT NOT NULL, PRIMARY KEY (exam_id, trustee_id));
        CREATE TABLE releases (
            exam_id TEXT NOT NULL, centre_id TEXT NOT NULL, channel TEXT NOT NULL, paper_id TEXT NOT NULL,
            token_sha256 TEXT NOT NULL, first_released_at TEXT NOT NULL, last_released_at TEXT NOT NULL,
            count INTEGER NOT NULL DEFAULT 1, PRIMARY KEY (exam_id, centre_id, channel));
        CREATE TABLE used_nonces (centre_id TEXT NOT NULL, nonce TEXT NOT NULL, at TEXT NOT NULL,
            PRIMARY KEY (centre_id, nonce));
        CREATE TABLE chain_anchors (
            id INTEGER PRIMARY KEY AUTOINCREMENT, exam_id TEXT NOT NULL, kind TEXT NOT NULL, ref TEXT NOT NULL,
            value TEXT NOT NULL, tx_hash TEXT NOT NULL, block_number INTEGER, created_at TEXT NOT NULL);
        CREATE TABLE incidents (
            id INTEGER PRIMARY KEY AUTOINCREMENT, exam_id TEXT, centre_id TEXT, kind TEXT NOT NULL,
            detail TEXT NOT NULL, at TEXT NOT NULL);
        """,
    ),
    (
        3,
        """
        -- GhostEvidence vault (M1, D033): metadata only; ciphertext lives in data/evidence/blobs.
        CREATE TABLE evidence_items (
            evidence_id TEXT PRIMARY KEY, exam_id TEXT NOT NULL, kind TEXT NOT NULL,
            parent_evidence_id TEXT, sha256 TEXT NOT NULL, media_type TEXT NOT NULL,
            declared_media_type TEXT, original_size INTEGER NOT NULL, original_name TEXT,
            collected_at TEXT NOT NULL, submitted_by TEXT NOT NULL, key_version INTEGER NOT NULL,
            storage_id TEXT NOT NULL UNIQUE, nonce_b64 TEXT NOT NULL UNIQUE, aad_sha256 TEXT NOT NULL);
        CREATE INDEX evidence_items_exam ON evidence_items(exam_id);
        CREATE TRIGGER evidence_items_no_update BEFORE UPDATE ON evidence_items
            BEGIN SELECT RAISE(ABORT, 'evidence records are immutable'); END;
        CREATE TRIGGER evidence_items_no_delete BEFORE DELETE ON evidence_items
            BEGIN SELECT RAISE(ABORT, 'evidence records cannot be deleted'); END;
        CREATE TABLE evidence_incidents (
            evidence_id TEXT NOT NULL, incident_id TEXT NOT NULL, exam_id TEXT NOT NULL,
            linked_at TEXT NOT NULL, linked_by TEXT NOT NULL, PRIMARY KEY (evidence_id, incident_id));
        CREATE TRIGGER evidence_incidents_no_update BEFORE UPDATE ON evidence_incidents
            BEGIN SELECT RAISE(ABORT, 'append-only'); END;
        CREATE TRIGGER evidence_incidents_no_delete BEFORE DELETE ON evidence_incidents
            BEGIN SELECT RAISE(ABORT, 'append-only'); END;
        CREATE TABLE evidence_custody (
            id INTEGER PRIMARY KEY AUTOINCREMENT, evidence_id TEXT, exam_id TEXT NOT NULL,
            operation TEXT NOT NULL, actor TEXT NOT NULL, outcome TEXT NOT NULL, detail TEXT,
            at TEXT NOT NULL, audit_event_id TEXT);
        CREATE TRIGGER evidence_custody_no_update BEFORE UPDATE ON evidence_custody
            BEGIN SELECT RAISE(ABORT, 'custody history is append-only'); END;
        CREATE TRIGGER evidence_custody_no_delete BEFORE DELETE ON evidence_custody
            BEGIN SELECT RAISE(ABORT, 'custody history is append-only'); END;

        -- Incident persistence for GhostBrain (M1 storage; M3 logic). Append-only records.
        CREATE TABLE forensic_incidents (
            incident_id TEXT PRIMARY KEY, exam_id TEXT NOT NULL, dedup_key TEXT NOT NULL,
            kind TEXT NOT NULL, summary TEXT NOT NULL, created_by TEXT NOT NULL, created_at TEXT NOT NULL,
            UNIQUE (exam_id, dedup_key));
        CREATE TRIGGER forensic_incidents_no_update BEFORE UPDATE ON forensic_incidents
            BEGIN SELECT RAISE(ABORT, 'append-only'); END;
        CREATE TRIGGER forensic_incidents_no_delete BEFORE DELETE ON forensic_incidents
            BEGIN SELECT RAISE(ABORT, 'append-only'); END;
        CREATE TABLE forensic_incident_entries (
            id INTEGER PRIMARY KEY AUTOINCREMENT, incident_id TEXT NOT NULL, exam_id TEXT NOT NULL,
            entry_type TEXT NOT NULL, idempotency_key TEXT NOT NULL, body_json TEXT NOT NULL,
            actor TEXT NOT NULL, at TEXT NOT NULL, UNIQUE (incident_id, idempotency_key));
        CREATE TRIGGER forensic_incident_entries_no_update BEFORE UPDATE ON forensic_incident_entries
            BEGIN SELECT RAISE(ABORT, 'append-only'); END;
        CREATE TRIGGER forensic_incident_entries_no_delete BEFORE DELETE ON forensic_incident_entries
            BEGIN SELECT RAISE(ABORT, 'append-only'); END;

        -- Explicit, scoped, expiring pre-release investigator access (admin-granted, audited).
        CREATE TABLE forensic_early_access (
            grant_id TEXT PRIMARY KEY, exam_id TEXT NOT NULL, incident_id TEXT NOT NULL,
            scopes TEXT NOT NULL, reason TEXT NOT NULL, granted_by TEXT NOT NULL,
            granted_at TEXT NOT NULL, expires_at TEXT NOT NULL);
        CREATE TRIGGER forensic_early_access_no_update BEFORE UPDATE ON forensic_early_access
            BEGIN SELECT RAISE(ABORT, 'append-only'); END;
        """,
    ),
    (
        4,
        """
        -- Optional generator-supplied candidate groups (M2): 3 papers that a single centre receives.
        -- Validated at ingest; preserved as units by the allocator (D036). Immutable.
        CREATE TABLE candidate_groups (
            exam_id TEXT NOT NULL, group_index INTEGER NOT NULL, paper_id TEXT NOT NULL,
            PRIMARY KEY (exam_id, paper_id));
        CREATE INDEX candidate_groups_idx ON candidate_groups(exam_id, group_index);
        CREATE TRIGGER candidate_groups_no_update BEFORE UPDATE ON candidate_groups
            BEGIN SELECT RAISE(ABORT, 'candidate groups are immutable'); END;
        CREATE TRIGGER candidate_groups_no_delete BEFORE DELETE ON candidate_groups
            BEGIN SELECT RAISE(ABORT, 'candidate groups are immutable'); END;
        """,
    ),
    (
        5,
        """
        -- Institutional accounts (final full-stack integration). Passwords: scrypt; sessions: only SHA-256 of
        -- the bearer token is stored. Candidates are NOT accounts here: they authenticate on the centre server.
        CREATE TABLE accounts (
            user_id TEXT PRIMARY KEY, username TEXT UNIQUE NOT NULL, display_name TEXT NOT NULL,
            role TEXT NOT NULL CHECK (role IN ('exam_authority','trustee','centre_admin','paper_setter','security_ops')),
            exam_id TEXT, centre_id TEXT, setter_id TEXT, trustee_number INTEGER,
            salt_hex TEXT NOT NULL, pw_scrypt_hex TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active','suspended')),
            failed_attempts INTEGER NOT NULL DEFAULT 0, locked_until REAL,
            synthetic INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL);
        CREATE TABLE auth_sessions (
            token_sha256 TEXT PRIMARY KEY, session_id TEXT UNIQUE NOT NULL, user_id TEXT NOT NULL,
            issued_at REAL NOT NULL, expires_at REAL NOT NULL, last_seen REAL NOT NULL,
            revoked INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE auth_reauth (
            token_sha256 TEXT PRIMARY KEY, user_id TEXT NOT NULL, scope TEXT NOT NULL, valid_until REAL NOT NULL);
        -- Question-setter drafts. Final bank ids are assigned only when GhostForge builds the bank.
        CREATE TABLE setter_questions (
            exam_id TEXT NOT NULL, draft_id TEXT NOT NULL, setter_id TEXT NOT NULL, topic_id TEXT NOT NULL,
            stem TEXT NOT NULL, stem_norm TEXT NOT NULL, options_json TEXT NOT NULL, correct_index INTEGER NOT NULL,
            difficulty_estimate REAL NOT NULL, status TEXT NOT NULL CHECK (status IN ('draft','submitted')),
            fingerprint TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
            PRIMARY KEY (exam_id, draft_id));
        CREATE UNIQUE INDEX setter_questions_stem ON setter_questions(exam_id, stem_norm);
        CREATE TABLE setter_portfolios (
            exam_id TEXT NOT NULL, setter_id TEXT NOT NULL, finalized_at TEXT NOT NULL,
            PRIMARY KEY (exam_id, setter_id));
        -- Central candidate roster. Only scrypt(PIN) is stored; the PIN is shown once at provisioning.
        CREATE TABLE roster (
            exam_id TEXT NOT NULL, centre_id TEXT NOT NULL, candidate_id TEXT NOT NULL,
            hall_id TEXT, terminal_id TEXT, salt_hex TEXT NOT NULL, pin_scrypt_hex TEXT NOT NULL,
            registration_status TEXT NOT NULL DEFAULT 'registered', created_at TEXT NOT NULL,
            PRIMARY KEY (exam_id, candidate_id));
        CREATE INDEX roster_centre ON roster(exam_id, centre_id);
        -- Trustee approval keys generated and held on the trustee's own device; central stores the public key.
        CREATE TABLE trustee_keys (
            trustee_id INTEGER PRIMARY KEY CHECK (trustee_id BETWEEN 1 AND 5), public_b64 TEXT NOT NULL,
            enrolled_at TEXT NOT NULL, enrolled_by TEXT NOT NULL);
        CREATE TRIGGER trustee_keys_no_update BEFORE UPDATE ON trustee_keys
            BEGIN SELECT RAISE(ABORT, 'trustee keys are immutable; reset the deployment to rotate'); END;
        """,
    ),
]


def connect(path: Path | str) -> sqlite3.Connection:
    """One connection per process, shared by the API thread pool: every statement is serialised (D056)."""
    from backend.core.sqlite_locked import locked
    if str(path) != ":memory:":
        Path(path).parent.mkdir(parents=True, exist_ok=True)
    conn = locked(sqlite3.connect(str(path), check_same_thread=False))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    if str(path) != ":memory:":
        conn.execute("PRAGMA journal_mode = WAL")
    return conn  # type: ignore[return-value]  # LockedConnection: the sqlite3.Connection API used here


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
