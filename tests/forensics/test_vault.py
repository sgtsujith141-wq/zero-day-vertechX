"""GhostEvidence vault: AES-256-GCM, context binding, authorization, custody, no plaintext on disk."""

import json
import sqlite3

import pytest

from tests.secret_files import assert_owner_only

from backend.core.database import connect, init_db
from backend.forensics.integration import EvidencePort
from backend.forensics.vault import (
    Actor,
    EvidenceForbidden,
    EvidenceInvalid,
    EvidenceNotFound,
    EvidenceTooLarge,
    EvidenceVault,
)

INV = Actor("investigator", "inv-1")
ADMIN = Actor("admin", "adm-1")
OPERATOR = Actor("operator", "op-1")
SECRET_TEXT = b"LEAKED-QUESTION-MARKER: what is the airspeed velocity?"


@pytest.fixture
def vault(tmp_path):
    conn = connect(tmp_path / "db.sqlite3")
    init_db(conn)
    audit = []
    v = EvidenceVault(conn, tmp_path / "evidence", audit=lambda exam, d: audit.append((exam, d)), max_bytes=4096)
    v.audit_log = audit
    return v


def test_store_retrieve_roundtrip_and_metadata(vault):
    rec = vault.store("EX-A1", SECRET_TEXT, INV, declared_media_type="application/pdf", original_name="leak.txt",
                      incident_id="INC-0001")
    assert rec.evidence_id.startswith("EVD-") and rec.exam_id == "EX-A1" and rec.kind == "original"
    assert rec.media_type.startswith("text/plain")  # sniffed from content, declared type kept separately
    assert rec.declared_media_type == "application/pdf" and rec.original_size == len(SECRET_TEXT)
    assert rec.key_version == 1 and rec.incident_ids == ("INC-0001",) and rec.submitted_by == "investigator:inv-1"
    assert vault.retrieve("EX-A1", rec.evidence_id, INV, purpose="attribution analysis") == SECRET_TEXT
    assert vault.verify("EX-A1", rec.evidence_id, ADMIN)["integrity_status"] == "intact"
    ops = [c["operation"] for c in vault.custody("EX-A1", rec.evidence_id, INV)]
    assert ops[:4] == ["store", "link_incident", "retrieve", "verify"]
    assert all("LEAKED" not in json.dumps(d) for _, d in vault.audit_log)


def test_no_plaintext_or_key_in_db_or_blob(vault, tmp_path):
    rec = vault.store("EX-A1", SECRET_TEXT, INV)
    for p in list((tmp_path / "evidence").rglob("*")) + [tmp_path / "db.sqlite3"]:
        if p.is_file():
            assert SECRET_TEXT not in p.read_bytes(), p
    key_b64 = json.loads((tmp_path / "evidence" / "vault_key.json").read_text())["keys"]["1"]
    assert key_b64.encode() not in (tmp_path / "db.sqlite3").read_bytes()
    assert_owner_only(tmp_path / "evidence" / "vault_key.json")
    assert "keys" not in repr(vault) and rec.evidence_id


def test_ciphertext_tampering_detected(vault):
    rec = vault.store("EX-A1", SECRET_TEXT, INV)
    storage = vault.conn.execute("SELECT storage_id FROM evidence_items WHERE evidence_id=?", (rec.evidence_id,)).fetchone()[0]
    blob = vault.blobs / f"{storage}.bin"
    data = bytearray(blob.read_bytes())
    data[5] ^= 0x01
    blob.write_bytes(bytes(data))
    assert vault.verify("EX-A1", rec.evidence_id, INV)["integrity_status"] == "integrity_failure"
    with pytest.raises(EvidenceInvalid, match="integrity"):
        vault.retrieve("EX-A1", rec.evidence_id, INV, purpose="analysis")
    assert vault.custody("EX-A1", rec.evidence_id, INV)[-2]["outcome"] == "integrity_failure"


def test_wrong_encryption_context_rejected(vault):
    a = vault.store("EX-A1", b"evidence A content", INV)
    b = vault.store("EX-A1", b"evidence B content", INV)
    sa, sb = (vault.conn.execute("SELECT storage_id FROM evidence_items WHERE evidence_id=?", (x.evidence_id,)).fetchone()[0]
              for x in (a, b))
    (vault.blobs / f"{sb}.bin").write_bytes((vault.blobs / f"{sa}.bin").read_bytes())  # swap ciphertexts
    assert vault.verify("EX-A1", b.evidence_id, INV)["integrity_status"] == "integrity_failure"


def test_cross_exam_access_looks_like_not_found(vault):
    rec = vault.store("EX-A1", SECRET_TEXT, INV)
    for fn in (lambda: vault.metadata("EX-B2", rec.evidence_id, INV),
               lambda: vault.retrieve("EX-B2", rec.evidence_id, INV, purpose="analysis"),
               lambda: vault.verify("EX-B2", rec.evidence_id, INV),
               lambda: vault.link_incident("EX-B2", rec.evidence_id, "INC-0002", INV)):
        with pytest.raises(EvidenceNotFound):
            fn()
    assert vault.list("EX-B2", INV) == []
    denied = vault.conn.execute("SELECT COUNT(*) FROM evidence_custody WHERE exam_id='EX-B2' AND outcome='denied'").fetchone()[0]
    assert denied == 4


def test_role_authorization(vault):
    rec = vault.store("EX-A1", SECRET_TEXT, INV)
    with pytest.raises(EvidenceForbidden):
        vault.retrieve("EX-A1", rec.evidence_id, ADMIN, purpose="curiosity")  # admins see metadata, not content
    with pytest.raises(EvidenceForbidden):
        vault.store("EX-A1", b"x", OPERATOR)
    with pytest.raises(EvidenceForbidden):
        vault.metadata("EX-A1", rec.evidence_id, OPERATOR)
    with pytest.raises(EvidenceInvalid, match="purpose"):
        vault.retrieve("EX-A1", rec.evidence_id, INV, purpose="")
    outcomes = [c["outcome"] for c in vault.custody("EX-A1", rec.evidence_id, INV)]
    assert outcomes.count("denied") == 3  # every denied attempt on this item is in its custody history


def test_ghostbrain_port_cannot_read_originals_or_store_originals(vault):
    rec = vault.store("EX-A1", SECRET_TEXT, INV)
    port = EvidencePort(vault)
    assert not hasattr(port, "retrieve")
    d = port.store_derived("EX-A1", rec.evidence_id, b'{"correlation": 1}')
    assert d.kind == "derived:artifact" and d.parent_evidence_id == rec.evidence_id
    with pytest.raises(EvidenceInvalid):
        port.store_derived("EX-A1", rec.evidence_id, b"x", kind="original")
    with pytest.raises(EvidenceForbidden):
        vault.retrieve("EX-A1", rec.evidence_id, Actor("ghostbrain", "svc"), purpose="analysis")


def test_input_validation_and_path_traversal(vault):
    for name in ("../../etc/passwd", "a/b.pdf", "..", "x\\y", "bad\x00name"):
        with pytest.raises(EvidenceInvalid):
            vault.store("EX-A1", b"data", INV, original_name=name)
    for eid in ("../x", "EVD-xyz", "EVD-" + "0" * 31 + "/"):
        with pytest.raises(EvidenceInvalid):
            vault.metadata("EX-A1", eid, INV)
    with pytest.raises(EvidenceInvalid):
        vault.store("../EX", b"data", INV)
    with pytest.raises(EvidenceTooLarge):
        vault.store("EX-A1", b"x" * 4097, INV)
    with pytest.raises(EvidenceInvalid):
        vault.store("EX-A1", b"", INV)
    with pytest.raises(EvidenceInvalid):
        vault.store("EX-A1", b"derived", INV, kind="derived:text")  # needs a parent


def test_records_are_immutable_and_never_overwritten(vault):
    rec = vault.store("EX-A1", SECRET_TEXT, INV)
    for sql in ("UPDATE evidence_items SET sha256='00'", "DELETE FROM evidence_items",
                "UPDATE evidence_custody SET outcome='ok'", "DELETE FROM evidence_custody"):
        with pytest.raises(sqlite3.DatabaseError):
            vault.conn.execute(sql)
    again = vault.store("EX-A1", SECRET_TEXT, INV)  # same bytes -> new record, original untouched
    assert again.evidence_id != rec.evidence_id and again.sha256 == rec.sha256
    nonces = vault.conn.execute("SELECT COUNT(DISTINCT nonce_b64) FROM evidence_items").fetchone()[0]
    assert nonces == 2


def test_key_persists_across_restart(vault, tmp_path):
    rec = vault.store("EX-A1", SECRET_TEXT, INV)
    v2 = EvidenceVault(vault.conn, tmp_path / "evidence")
    assert v2.retrieve("EX-A1", rec.evidence_id, INV, purpose="re-analysis after restart") == SECRET_TEXT
