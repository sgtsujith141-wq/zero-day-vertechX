"""Verified, exam-scoped, read-only audit snapshots and checkpoint/blockchain statuses."""

import sqlite3

import pytest

from backend.forensics.models import ChainAnchorStatus, CheckpointStatus, SyncStatus, VerificationStatus
from backend.forensics.reader import ForensicReader
from backend.schemas.models import AuditAction
from backend.security.keystore import new_signing
from tests.forensics.helpers import centre_writer, decrypt_details, emit_decrypt, reader
from tests.harness import EXAM, build, to_state


@pytest.fixture
def env(tmp_path):
    e = to_state(build(tmp_path, 6, 2), "RELEASE_READY")
    e.after_T()
    return e


def _chains(snap):
    return {c.chain_id: c for c in snap.chains}


def test_snapshot_verifies_and_reports_statuses(env):
    snap = reader(env).audit_snapshot(EXAM)
    c = _chains(snap)["central-authority"]
    assert c.chain_status == VerificationStatus.VERIFIED and c.length > 10 and not c.sequence_gaps
    assert c.checkpoint_status == CheckpointStatus.UNAVAILABLE  # none retained yet: not tampering
    assert c.anchor_status == ChainAnchorStatus.NOT_CONFIGURED and c.sync_status == SyncStatus.LOCAL
    assert c.signer_key_id
    assert all(v.status == VerificationStatus.VERIFIED and v.signature_valid for v in snap.events)
    assert {v.event.received_at is not None for v in snap.events} == {True}
    env.system.anchor_checkpoint(EXAM, "central-authority")
    c = _chains(reader(env).audit_snapshot(EXAM))["central-authority"]
    assert c.checkpoint_status == CheckpointStatus.VERIFIED and c.anchor_status == ChainAnchorStatus.NOT_CONFIGURED


def test_full_chain_verified_before_exam_filtering(env):
    s = env.system
    events = []
    w = centre_writer(env, "C003", events)
    w.append("EX-OTHER1", AuditAction.CANDIDATE_SESSION, centre_id="C003", details={"event": "started"})
    w.append(EXAM, AuditAction.CONNECTIVITY_CHANGED, centre_id="C003", details={"online": True})
    assert s.sync_audit(events)["accepted"] == 2
    snap = reader(env).audit_snapshot(EXAM)
    assert all(v.event.exam_id == EXAM for v in snap.events)
    c3 = _chains(snap)["C003"]
    assert c3.length == 2 and c3.chain_status == VerificationStatus.VERIFIED  # whole chain checked
    assert [v.event.sequence for v in snap.events if v.event.actor_id == "C003"] == [1]


def test_invalid_chain_and_events_are_not_presented_as_verified(env):
    s = env.system
    forged = emit_decrypt(env, "C004", decrypt_details(env, "C004"), key=new_signing("x").private)
    s.audit._insert(forged[0], "2027-03-01T09:00:00Z")
    s.conn.commit()
    snap = reader(env).audit_snapshot(EXAM)
    c4 = _chains(snap)["C004"]
    assert c4.chain_status == VerificationStatus.INVALID and c4.errors
    ev = next(v for v in snap.events if v.event.actor_id == "C004")
    assert ev.status == VerificationStatus.INVALID and ev.signature_valid is False


def test_unknown_signer_is_unverified(env):
    s = env.system
    k = new_signing("ghost")
    events = []
    from backend.integrity.audit import ChainWriter
    ChainWriter("centre", "C999", k.private, k.public, None, events.append).append(EXAM, AuditAction.CONNECTIVITY_CHANGED,
                                                                                 details={"online": True})
    s.audit._insert(events[0], "2027-03-01T09:00:00Z")
    s.conn.commit()
    c = _chains(reader(env).audit_snapshot(EXAM))["C999"]
    assert c.chain_status == VerificationStatus.UNVERIFIED and c.signer_key_id is None


def test_sequence_gap_and_checkpoint_truncation_detected(env):
    s = env.system
    events = []
    w = centre_writer(env, "C002", events)
    for i in range(3):
        w.append(EXAM, AuditAction.CONNECTIVITY_CHANGED, centre_id="C002", details={"online": bool(i % 2)})
    s.audit._insert(events[0], "2027-03-01T09:00:00Z")
    s.audit._insert(events[2], "2027-03-01T09:00:01Z")  # event 1 missing (bypassing ingest)
    s.conn.execute("INSERT INTO audit_checkpoints VALUES ('C002', 5, ?, '2027-03-01T09:00:02Z', NULL)", ("ab" * 32,))
    s.conn.commit()
    c = _chains(reader(env).audit_snapshot(EXAM))["C002"]
    assert c.chain_status == VerificationStatus.INVALID and c.sequence_gaps == [2]
    assert c.checkpoint_status == CheckpointStatus.MISMATCH
    assert c.checkpoints[0].detail == "chain truncated"


def test_conflicts_and_pending_sync_reported(env):
    s = env.system
    s.issue_offline_token(EXAM, "C006")
    first = emit_decrypt(env, "C006", decrypt_details(env, "C006"))
    s.sync_audit(first)
    fork = []
    # a second chain from genesis with the same key -> conflicting sequence 0 (fork)
    from backend.integrity.audit import ChainWriter
    from backend.security.primitives import ed25519_public_from_private
    priv = env.cred("C006").ed25519_private
    ChainWriter("centre", "C006", priv, ed25519_public_from_private(priv), None, fork.append).append(
        EXAM, AuditAction.CONNECTIVITY_CHANGED, centre_id="C006", details={"online": False})
    assert s.sync_audit(fork)["conflicts"] == 1
    snap = reader(env).audit_snapshot(EXAM)
    assert len(snap.conflicts) == 1 and _chains(snap)["C006"].conflicts == 1
    s.issue_offline_token(EXAM, "C005")
    assert _chains(reader(env).audit_snapshot(EXAM))["C005"].sync_status == SyncStatus.PENDING


def test_blockchain_unavailable_is_not_tampering(env):
    class DownChain:
        def get_checkpoint(self, *_):
            raise ConnectionError("node down")

    s = env.system
    s.audit.checkpoint("central-authority", tx_hash="0x" + "11" * 32)
    r = ForensicReader.from_system(s)
    r.chain = DownChain()
    c = _chains(r.audit_snapshot(EXAM))["central-authority"]
    assert c.anchor_status == ChainAnchorStatus.UNAVAILABLE
    assert c.chain_status == VerificationStatus.VERIFIED and c.checkpoint_status == CheckpointStatus.VERIFIED
    assert all(v.status == VerificationStatus.VERIFIED for v in r.audit_snapshot(EXAM).events)

    class WrongChain:
        def get_checkpoint(self, *_):
            return "00" * 32
    r.chain = WrongChain()
    assert _chains(r.audit_snapshot(EXAM))["central-authority"].anchor_status == ChainAnchorStatus.MISMATCH


def test_reader_is_read_only_and_snapshot_reference_is_stable(env):
    r = reader(env)
    with pytest.raises(sqlite3.OperationalError):
        r._connect().execute("INSERT INTO incidents(kind, detail, at) VALUES ('x','y','z')")
    a, b = r.audit_snapshot(EXAM), r.audit_snapshot(EXAM)
    assert a.snapshot_sha256 == b.snapshot_sha256
    env.system.log.append(EXAM, AuditAction.COMPLIANCE_RUN, details={"n": 1})
    assert r.audit_snapshot(EXAM).snapshot_sha256 != a.snapshot_sha256


def test_action_filter_and_unknown_exam(env):
    snap = reader(env).audit_snapshot(EXAM, actions={"trustee_approved"})
    assert snap.events and {v.event.action.value for v in snap.events} == {"trustee_approved"}
    with pytest.raises(LookupError):
        reader(env).audit_snapshot("EX-NOPE")
