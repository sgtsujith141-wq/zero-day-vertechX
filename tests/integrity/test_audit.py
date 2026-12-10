"""R18: signed, hash-chained audit with sync, checkpoints and tamper detection."""

import json
import sqlite3

import pytest

from backend.core.database import connect, init_db
from backend.integrity.audit import AuditStore, ChainWriter, verify_chain
from backend.schemas.models import AuditAction, AuditEvent
from backend.security.keystore import new_signing
from tests.harness import EXAM, build, to_state


@pytest.fixture
def chain():
    key = new_signing("C001")
    events = []
    w = ChainWriter("centre", "C001", key.private, key.public, None, events.append)
    for i in range(6):
        w.append(EXAM, AuditAction.CANDIDATE_RESPONSE, centre_id="C001", details={"question_id": f"Q{i:04d}"})
    return key, events, w


def _mut(ev: AuditEvent, **upd) -> AuditEvent:
    return AuditEvent.model_validate({**ev.model_dump(mode="json"), **upd})


def test_valid_chain_verifies(chain):
    key, events, _ = chain
    rep = verify_chain(events, key.public)
    assert rep.ok and rep.length == 6 and rep.head == events[-1].event_sha256


def test_modified_event_detected(chain):
    key, events, _ = chain
    bad = events[:2] + [_mut(events[2], details={"question_id": "Q9999"})] + events[3:]
    assert not verify_chain(bad, key.public).ok
    bad = events[:2] + [_mut(events[2], timestamp="2020-01-01T00:00:00Z")] + events[3:]  # local time is signed
    assert not verify_chain(bad, key.public).ok


def test_reordered_inserted_removed_detected(chain):
    key, events, _ = chain
    assert not verify_chain([events[0], events[2], events[1]] + events[3:], key.public).ok
    assert not verify_chain(events[:3] + events[4:], key.public).ok  # removed from the middle


def test_forged_signature_detected(chain):
    key, events, _ = chain
    other = new_signing("C002")
    assert not verify_chain(events, other.public).ok
    assert not verify_chain(events[:1] + [_mut(events[1], signature_b64=events[0].signature_b64)] + events[2:],
                            key.public).ok


def test_received_at_not_covered_by_actor_signature(chain):
    key, events, _ = chain
    stamped = [e.model_copy(update={"received_at": "2027-03-01T10:00:00Z"}) for e in events]
    assert verify_chain(stamped, key.public).ok


def test_truncation_and_rewrite_need_a_checkpoint(chain):
    """Limitation made explicit: hash chaining alone cannot detect tail truncation or a full rewrite
    by the legitimate (compromised) signer; an independently retained checkpoint does."""
    key, events, _ = chain
    checkpoint = (4, events[4].event_sha256)
    assert verify_chain(events[:3], key.public).ok  # truncated: still internally consistent
    assert not verify_chain(events[:3], key.public, checkpoint=checkpoint).ok
    rewritten = []
    w = ChainWriter("centre", "C001", key.private, key.public, None, rewritten.append)
    for i in range(6):
        w.append(EXAM, AuditAction.CANDIDATE_RESPONSE, centre_id="C001", details={"question_id": f"Q{i + 100:04d}"})
    assert verify_chain(rewritten, key.public).ok  # a compromised signer can rewrite consistently ...
    assert not verify_chain(rewritten, key.public, checkpoint=checkpoint).ok  # ... but not past a checkpoint


def test_secret_like_details_refused(chain):
    _, _, w = chain
    for k in ("token_b64", "share_hex", "private_key", "pin", "stem", "correct_option"):
        with pytest.raises(ValueError):
            w.append(EXAM, AuditAction.INVALID_TOKEN, details={k: "x"})


@pytest.fixture
def store(tmp_path, chain):
    key, _, _ = chain
    conn = connect(tmp_path / "a.sqlite3")
    init_db(conn)
    return AuditStore(conn, lambda actor: key.public if actor == "C001" else None)


def test_sync_idempotent_gap_conflict(store, chain):
    key, events, _ = chain
    r = store.ingest(events[:3])
    assert (r.accepted, r.rejected) == (3, 0)
    assert store.ingest(events[:3]).duplicates == 3  # repeated sync
    gap = store.ingest(events[4:])
    assert gap.accepted == 0 and gap.rejected == 2  # missing record #3
    assert store.ingest(events[3:]).accepted == 3
    fork = []
    w = ChainWriter("centre", "C001", key.private, key.public, (1, events[1].event_sha256), fork.append)
    w.append(EXAM, AuditAction.CONNECTIVITY_CHANGED, details={"online": False})
    c = store.ingest(fork)
    assert c.conflicts == 1 and store.conn.execute("SELECT COUNT(*) FROM audit_conflicts").fetchone()[0] == 1
    tampered = store.ingest([_mut(events[5], details={"x": 1})])
    assert tampered.rejected == 1
    unknown = store.ingest([_mut(events[0], actor_id="C999")])
    assert unknown.rejected == 1
    assert store.verify("C001").ok and store.verify("C001").length == 6


def test_store_is_append_only(store, chain):
    _, events, _ = chain
    store.ingest(events)
    with pytest.raises(sqlite3.DatabaseError):
        store.conn.execute("UPDATE audit_events SET body_json='{}'")
    with pytest.raises(sqlite3.DatabaseError):
        store.conn.execute("DELETE FROM audit_events")


def test_checkpoint_detects_later_inconsistency(store, chain):
    _, events, _ = chain
    store.ingest(events)
    store.checkpoint("C001")
    assert store.verify("C001").ok
    store.conn.execute("INSERT INTO audit_checkpoints VALUES ('C001', 2, ?, 'x', NULL)", ("0" * 64,))
    assert store.verify("C001").ok  # latest checkpoint (seq 5) still matches
    store.conn.execute("INSERT INTO audit_checkpoints VALUES ('C001', 99, ?, 'x', NULL)", ("1" * 64,))
    assert not store.verify("C001").ok  # chain shorter than a retained checkpoint => truncation


def test_full_flow_audit_has_no_secrets_and_verifies(tmp_path):
    env = to_state(build(tmp_path, 6, 2), "RELEASE_READY")
    env.after_T()
    s = env.system
    tok = s.issue_offline_token(EXAM, "C006")["token_b64"]
    online = s.release_online(EXAM, "C001")
    blob = s.conn.execute("SELECT group_concat(body_json, '') FROM audit_events").fetchone()[0]
    assert tok not in blob and online.time_factor_hex not in blob
    for sh in online.shares:
        assert sh.share_hex not in blob
    for path in (env.tmp / "data" / "central").glob("*.json"):
        d = json.loads(path.read_text())
        if "private_b64" in d:
            assert d["private_b64"] not in blob
    actions = {json.loads(r[0])["action"] for r in s.conn.execute("SELECT body_json FROM audit_events")}
    for a in ("exam_created", "papers_generated", "papers_allocated", "selection_confirmed", "selection_fallback",
              "assignments_frozen", "package_encrypted", "package_distributed", "trustee_approved",
              "time_factor_published", "release_online", "release_offline_token_issued"):
        assert a in actions, a
    assert s.audit.verify("central-authority").ok
