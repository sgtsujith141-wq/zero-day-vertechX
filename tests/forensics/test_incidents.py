"""Incident persistence for GhostBrain: append-only, idempotent, advice-only recommendations."""

import sqlite3

import pytest

from backend.core.database import connect, init_db
from backend.forensics.incidents import IncidentStore
from backend.forensics.vault import Actor, EvidenceForbidden, EvidenceInvalid, EvidenceNotFound

BRAIN, INV, OPER = Actor("ghostbrain", "svc"), Actor("investigator", "i"), Actor("operator", "o")


@pytest.fixture
def store(tmp_path):
    conn = connect(tmp_path / "db.sqlite3")
    init_db(conn)
    return IncidentStore(conn)


def test_open_is_idempotent_by_dedup_key(store):
    a, created = store.open_incident("EX-A1", dedup_key="leak:sha256:ab12", kind="leak", summary="s", actor=BRAIN)
    b, again = store.open_incident("EX-A1", dedup_key="leak:sha256:ab12", kind="leak", summary="s", actor=BRAIN)
    assert created and not again and a == b
    c, _ = store.open_incident("EX-B2", dedup_key="leak:sha256:ab12", kind="leak", summary="s", actor=BRAIN)
    assert c != a
    with pytest.raises(EvidenceForbidden):
        store.open_incident("EX-A1", dedup_key="k", kind="leak", summary="s", actor=OPER)


def test_entries_idempotent_and_conflicting_reuse_rejected(store):
    iid, _ = store.open_incident("EX-A1", dedup_key="k1", kind="leak", summary="s", actor=BRAIN)
    e1, new = store.append("EX-A1", iid, entry_type="correlation", idempotency_key="evt:1", body={"score": 0.4}, actor=BRAIN)
    e2, dup = store.append("EX-A1", iid, entry_type="correlation", idempotency_key="evt:1", body={"score": 0.4}, actor=BRAIN)
    assert new and not dup and e1 == e2
    with pytest.raises(EvidenceInvalid, match="different content"):
        store.append("EX-A1", iid, entry_type="correlation", idempotency_key="evt:1", body={"score": 0.9}, actor=BRAIN)


def test_recommendations_never_executable_and_reviews_human_only(store):
    iid, _ = store.open_incident("EX-A1", dedup_key="k2", kind="leak", summary="s", actor=BRAIN)
    store.append("EX-A1", iid, entry_type="recommendation", idempotency_key="r1",
                 body={"action": "suspend_centre", "requires_human_authorization": False, "executed": True}, actor=BRAIN)
    rec = store.get("EX-A1", iid, INV)["entries"][0]["body"]
    assert rec["requires_human_authorization"] is True and rec["executed"] is False
    assert "hypothesis" in rec["interpretation"]
    with pytest.raises(EvidenceForbidden):
        store.append("EX-A1", iid, entry_type="human_review", idempotency_key="h1", body={"decision": "accepted"},
                     actor=BRAIN)
    store.append("EX-A1", iid, entry_type="human_review", idempotency_key="h1", body={"decision": "accepted"}, actor=INV)
    rev = store.get("EX-A1", iid, INV)["entries"][1]["body"]
    assert rev["operational_action_executed"] is False


def test_secret_fields_rejected_and_scope_enforced(store):
    iid, _ = store.open_incident("EX-A1", dedup_key="k3", kind="leak", summary="s", actor=BRAIN)
    for body in ({"token_b64": "x"}, {"nested": {"share_hex": "y"}}, {"list": [{"private_key": "z"}]}):
        with pytest.raises(EvidenceInvalid):
            store.append("EX-A1", iid, entry_type="note", idempotency_key="n", body=body, actor=BRAIN)
    with pytest.raises(EvidenceNotFound):
        store.get("EX-B2", iid, INV)
    store.append("EX-A1", iid, entry_type="note", idempotency_key="ok", body={"text": "fine"}, actor=BRAIN)
    with pytest.raises(sqlite3.DatabaseError):
        store.conn.execute("DELETE FROM forensic_incidents")
    with pytest.raises(sqlite3.DatabaseError):
        store.conn.execute("UPDATE forensic_incident_entries SET body_json='{}'")
