"""ForensicReader — read-only, verified views for M3 (GhostTrace / GhostBrain) and M4.

* Opens its OWN SQLite connection with ``mode=ro``: consumers never receive a writable handle.
* Each call reads everything inside ONE read transaction (consistent snapshot under WAL).
* Complete actor chains are verified BEFORE events are filtered to the requested exam.
* Decryption is "confirmed" only by a verified, context-matching, centre-signed
  PACKAGE_DECRYPTED event — never by token issuance.

A centre-signed event is an attestation by that centre's key. It is not hardware-backed proof
that a compromised centre reported truthfully (THREAT_MODEL limitation 14).
"""

from __future__ import annotations

import sqlite3
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

from backend.core.lifecycle import ExamState, at_least
from backend.forensics.models import (
    AuditConflict,
    AuditSnapshot,
    ChainAnchorStatus,
    ChainVerification,
    CheckpointCheck,
    CheckpointStatus,
    ConfirmationStatus,
    ContextBinding,
    DecryptionCheck,
    ReleaseEvidence,
    ReleaseEvidenceReport,
    ReleaseStage,
    SyncStatus,
    VerificationStatus,
    VerifiedEvent,
)
from backend.integrity.audit import GENESIS, checkpoint_digest, utc_now, verify_chain, verify_event
from backend.schemas.canonical import canonical_sha256
from backend.schemas.models import AssignmentCommitment, AuditAction, AuditEvent, Centre, CentreAssignment
from backend.security.primitives import CryptoError, b64d, ct_equal, key_id

ATTESTATION_LIMITATION = (
    "A confirmed decryption is an Ed25519-signed attestation by the centre's registered key, verified "
    "against its hash chain. It is not hardware-backed proof: a compromised centre could sign false reports.")
CLOCK_LIMITATION = "decryption_reported_at is the centre's local clock and is not trusted; received_at is central."


def _db_path(conn: sqlite3.Connection) -> Path:
    for _, name, file in conn.execute("PRAGMA database_list"):
        if name == "main" and file:
            return Path(file)
    raise ValueError("ForensicReader needs a file-backed SQLite database")


@dataclass
class _Data:
    exam: sqlite3.Row
    centres: dict[str, Centre]
    assignments: dict[str, CentreAssignment]
    packages: dict[str, tuple[str, str]]          # centre -> (package_id, package_sha256)
    root: AssignmentCommitment | None
    releases: dict[str, list[sqlite3.Row]]
    chains: dict[str, list[AuditEvent]]           # complete chains of every actor touching this exam
    checkpoints: dict[str, list[sqlite3.Row]]
    conflicts: list[sqlite3.Row]


class ForensicReader:
    def __init__(self, db_path: Path | str, *, central_audit_public: bytes, trustee_publics: dict[int, bytes],
                 chain=None):
        self.db_path = Path(db_path)
        self._central = central_audit_public
        self._trustees = dict(trustee_publics)
        self.chain = chain

    @classmethod
    def from_system(cls, system) -> "ForensicReader":
        return cls(_db_path(system.conn), central_audit_public=system.audit_identity.public,
                   trustee_publics={i: t.public for i, t in system.trustees.items()}, chain=system.chain)

    # ------------------------------------------------------------------ snapshot loading
    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(f"file:{self.db_path}?mode=ro", uri=True, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        return conn

    def _load(self, exam_id: str) -> _Data:
        conn = self._connect()
        try:
            conn.execute("BEGIN")  # one read transaction = one consistent snapshot
            exam = conn.execute("SELECT * FROM exams WHERE exam_id=?", (exam_id,)).fetchone()
            if exam is None:
                raise LookupError(f"unknown exam {exam_id}")
            centres = {r[0]: Centre.model_validate_json(r[1]) for r in conn.execute("SELECT centre_id, json FROM centres")}
            assignments = {r[0]: CentreAssignment.model_validate_json(r[1]) for r in conn.execute(
                "SELECT centre_id, json FROM assignments WHERE exam_id=? ORDER BY centre_id", (exam_id,))}
            packages = {r[0]: (r[1], r[2]) for r in conn.execute(
                "SELECT centre_id, package_id, package_sha256 FROM packages WHERE exam_id=?", (exam_id,))}
            rr = conn.execute("SELECT json FROM assignment_roots WHERE exam_id=?", (exam_id,)).fetchone()
            releases: dict[str, list] = defaultdict(list)
            for r in conn.execute("SELECT * FROM releases WHERE exam_id=? ORDER BY first_released_at", (exam_id,)):
                releases[r["centre_id"]].append(r)
            chain_ids = [r[0] for r in conn.execute(
                "SELECT DISTINCT chain_id FROM audit_events WHERE exam_id=? ORDER BY chain_id", (exam_id,))]
            chains = {c: [AuditEvent.model_validate_json(r[0]) for r in conn.execute(
                "SELECT body_json FROM audit_events WHERE chain_id=? ORDER BY sequence", (c,))] for c in chain_ids}
            cps: dict[str, list] = defaultdict(list)
            conflicts = []
            if chain_ids:
                marks = ",".join("?" * len(chain_ids))
                for r in conn.execute(f"SELECT * FROM audit_checkpoints WHERE chain_id IN ({marks}) ORDER BY sequence",
                                      chain_ids):
                    cps[r["chain_id"]].append(r)
                conflicts = conn.execute(f"SELECT * FROM audit_conflicts WHERE chain_id IN ({marks}) ORDER BY id",
                                         chain_ids).fetchall()
            conn.execute("COMMIT")
        finally:
            conn.close()
        return _Data(exam, centres, assignments, packages,
                     AssignmentCommitment.model_validate_json(rr[0]) if rr else None, releases, chains, cps, conflicts)

    def _key(self, data: _Data, actor_id: str) -> bytes | None:
        if actor_id == "central-authority":
            return self._central
        if actor_id.startswith("trustee-") and actor_id[8:].isdigit():
            return self._trustees.get(int(actor_id[8:]))
        c = data.centres.get(actor_id)
        return b64d(c.ed25519_verify_key_b64, expected_len=32) if c else None

    # ------------------------------------------------------------------ chain verification
    def _anchor(self, chain_id: str, cp: sqlite3.Row) -> tuple[ChainAnchorStatus, str | None]:
        if not cp["tx_hash"]:
            return ChainAnchorStatus.NOT_ANCHORED, None
        if self.chain is None:
            return ChainAnchorStatus.NOT_CONFIGURED, None
        try:
            onchain = self.chain.get_checkpoint(chain_id, cp["sequence"])
        except Exception as exc:  # node down / RPC error: unavailable, not tampering
            return ChainAnchorStatus.UNAVAILABLE, type(exc).__name__
        want = checkpoint_digest(chain_id, cp["sequence"], cp["head_sha256"])
        return (ChainAnchorStatus.VERIFIED, None) if onchain == want else (ChainAnchorStatus.MISMATCH, "on-chain digest differs")

    def _verify_chains(self, data: _Data, *, check_anchors: bool = True) -> dict[str, ChainVerification]:
        out = {}
        decrypt_seen = {c for c, evs in data.chains.items()
                        if any(e.action == AuditAction.PACKAGE_DECRYPTED and e.exam_id == data.exam["exam_id"] for e in evs)}
        conflicts = defaultdict(int)
        for r in data.conflicts:
            conflicts[r["chain_id"]] += 1
        chain_ids = set(data.chains) | {c for c in data.releases}
        for cid in sorted(chain_ids):
            events = data.chains.get(cid, [])
            pub = self._key(data, cid)
            gaps = [e.sequence for prev, e in zip(events, events[1:]) if e.sequence != prev.sequence + 1]
            if events and events[0].sequence != 0:
                gaps.insert(0, events[0].sequence)
            if not events:
                status, errors, head = VerificationStatus.UNVERIFIED, ["no events received"], GENESIS
            elif pub is None:
                status, errors, head = VerificationStatus.UNVERIFIED, [f"no trusted key for {cid}"], events[-1].event_sha256
            else:
                rep = verify_chain(events, pub)
                status = VerificationStatus.VERIFIED if rep.ok else VerificationStatus.INVALID
                errors, head = rep.errors, rep.head
            cps = []
            for cp in data.checkpoints.get(cid, []):
                seq, h = cp["sequence"], cp["head_sha256"]
                if seq < len(events) and events[seq].sequence == seq and ct_equal(events[seq].event_sha256, h):
                    local, detail = CheckpointStatus.VERIFIED, None
                else:
                    local = CheckpointStatus.MISMATCH
                    detail = "chain truncated" if seq >= len(events) else "chain rewritten"
                anchor, adetail = self._anchor(cid, cp) if check_anchors else (ChainAnchorStatus.NOT_ANCHORED, None)
                cps.append(CheckpointCheck(chain_id=cid, sequence=seq, head_sha256=h, created_at=cp["created_at"],
                                           tx_hash=cp["tx_hash"], local_status=local, anchor_status=anchor,
                                           detail=detail or adetail))
            if not cps:
                cp_status = CheckpointStatus.UNAVAILABLE
            elif any(c.local_status == CheckpointStatus.MISMATCH for c in cps):
                cp_status = CheckpointStatus.MISMATCH
            else:
                cp_status = CheckpointStatus.VERIFIED
            anchors = [c.anchor_status for c in cps if c.tx_hash]
            if self.chain is None:
                anchor = ChainAnchorStatus.NOT_CONFIGURED
            elif not anchors:
                anchor = ChainAnchorStatus.NOT_ANCHORED
            elif ChainAnchorStatus.MISMATCH in anchors:
                anchor = ChainAnchorStatus.MISMATCH
            elif ChainAnchorStatus.UNAVAILABLE in anchors:
                anchor = ChainAnchorStatus.UNAVAILABLE
            else:
                anchor = ChainAnchorStatus.VERIFIED
            if cid == "central-authority" or cid.startswith("trustee-"):
                sync = SyncStatus.LOCAL
            elif not events:
                sync = SyncStatus.PENDING if data.releases.get(cid) else SyncStatus.NO_EVENTS
            elif data.releases.get(cid) and cid not in decrypt_seen:
                sync = SyncStatus.PENDING
            else:
                sync = SyncStatus.SYNCED
            out[cid] = ChainVerification(
                chain_id=cid, actor_type=events[0].actor_type if events else None,
                signer_key_id=key_id(pub) if pub else None, length=len(events), head_sha256=head,
                chain_status=status, errors=errors[:20], sequence_gaps=gaps, conflicts=conflicts[cid],
                checkpoint_status=cp_status, anchor_status=anchor, sync_status=sync, checkpoints=cps)
        return out

    def _event_status(self, data: _Data, ev: AuditEvent, chain: ChainVerification) -> VerifiedEvent:
        pub = self._key(data, ev.actor_id)
        if pub is None:
            return VerifiedEvent(event=ev, status=VerificationStatus.UNVERIFIED, signature_valid=None,
                                 chain_status=chain.chain_status, reason="no trusted key")
        try:
            verify_event(ev, pub)
        except CryptoError as exc:
            return VerifiedEvent(event=ev, status=VerificationStatus.INVALID, signature_valid=False,
                                 chain_status=chain.chain_status, reason=str(exc)[:120])
        if chain.chain_status != VerificationStatus.VERIFIED or chain.checkpoint_status == CheckpointStatus.MISMATCH:
            return VerifiedEvent(event=ev, status=VerificationStatus.UNVERIFIED, signature_valid=True,
                                 chain_status=chain.chain_status, reason="event signature valid but chain not verified")
        return VerifiedEvent(event=ev, status=VerificationStatus.VERIFIED, signature_valid=True,
                             chain_status=chain.chain_status)

    @staticmethod
    def _snapshot_sha(exam_id: str, chains: dict[str, ChainVerification], events: list[VerifiedEvent]) -> str:
        return canonical_sha256({"exam_id": exam_id,
                                 "chains": [[c.chain_id, c.length, c.head_sha256, c.chain_status.value]
                                            for c in chains.values()],
                                 "events": [[v.event.actor_id, v.event.sequence, v.event.event_sha256, v.status.value]
                                            for v in events]})

    # ------------------------------------------------------------------ public API
    def audit_snapshot(self, exam_id: str, *, actions: set[str] | None = None,
                       check_anchors: bool = True) -> AuditSnapshot:
        """Verified, exam-scoped audit snapshot. Chains are verified in full, then filtered."""
        data = self._load(exam_id)
        chains = self._verify_chains(data, check_anchors=check_anchors)
        events = []
        for cid, evs in data.chains.items():
            for ev in evs:
                if ev.exam_id != exam_id:
                    continue  # verified as part of the chain, never exposed for another exam
                if actions and ev.action.value not in actions:
                    continue
                events.append(self._event_status(data, ev, chains[cid]))
        conflicts = [AuditConflict(chain_id=r["chain_id"], sequence=r["sequence"], event_id=r["event_id"],
                                   received_sha256=r["received_sha256"], existing_sha256=r["existing_sha256"],
                                   reason=r["reason"], received_at=r["received_at"]) for r in data.conflicts]
        notes = ["Chains are verified in full before exam filtering; events of other exams are never returned.",
                 "blockchain_unavailable / checkpoint_unavailable are not evidence of tampering.",
                 "timestamp = actor's local clock (untrusted); received_at = central receipt time."]
        return AuditSnapshot(exam_id=exam_id, taken_at=utc_now(), exam_state=data.exam["state"],
                             snapshot_sha256=self._snapshot_sha(exam_id, chains, events),
                             chains=list(chains.values()), events=events, conflicts=conflicts, notes=notes)

    def checkpoint_verification(self, exam_id: str) -> list[ChainVerification]:
        data = self._load(exam_id)
        return list(self._verify_chains(data).values())

    def release_evidence(self, exam_id: str, *, check_anchors: bool = False) -> ReleaseEvidenceReport:
        data = self._load(exam_id)
        chains = self._verify_chains(data, check_anchors=check_anchors)
        state = ExamState(data.exam["state"])
        release_at = data.exam["release_at"]
        root = data.root
        records = []
        for cid, ca in sorted(data.assignments.items()):
            pkg = data.packages.get(cid)
            rels = data.releases.get(cid, [])
            token_hashes = {r["channel"]: r["token_sha256"] for r in rels}
            chain = chains.get(cid)
            evs = [e for e in data.chains.get(cid, []) if e.exam_id == exam_id]
            checks, confirmed, anomalies = [], None, []
            for ev in (e for e in evs if e.action == AuditAction.PACKAGE_DECRYPTED):
                chk = self._check_decrypt(data, ev, ca, pkg, root, release_at, token_hashes, chain)
                checks.append(chk)
                if chk.passed and confirmed is None:
                    confirmed = (ev, chk)
            sessions = []
            if chain and chain.chain_status == VerificationStatus.VERIFIED:
                sessions = [e for e in evs if e.action == AuditAction.CANDIDATE_SESSION
                            and e.details.get("event") == "started" and e.actor_id == cid]
            if confirmed:
                ev, chk = confirmed
                status = ConfirmationStatus.CONFIRMED
                if not rels:
                    anomalies.append("decryption confirmed but no token issuance recorded centrally")
                if release_at and ev.timestamp < release_at:
                    anomalies.append("centre-reported decryption time precedes authorized release time (local clock)")
            elif checks:
                status = ConfirmationStatus.REJECTED
                anomalies.append("decryption event(s) received but none passed validation")
            else:
                status = ConfirmationStatus.UNCONFIRMED
            distributed = at_least(state, ExamState.DISTRIBUTED)
            if confirmed and sessions:
                stage = ReleaseStage.SESSION_STARTED
            elif confirmed:
                stage = ReleaseStage.DECRYPTION_CONFIRMED
            elif rels:
                stage = ReleaseStage.DECRYPTION_UNCONFIRMED
            elif distributed:
                stage = ReleaseStage.DISTRIBUTED
            else:
                stage = ReleaseStage.ASSIGNED
            sources = ["frozen_assignment"]
            if rels:
                sources.append("central_release_record")
            if confirmed:
                sources.append("centre_signed_audit_event")
            ev = confirmed[0] if confirmed else None
            pub = self._key(data, cid)
            records.append(ReleaseEvidence(
                exam_id=exam_id, centre_id=cid, paper_id=ca.selected_paper_id,
                package_id=pkg[0] if pkg else None, package_sha256=pkg[1] if pkg else None,
                assignment_leaf_sha256=ca.merkle_leaf_sha256,
                assignment_root_sha256=root.merkle_root_sha256 if root else None,
                stage=stage, assigned=True, distributed=distributed, token_issued=bool(rels),
                release_channels=sorted(token_hashes), authorized_release_at=release_at,
                token_issued_at=rels[0]["first_released_at"] if rels else None,
                confirmation_status=status,
                decryption_reported_at=ev.timestamp if ev else None,
                decryption_received_at=ev.received_at if ev else None,
                decryption_channel=str(ev.details.get("channel")) if ev else None,
                event_id=ev.event_id if ev else None, event_sha256=ev.event_sha256 if ev else None,
                signer_id=ev.actor_id if ev else None, signer_key_id=key_id(pub) if (ev and pub) else None,
                signature_status=VerificationStatus.VERIFIED if ev else None,
                audit_chain_status=chain.chain_status if chain else None,
                checkpoint_status=chain.checkpoint_status if chain else None,
                context_binding=confirmed[1].context_binding if confirmed else ContextBinding.NONE,
                session_started=bool(sessions),
                session_started_reported_at=sessions[0].timestamp if sessions else None,
                evidence_sources=sources, checks=checks, anomalies=anomalies))
        counts = {
            "assigned": len(records),
            "distributed": sum(r.distributed for r in records),
            "token_issued": sum(r.token_issued for r in records),
            "decryption_confirmed": sum(r.confirmation_status == ConfirmationStatus.CONFIRMED for r in records),
            "decryption_unconfirmed": sum(r.token_issued and r.confirmation_status != ConfirmationStatus.CONFIRMED
                                          for r in records),
            "decryption_rejected": sum(r.confirmation_status == ConfirmationStatus.REJECTED for r in records),
            "session_started": sum(r.session_started for r in records),
        }
        sha = canonical_sha256({"exam_id": exam_id, "records": [
            [r.centre_id, r.stage.value, r.confirmation_status.value, r.event_sha256] for r in records]})
        return ReleaseEvidenceReport(exam_id=exam_id, taken_at=utc_now(), snapshot_sha256=sha,
                                     exam_state=state.value, authorized_release_at=release_at, counts=counts,
                                     records=records, limitations=[ATTESTATION_LIMITATION, CLOCK_LIMITATION,
                                     "Offline decryption stays unconfirmed until the centre's signed events are synchronised."])

    def _check_decrypt(self, data: _Data, ev: AuditEvent, ca: CentreAssignment, pkg, root, release_at,
                       token_hashes: dict[str, str], chain: ChainVerification | None) -> DecryptionCheck:
        f: list[str] = []
        cid = ca.centre_id
        if ev.actor_type != "centre" or ev.actor_id != cid or ev.centre_id != cid:
            f.append("event not issued by this centre's chain")
        if ev.exam_id != ca.exam_id:
            f.append("wrong exam")
        pub = self._key(data, ev.actor_id)
        if pub is None:
            f.append("signer not registered")
        else:
            try:
                verify_event(ev, pub)
            except CryptoError as exc:
                f.append(f"signature/hash invalid: {str(exc)[:60]}")
        if chain is None or chain.chain_status != VerificationStatus.VERIFIED:
            f.append("audit chain not verified")
        elif chain.checkpoint_status == CheckpointStatus.MISMATCH:
            f.append("audit chain inconsistent with retained checkpoint")
        d = ev.details
        if d.get("paper_id") != ca.selected_paper_id:
            f.append("paper does not match frozen assignment")
        binding = ContextBinding.PAPER_ONLY
        if d.get("evidence_schema") == "decrypt-evidence/v1":
            binding = ContextBinding.FULL
            expect = {"package_id": pkg[0] if pkg else None, "package_sha256": pkg[1] if pkg else None,
                      "merkle_root": root.merkle_root_sha256 if root else None, "release_at": release_at}
            for k, v in expect.items():
                if d.get(k) != v:
                    f.append(f"{k} does not match frozen package context")
            ch = d.get("channel")
            issued = token_hashes.get("offline" if ch in ("sms", "qr", "manual", "offline") else ch)
            if issued is not None and d.get("token_raw_sha256") != issued:
                f.append("token hash does not match centrally issued token")
        return DecryptionCheck(event_id=ev.event_id, event_sha256=ev.event_sha256, passed=not f, failures=f,
                               context_binding=binding if not f else binding)
