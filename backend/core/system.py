"""Central examination authority: orchestrates GhostSelect, GhostVault, GhostLock and GhostLedger.

There are no administrator or demo bypasses: every release path re-verifies the
package signature, the Merkle inclusion against the ORIGINAL signed root,
>= 3 trustee signatures, and obtains the time factor from the independent
time service (fail closed).
"""

from __future__ import annotations

import hashlib
import json
import secrets
import sqlite3
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from backend.core.lifecycle import CentreStatus, ExamState, at_least, can_transition
from backend.integrity import selection as sel
from backend.integrity.audit import AuditStore, checkpoint_digest, utc_now
from backend.integrity.merkle import MerkleTree, verify_proof
from backend.integrity.paper_gate import GateError, render_for_distribution, validate_papers
from backend.release.trustee import Trustee, seal_share_for, sign_share_request, valid_approvers, verify_approval
from backend.schemas.canonical import canonical_json
from backend.schemas.common import CANDIDATES_PER_CENTRE, NUM_CANDIDATE_PAPERS, NUM_CENTRES, NUM_OFFLINE_CENTRES
from backend.schemas.models import (
    AssignmentCommitment,
    AssignmentLeaf,
    AssignmentProof,
    AuditAction,
    Centre,
    CentreAssignment,
    EncryptedPackage,
    FairnessReport,
    Paper,
    Question,
    ReleaseContext,
    ReleaseToken,
    TrusteeApproval,
)
from backend.schemas.token_codec import encode_token, to_base64
from backend.security.keystore import load_or_create_signing
from backend.security.package import (
    build_token,
    centre_credential_commitment,
    package_sha256,
    provision_package,
    release_epoch,
    verify_package,
)
from backend.security.primitives import CryptoError, b64d, b64e, ct_equal, ed25519_sign, ed25519_verify, key_id
from time_service.client import TimeNotReached, TimeServiceError, TimeServiceUnavailable

ROOT_LABEL = "assignment-root"
ROSTER_LABEL = "candidate-roster"
CENTRE_REQUEST_LABEL = "centre-request"
MAX_REQUEST_SKEW_S = 300


class ServiceError(Exception):
    status = 400
    code = "bad_request"

    def __init__(self, message: str, *, code: str | None = None, status: int | None = None):
        super().__init__(message)
        if code:
            self.code = code
        if status:
            self.status = status


class NotFound(ServiceError):
    status, code = 404, "not_found"


class Conflict(ServiceError):
    status, code = 409, "conflict"


class Forbidden(ServiceError):
    status, code = 403, "forbidden"


class Unavailable(ServiceError):
    status, code = 503, "unavailable"


class Invalid(ServiceError):
    status, code = 422, "invalid"


def assignment_root_message(c: AssignmentCommitment) -> bytes:
    return canonical_json(c.model_dump(mode="json", exclude={"signature_b64", "chain_tx_hash"}))


def verify_assignment_commitment(c: AssignmentCommitment, authority_public: bytes) -> None:
    if c.signer_key_id != key_id(authority_public):
        raise CryptoError("assignment root signed by untrusted key")
    ed25519_verify(authority_public, ROOT_LABEL, assignment_root_message(c), b64d(c.signature_b64, expected_len=64))


def centre_request_message(action: str, exam_id: str, centre_id: str, nonce: str, issued_at: str) -> bytes:
    return canonical_json({"action": action, "exam_id": exam_id, "centre_id": centre_id, "nonce": nonce,
                           "issued_at": issued_at})


def _ts() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class GhostPaperSystem:
    def __init__(self, conn: sqlite3.Connection, data_dir: Path, time_client, chain=None):
        self.conn = conn
        self.data_dir = Path(data_dir)
        central = self.data_dir / "central"
        self.authority = load_or_create_signing(central / "authority.json", "authority")
        self.coordinator = load_or_create_signing(central / "coordinator.json", "release-coordinator")
        self.audit_identity = load_or_create_signing(central / "audit.json", "central-audit")
        self.trustees = {i: Trustee(i, self.data_dir / "trustees" / f"T{i}", authority_public=self.authority.public,
                                    coordinator_public=self.coordinator.public) for i in range(1, 6)}
        self.time = time_client
        self.chain = chain
        self.audit = AuditStore(conn, self._actor_key)
        self.log = self.audit.writer("central", "central-authority", self.audit_identity.private,
                                     self.audit_identity.public)
        self._trees: dict[str, MerkleTree] = {}
        (central / "trust_anchors.json").write_text(json.dumps(self.trust_anchors(), indent=2))

    # ------------------------------------------------------------------ identity
    def trust_anchors(self) -> dict:
        return {
            "authority_public_b64": b64e(self.authority.public),
            "coordinator_public_b64": b64e(self.coordinator.public),
            "central_audit_public_b64": b64e(self.audit_identity.public),
            "trustee_public_b64": {str(i): b64e(t.public) for i, t in self.trustees.items()},
        }

    def _actor_key(self, actor_id: str) -> bytes | None:
        if actor_id == "central-authority":
            return self.audit_identity.public
        if actor_id.startswith("trustee-") and actor_id[8:].isdigit():
            t = self.trustees.get(int(actor_id[8:]))
            return t.public if t else None
        c = self._centre_or_none(actor_id)
        return b64d(c.ed25519_verify_key_b64) if c else None

    def _incident(self, exam_id: str | None, centre_id: str | None, kind: str, detail: str) -> None:
        self.conn.execute("INSERT INTO incidents(exam_id, centre_id, kind, detail, at) VALUES (?,?,?,?,?)",
                          (exam_id, centre_id, kind, detail[:500], utc_now()))
        self.conn.commit()

    # ------------------------------------------------------------------ exams
    def _exam(self, exam_id: str) -> sqlite3.Row:
        r = self.conn.execute("SELECT * FROM exams WHERE exam_id=?", (exam_id,)).fetchone()
        if r is None:
            raise NotFound(f"unknown exam {exam_id}")
        return r

    def state(self, exam_id: str) -> ExamState:
        return ExamState(self._exam(exam_id)["state"])

    def _transition(self, exam_id: str, target: ExamState, actor: str = "central-authority") -> None:
        cur = self.state(exam_id)
        if cur == target:
            return
        if not can_transition(cur, target):
            raise Conflict(f"invalid transition {cur.value} -> {target.value}", code="invalid_transition")
        now = utc_now()
        self.conn.execute("UPDATE exams SET state=?, updated_at=? WHERE exam_id=?", (target.value, now, exam_id))
        self.conn.execute("INSERT INTO exam_transitions(exam_id, from_state, to_state, actor, at) VALUES (?,?,?,?,?)",
                          (exam_id, cur.value, target.value, actor, now))
        self.conn.commit()
        self.log.append(exam_id, AuditAction.STATE_CHANGED, details={"from": cur.value, "to": target.value})

    def _require(self, exam_id: str, *states: ExamState) -> ExamState:
        cur = self.state(exam_id)
        if cur not in states:
            raise Conflict(f"exam is {cur.value}; requires {'/'.join(s.value for s in states)}", code="wrong_state")
        return cur

    def create_exam(self, exam_id: str, release_at: str, *, synthetic: bool = False) -> dict:
        existing = self.conn.execute("SELECT release_at FROM exams WHERE exam_id=?", (exam_id,)).fetchone()
        if existing:
            if existing[0] != release_at:
                raise Conflict("exam exists with a different release time", code="release_time_immutable")
            return self.exam_summary(exam_id)
        try:
            tpub = self.time.register(exam_id, release_at, self.authority.private)
        except TimeServiceUnavailable as exc:
            raise Unavailable(str(exc), code="time_service_unavailable")
        except TimeServiceError as exc:
            raise Conflict(str(exc), code="time_service_refused")
        from backend.security.package import time_commitment
        now = utc_now()
        self.conn.execute("INSERT INTO exams VALUES (?,?,?,?,?,?,?,?)",
                          (exam_id, release_at, ExamState.DRAFT.value, int(synthetic), b64e(tpub),
                           time_commitment(exam_id, release_at, tpub), now, now))
        self.conn.commit()
        self.log.append(exam_id, AuditAction.EXAM_CREATED, details={"release_at": release_at, "synthetic": synthetic})
        self.log.append(exam_id, AuditAction.TIME_EPOCH_REGISTERED,
                        details={"time_commitment": time_commitment(exam_id, release_at, tpub)})
        return self.exam_summary(exam_id)

    def exam_summary(self, exam_id: str) -> dict:
        r = self._exam(exam_id)
        return {"exam_id": r["exam_id"], "release_at": r["release_at"], "state": r["state"],
                "data_source": "synthetic-fixture" if r["synthetic"] else "ingested",
                "time_commitment": r["time_commitment"]}

    # ------------------------------------------------------------------ centres
    def register_centre(self, centre: Centre) -> Centre:
        x = b64d(centre.x25519_public_key_b64, expected_len=32, what="x25519")
        e = b64d(centre.ed25519_verify_key_b64, expected_len=32, what="ed25519")
        if not ct_equal(centre.credential_commitment, centre_credential_commitment(centre.centre_id, x, e)):
            raise Invalid("centre credential commitment mismatch", code="bad_credential")
        row = self.conn.execute("SELECT json FROM centres WHERE centre_id=?", (centre.centre_id,)).fetchone()
        if row:
            if Centre.model_validate_json(row[0]) != centre:
                raise Conflict("centre already registered with different credentials", code="centre_exists")
            return centre
        self.conn.execute("INSERT INTO centres VALUES (?,?,?,?)", (centre.centre_id, centre.model_dump_json(),
                                                                   centre.connectivity_at_release.value, utc_now()))
        self.conn.commit()
        return centre

    def _centre_or_none(self, centre_id: str) -> Centre | None:
        r = self.conn.execute("SELECT json FROM centres WHERE centre_id=?", (centre_id,)).fetchone()
        return Centre.model_validate_json(r[0]) if r else None

    def centre(self, centre_id: str) -> Centre:
        c = self._centre_or_none(centre_id)
        if c is None:
            raise NotFound(f"unknown centre {centre_id}")
        return c

    def centres(self) -> list[Centre]:
        return [Centre.model_validate_json(r[0]) for r in self.conn.execute("SELECT json FROM centres ORDER BY centre_id")]

    def _set_centre_status(self, exam_id: str, centre_id: str, status: CentreStatus) -> None:
        self.conn.execute("INSERT INTO centre_status VALUES (?,?,?,?) ON CONFLICT(exam_id, centre_id) DO UPDATE "
                          "SET status=excluded.status, updated_at=excluded.updated_at",
                          (exam_id, centre_id, status.value, utc_now()))

    def centre_statuses(self, exam_id: str) -> dict[str, str]:
        return {r[0]: r[1] for r in self.conn.execute(
            "SELECT centre_id, status FROM centre_status WHERE exam_id=? ORDER BY centre_id", (exam_id,))}

    # ------------------------------------------------------------------ GENERATED
    def ingest(self, exam_id: str, bank: list[Question], papers: list[Paper], report: FairnessReport,
               *, expected_papers: int = NUM_CANDIDATE_PAPERS,
               candidate_groups: list[list[str]] | None = None, generation: dict | None = None) -> dict:
        """candidate_groups (optional, D036): generator-proposed triples, each delivered to ONE centre.
        Groups are kept intact; which centre receives which group and the A/B/C labels stay random."""
        self._require(exam_id, ExamState.DRAFT)
        try:
            stats = validate_papers(papers, bank, report, exam_id=exam_id, expected_count=expected_papers)
        except GateError as exc:
            self.log.append(exam_id, AuditAction.INTEGRITY_FAILURE, details={"stage": "paper_gate",
                                                                             "failures": len(exc.failures)})
            raise Invalid(str(exc), code="paper_gate_failed")
        if candidate_groups is not None:
            problems = sel.validate_groups(candidate_groups, [p.paper_id for p in papers])
            if problems:
                self.log.append(exam_id, AuditAction.INTEGRITY_FAILURE, details={"stage": "candidate_groups",
                                                                                 "failures": len(problems)})
                raise Invalid("candidate groups rejected: " + "; ".join(problems[:5]), code="invalid_candidate_groups")
            by_id = {p.paper_id: p for p in papers}
            stats["candidate_groups"] = {"groups": len(candidate_groups),
                                         **sel.overlap_stats([[by_id[x] for x in g] for g in candidate_groups])}
        self.conn.executemany("INSERT INTO questions VALUES (?,?,?)",
                              [(exam_id, q.content.question_id, q.model_dump_json()) for q in bank])
        self.conn.executemany("INSERT INTO papers VALUES (?,?,?,?)",
                              [(exam_id, p.paper_id, p.model_dump_json(), p.paper_sha256) for p in papers])
        self.conn.execute("INSERT INTO fairness_reports VALUES (?,?)", (exam_id, report.model_dump_json()))
        if candidate_groups is not None:
            self.conn.executemany("INSERT INTO candidate_groups VALUES (?,?,?)",
                                  [(exam_id, i, pid) for i, g in enumerate(candidate_groups) for pid in g])
        self.conn.commit()
        perf = {f"gen_{k}": v for k, v in (generation or {}).items()
                if isinstance(v, (int, float, str)) and not isinstance(v, bool)}  # scalar metrics only
        self.log.append(exam_id, AuditAction.PAPERS_GENERATED, details={
            "papers": len(papers), "generator": ",".join(stats["generator_versions"]),
            "report_id": report.report_id, **perf})
        self.log.append(exam_id, AuditAction.FAIRNESS_VERIFIED, details={
            f"gate_spread_{k}": v for k, v in stats["rasch_spread"].items()})
        self._transition(exam_id, ExamState.GENERATED)
        return stats

    def _papers(self, exam_id: str) -> dict[str, Paper]:
        return {r[0]: Paper.model_validate_json(r[1]) for r in self.conn.execute(
            "SELECT paper_id, json FROM papers WHERE exam_id=?", (exam_id,))}

    def _bank(self, exam_id: str) -> dict[str, Question]:
        return {r[0]: Question.model_validate_json(r[1]) for r in self.conn.execute(
            "SELECT question_id, json FROM questions WHERE exam_id=?", (exam_id,))}

    # ------------------------------------------------------------------ allocation + blind selection
    def allocate(self, exam_id: str) -> dict:
        self._require(exam_id, ExamState.GENERATED)
        meta = self.conn.execute("SELECT allocation_commitment FROM allocation_meta WHERE exam_id=?", (exam_id,)).fetchone()
        if meta:
            return {"allocation_commitment": meta[0], "already_allocated": True}
        centres = [c.centre_id for c in self.centres()]
        papers = sorted(self._papers(exam_id))
        if len(papers) != CANDIDATES_PER_CENTRE * len(centres):
            raise Invalid(f"need exactly {CANDIDATES_PER_CENTRE} papers per centre "
                          f"({len(papers)} papers, {len(centres)} centres)", code="allocation_mismatch")
        rng = secrets.SystemRandom()
        groups = self._candidate_groups(exam_id)
        if groups:
            if len(groups) != len(centres):
                raise Invalid(f"{len(groups)} candidate groups for {len(centres)} centres", code="allocation_mismatch")
            mode = "precomputed_groups"
            rng.shuffle(groups)                 # random group -> centre assignment
            for g in groups:
                rng.shuffle(g)                  # random order -> random hidden A/B/C mapping
            trios = [tuple(g) for g in groups]
        else:
            mode = "random"
            rng.shuffle(papers)
            trios = [tuple(papers[3 * i: 3 * i + 3]) for i in range(len(centres))]
        seed = secrets.token_bytes(32)
        fb_commit = sel.fallback_commitment(exam_id, seed)
        rows, labels = [], {}
        for i, cid in enumerate(centres):
            trio = trios[i]
            salt = secrets.token_bytes(32)
            lc = sel.label_commitment(exam_id, cid, salt, trio)
            labels[cid] = lc
            rows.append((exam_id, cid, *trio, salt.hex(), lc))
        alloc = sel.allocation_commitment(exam_id, labels, fb_commit)
        with self.conn:
            self.conn.executemany("INSERT INTO allocations VALUES (?,?,?,?,?,?,?)", rows)
            self.conn.executemany("INSERT INTO allocation_papers VALUES (?,?,?,?)",
                                  [(exam_id, r[2 + k], r[1], "ABC"[k]) for r in rows for k in range(3)])
            self.conn.execute("INSERT INTO allocation_meta VALUES (?,?,?,?,?,?)",
                              (exam_id, alloc, fb_commit, seed.hex(), 0, utc_now()))
            for cid in centres:
                self._set_centre_status(exam_id, cid, CentreStatus.ALLOCATED)
        all_papers = self._papers(exam_id)
        overlap = sel.overlap_stats([[all_papers[x] for x in t] for t in trios])
        self.log.append(exam_id, AuditAction.PAPERS_ALLOCATED, details={
            "centres": len(centres), "candidates": len(papers), "allocation_commitment": alloc,
            "fallback_commitment": fb_commit, "mode": mode, "intra_centre_overlap_max": overlap["max_overlap"],
            "intra_centre_overlap_mean": overlap["mean_overlap"]})
        return {"allocation_commitment": alloc, "fallback_commitment": fb_commit, "centres": len(centres),
                "candidates": len(papers), "mode": mode, "intra_centre_overlap": overlap}

    def _candidate_groups(self, exam_id: str) -> list[list[str]]:
        groups: dict[int, list[str]] = {}
        for gi, pid in self.conn.execute("SELECT group_index, paper_id FROM candidate_groups WHERE exam_id=? "
                                         "ORDER BY group_index, paper_id", (exam_id,)):
            groups.setdefault(gi, []).append(pid)
        return [groups[k] for k in sorted(groups)]

    def selection_options(self, exam_id: str, centre_id: str) -> dict:
        """What a superintendent may see: opaque labels + commitments. No paper ids, no content."""
        self._require(exam_id, ExamState.GENERATED, ExamState.SELECTED)
        a = self.conn.execute("SELECT label_commitment FROM allocations WHERE exam_id=? AND centre_id=?",
                              (exam_id, centre_id)).fetchone()
        if a is None:
            raise NotFound("no allocation for centre")
        m = self.conn.execute("SELECT allocation_commitment FROM allocation_meta WHERE exam_id=?", (exam_id,)).fetchone()
        s = self.conn.execute("SELECT label, method FROM selections WHERE exam_id=? AND centre_id=?",
                              (exam_id, centre_id)).fetchone()
        self.conn.execute("INSERT INTO selection_attempts(exam_id, centre_id, kind, at) VALUES (?,?,?,?)",
                          (exam_id, centre_id, "view", utc_now()))
        self.conn.commit()
        return {"exam_id": exam_id, "centre_id": centre_id, "options": list(sel.LABELS),
                "label_commitment": a[0], "allocation_commitment": m[0],
                "selected": {"label": s[0], "method": s[1]} if s else None}

    def submit_selection(self, exam_id: str, centre_id: str, label: str, signature_b64: str) -> dict:
        self._require(exam_id, ExamState.GENERATED)
        if label not in sel.LABELS:
            raise Invalid("label must be A, B or C")
        a = self.conn.execute("SELECT label_commitment FROM allocations WHERE exam_id=? AND centre_id=?",
                              (exam_id, centre_id)).fetchone()
        if a is None:
            raise NotFound("no allocation for centre")
        centre = self.centre(centre_id)
        try:
            ed25519_verify(b64d(centre.ed25519_verify_key_b64), sel.SELECTION_LABEL,
                           sel.selection_message(exam_id, centre_id, label, a[0]),
                           b64d(signature_b64, expected_len=64, what="selection signature"))
        except CryptoError:
            self.conn.execute("INSERT INTO selection_attempts(exam_id, centre_id, kind, at) VALUES (?,?,?,?)",
                              (exam_id, centre_id, "unauthorized", utc_now()))
            self.conn.commit()
            self.log.append(exam_id, AuditAction.AUTH_REJECTED, centre_id=centre_id, details={"stage": "selection"})
            raise Forbidden("selection not signed by the centre's registered credential", code="unauthorized_selection")
        existing = self.conn.execute("SELECT label FROM selections WHERE exam_id=? AND centre_id=?",
                                     (exam_id, centre_id)).fetchone()
        if existing:
            if existing[0] == label:
                return {"centre_id": centre_id, "label": label, "status": "already_confirmed"}
            self.conn.execute("INSERT INTO selection_attempts(exam_id, centre_id, kind, at) VALUES (?,?,?,?)",
                              (exam_id, centre_id, "change_rejected", utc_now()))
            self.conn.commit()
            raise Conflict("selection already confirmed and cannot change", code="selection_final")
        with self.conn:
            self.conn.execute("INSERT INTO selections VALUES (?,?,?,?,?,?)",
                              (exam_id, centre_id, label, "superintendent", signature_b64, utc_now()))
            self._set_centre_status(exam_id, centre_id, CentreStatus.SELECTED)
        self.log.append(exam_id, AuditAction.SELECTION_CONFIRMED, centre_id=centre_id,
                        details={"label": label, "method": "superintendent"})
        return {"centre_id": centre_id, "label": label, "status": "confirmed"}

    def finalize_selection(self, exam_id: str) -> dict:
        """Deadline: resolve no-shows with the PRE-COMMITTED fallback seed, reveal it, build assignments."""
        self._require(exam_id, ExamState.GENERATED)
        meta = self.conn.execute("SELECT fallback_seed_hex, fallback_commitment FROM allocation_meta WHERE exam_id=?",
                                 (exam_id,)).fetchone()
        if meta is None:
            raise Conflict("allocate first", code="not_allocated")
        seed = bytes.fromhex(meta[0])
        if sel.fallback_commitment(exam_id, seed) != meta[1]:
            raise Conflict("fallback seed does not match its commitment", code="integrity_failure")
        allocs = self.conn.execute("SELECT centre_id, paper_a, paper_b, paper_c, label_commitment FROM allocations "
                                   "WHERE exam_id=? ORDER BY centre_id", (exam_id,)).fetchall()
        chosen = {r[0]: r[1] for r in self.conn.execute(
            "SELECT centre_id, label FROM selections WHERE exam_id=?", (exam_id,))}
        fallback = 0
        with self.conn:
            for cid, pa, pb, pc, lc in allocs:
                if cid not in chosen:
                    chosen[cid] = sel.fallback_label(seed, exam_id, cid)
                    fallback += 1
                    self.conn.execute("INSERT INTO selections VALUES (?,?,?,?,?,?)",
                                      (exam_id, cid, chosen[cid], "fallback", None, utc_now()))
                    self._set_centre_status(exam_id, cid, CentreStatus.SELECTED_FALLBACK)
                selected = {"A": pa, "B": pb, "C": pc}[chosen[cid]]
                ca = CentreAssignment(assignment_id=f"A-{exam_id}-{cid}", exam_id=exam_id, centre_id=cid,
                                      candidate_paper_ids=[pa, pb, pc], selection_commitment=lc,
                                      selected_paper_id=selected, frozen=False)
                self.conn.execute("INSERT INTO assignments VALUES (?,?,?)", (exam_id, cid, ca.model_dump_json()))
            self.conn.execute("UPDATE allocation_meta SET fallback_revealed=1 WHERE exam_id=?", (exam_id,))
        self.log.append(exam_id, AuditAction.SELECTION_FALLBACK, details={
            "fallback_centres": fallback, "superintendent_centres": len(allocs) - fallback,
            "fallback_seed_revealed": meta[0]})
        self._transition(exam_id, ExamState.SELECTED)
        return {"selected": len(allocs), "superintendent": len(allocs) - fallback, "fallback": fallback}

    def _assignments(self, exam_id: str) -> dict[str, CentreAssignment]:
        return {r[0]: CentreAssignment.model_validate_json(r[1]) for r in self.conn.execute(
            "SELECT centre_id, json FROM assignments WHERE exam_id=? ORDER BY centre_id", (exam_id,))}

    # ------------------------------------------------------------------ FROZEN
    def freeze(self, exam_id: str) -> AssignmentCommitment:
        self._require(exam_id, ExamState.SELECTED)
        ex = self._exam(exam_id)
        release_at = ex["release_at"]
        try:
            tpub = self.time.epoch_public(exam_id, release_at)
        except TimeServiceUnavailable as exc:
            raise Unavailable(str(exc), code="time_service_unavailable")
        if b64e(tpub) != ex["time_epoch_public_b64"]:
            raise Conflict("time epoch key changed since registration", code="time_key_substitution")
        papers, bank, assigns = self._papers(exam_id), self._bank(exam_id), self._assignments(exam_id)
        leaves = []
        for cid, ca in assigns.items():
            row = self.conn.execute("SELECT json FROM packages WHERE exam_id=? AND centre_id=?", (exam_id, cid)).fetchone()
            if row:  # recovery after restart: reuse the immutable package
                pkg = EncryptedPackage.model_validate_json(row[0])
            else:
                paper = papers[ca.selected_paper_id]
                # Fresh package id per provisioning attempt: if we crash after some trustee deposits but
                # before the DB insert, the orphaned deposits are for an id that is never used.
                ctx = ReleaseContext(exam_id=exam_id, centre_id=cid, paper_id=paper.paper_id, release_at=release_at,
                                     package_id=f"PKG-{cid}-{secrets.token_hex(4)}")
                res = provision_package(render_for_distribution(paper, bank), ctx, self.centre(cid), tpub,
                                        self.authority.private, self.authority.public)
                pkg = res.package
                for i, share in res.shares:  # deposit to all five trustees BEFORE recording the package
                    t = self.trustees[i]
                    t.deposit(pkg, seal_share_for(t.sealing.public, ctx.package_id, share))
                del res
                self.conn.execute("INSERT INTO packages VALUES (?,?,?,?,?)",
                                  (exam_id, cid, ctx.package_id, pkg.model_dump_json(), package_sha256(pkg)))
                self.conn.commit()
            leaves.append(AssignmentLeaf(exam_id=exam_id, centre_id=cid,
                                         paper_sha256=papers[ca.selected_paper_id].paper_sha256,
                                         package_sha256=package_sha256(pkg), release_at=release_at))
        tree = MerkleTree(leaves)
        commitment = self._store_root(exam_id, tree)
        with self.conn:
            for leaf in tree.leaves:
                ca = assigns[leaf.centre_id]
                frozen = ca.model_copy(update={"frozen": True, "frozen_at": commitment.frozen_at,
                                               "merkle_leaf_sha256": tree.proof(leaf.centre_id).leaf_sha256})
                self.conn.execute("UPDATE assignments SET json=? WHERE exam_id=? AND centre_id=?",
                                  (frozen.model_dump_json(), exam_id, leaf.centre_id))
                self._set_centre_status(exam_id, leaf.centre_id, CentreStatus.FROZEN)
        self.log.append(exam_id, AuditAction.PACKAGE_ENCRYPTED, details={"packages": len(leaves)})
        self.log.append(exam_id, AuditAction.ASSIGNMENTS_FROZEN, details={
            "merkle_root": commitment.merkle_root_sha256, "assignments": commitment.num_assignments})
        self._transition(exam_id, ExamState.FROZEN)
        self.anchor_root(exam_id, raise_errors=False)
        return self.assignment_commitment(exam_id)

    def _store_root(self, exam_id: str, tree: MerkleTree) -> AssignmentCommitment:
        existing = self.conn.execute("SELECT json FROM assignment_roots WHERE exam_id=?", (exam_id,)).fetchone()
        if existing:
            c = AssignmentCommitment.model_validate_json(existing[0])
            if c.merkle_root_sha256 != tree.root:
                self._incident(exam_id, None, "root_mismatch", f"recomputed {tree.root} != original {c.merkle_root_sha256}")
                raise Conflict("recomputed root differs from the original commitment", code="root_mismatch")
            self._trees[exam_id] = tree
            return c
        body = {"exam_id": exam_id, "num_assignments": len(tree.leaves), "merkle_root_sha256": tree.root,
                "frozen_at": _ts(), "signer_key_id": self.authority.key_id, "signature_b64": b64e(b"\x00" * 64)}
        unsigned = AssignmentCommitment.model_validate(body)
        sig = ed25519_sign(self.authority.private, ROOT_LABEL, assignment_root_message(unsigned))
        c = unsigned.model_copy(update={"signature_b64": b64e(sig)})
        self.conn.execute("INSERT INTO assignment_roots VALUES (?,?,?)", (exam_id, c.model_dump_json(), utc_now()))
        self.conn.commit()
        self._trees[exam_id] = tree
        return c

    def assignment_commitment(self, exam_id: str) -> AssignmentCommitment:
        r = self.conn.execute("SELECT json FROM assignment_roots WHERE exam_id=?", (exam_id,)).fetchone()
        if r is None:
            raise NotFound("assignments not frozen")
        c = AssignmentCommitment.model_validate_json(r[0])
        a = self.conn.execute("SELECT tx_hash FROM chain_anchors WHERE exam_id=? AND kind='assignment_root' "
                              "ORDER BY id LIMIT 1", (exam_id,)).fetchone()
        return c.model_copy(update={"chain_tx_hash": a[0]}) if a else c

    def _tree(self, exam_id: str) -> MerkleTree:
        """Rebuild from CURRENT records; callers must compare against the ORIGINAL signed root."""
        if exam_id not in self._trees:
            papers, leaves = self._papers(exam_id), []
            ex = self._exam(exam_id)
            for cid, ca in self._assignments(exam_id).items():
                pkg = self.package(exam_id, cid)
                leaves.append(AssignmentLeaf(exam_id=exam_id, centre_id=cid,
                                             paper_sha256=papers[ca.selected_paper_id].paper_sha256,
                                             package_sha256=package_sha256(pkg), release_at=ex["release_at"]))
            self._trees[exam_id] = MerkleTree(leaves)
        return self._trees[exam_id]

    def package(self, exam_id: str, centre_id: str) -> EncryptedPackage:
        r = self.conn.execute("SELECT json FROM packages WHERE exam_id=? AND centre_id=?", (exam_id, centre_id)).fetchone()
        if r is None:
            raise NotFound("no package for centre")
        return EncryptedPackage.model_validate_json(r[0])

    def proof(self, exam_id: str, centre_id: str) -> AssignmentProof:
        return self._tree(exam_id).proof(centre_id)

    def verify_assignments(self, exam_id: str) -> dict:
        """Recompute the tree from current DB records and compare to the original signed root."""
        original = self.assignment_commitment(exam_id)
        self._trees.pop(exam_id, None)
        tree = self._tree(exam_id)
        sig_ok = True
        try:
            verify_assignment_commitment(original, self.authority.public)
        except CryptoError:
            sig_ok = False
        ok = sig_ok and ct_equal(tree.root, original.merkle_root_sha256)
        if not ok:
            self._incident(exam_id, None, "assignment_integrity", f"recomputed={tree.root}")
            self.log.append(exam_id, AuditAction.INTEGRITY_FAILURE, details={"stage": "assignment_root"})
        return {"ok": ok, "signature_valid": sig_ok, "original_root": original.merkle_root_sha256,
                "recomputed_root": tree.root, "assignments": len(tree.leaves)}

    def verify_proof(self, exam_id: str, proof: AssignmentProof) -> dict:
        c = self.assignment_commitment(exam_id)
        try:
            verify_assignment_commitment(c, self.authority.public)
            sig = True
        except CryptoError:
            sig = False
        inc = verify_proof(proof, c.merkle_root_sha256) and proof.leaf.exam_id == exam_id
        return {"valid": sig and inc, "signature_valid": sig, "inclusion_valid": inc,
                "merkle_root_sha256": c.merkle_root_sha256}

    # ------------------------------------------------------------------ chain anchoring
    def anchor_root(self, exam_id: str, *, raise_errors: bool = True) -> dict:
        c = self.assignment_commitment(exam_id)
        if c.chain_tx_hash:
            return {"anchored": True, "tx_hash": c.chain_tx_hash, "already": True}
        if self.chain is None:
            if raise_errors:
                raise Unavailable("no blockchain configured", code="chain_unavailable")
            return {"anchored": False, "reason": "no blockchain configured"}
        try:
            exam_commit = hashlib.sha256(canonical_json(c)).hexdigest()
            r = self.chain.anchor_root(exam_id, c.merkle_root_sha256, exam_commit,
                                       release_epoch(ReleaseContext(exam_id=exam_id, centre_id="C001", paper_id="P0001",
                                                                    release_at=self._exam(exam_id)["release_at"],
                                                                    package_id="x")), 1)
        except Exception as exc:  # chain is an online anchor, never a hard dependency
            self._incident(exam_id, None, "chain_anchor_failed", type(exc).__name__)
            if raise_errors:
                raise Unavailable(f"blockchain anchoring failed: {type(exc).__name__}", code="chain_unavailable")
            return {"anchored": False, "reason": type(exc).__name__}
        self.conn.execute("INSERT INTO chain_anchors(exam_id, kind, ref, value, tx_hash, block_number, created_at) "
                          "VALUES (?,?,?,?,?,?,?)", (exam_id, "assignment_root", exam_id, c.merkle_root_sha256,
                                                      r["tx_hash"], r.get("block_number"), utc_now()))
        self.conn.commit()
        self.log.append(exam_id, AuditAction.CHAIN_ANCHORED, details={"kind": "assignment_root", "tx_hash": r["tx_hash"]})
        return {"anchored": True, **r}

    def anchor_checkpoint(self, exam_id: str, chain_id: str) -> dict:
        head = self.audit.head(chain_id)
        if head is None:
            raise NotFound("empty chain")
        out = {"chain_id": chain_id, "sequence": head[0], "head_sha256": head[1], "anchored": False}
        tx = None
        if self.chain is not None:
            try:
                r = self.chain.anchor_checkpoint(chain_id, head[0], checkpoint_digest(chain_id, head[0], head[1]))
                tx = r["tx_hash"]
                self.conn.execute("INSERT INTO chain_anchors(exam_id, kind, ref, value, tx_hash, block_number, "
                                  "created_at) VALUES (?,?,?,?,?,?,?)",
                                  (exam_id, "audit_checkpoint", f"{chain_id}#{head[0]}", head[1], r["tx_hash"],
                                   r.get("block_number"), utc_now()))
                self.conn.commit()
                out.update(anchored=True, **r)
            except Exception as exc:
                out["reason"] = type(exc).__name__
        self.audit.checkpoint(chain_id, tx_hash=tx, at=head)
        self.log.append(exam_id, AuditAction.CHECKPOINT_CREATED, details={
            "chain_id": chain_id, "sequence": head[0], "anchored": out["anchored"]})
        return out

    def verify_checkpoints(self, exam_id: str) -> dict:
        """Compare locally stored audit chains with their checkpoints (local + on-chain digests)."""
        out = []
        for cp in self.audit.checkpoints():
            item = {"chain_id": cp["chain_id"], "sequence": cp["sequence"], "tx_hash": cp["tx_hash"]}
            rep = self.audit.verify(cp["chain_id"])
            item["local_chain_ok"] = rep.ok
            if self.chain is not None and cp["tx_hash"]:
                try:
                    onchain = self.chain.get_checkpoint(cp["chain_id"], cp["sequence"])
                    item["onchain_matches"] = onchain == checkpoint_digest(cp["chain_id"], cp["sequence"],
                                                                         cp["head_sha256"])
                except Exception as exc:
                    item["onchain_matches"] = None
                    item["reason"] = type(exc).__name__
            out.append(item)
        ok = all(i["local_chain_ok"] and i.get("onchain_matches", True) is not False for i in out)
        return {"ok": ok, "checkpoints": out}

    def chain_verification(self, exam_id: str) -> dict:
        c = self.assignment_commitment(exam_id)
        out = {"configured": self.chain is not None, "tx_hash": c.chain_tx_hash, "anchored": bool(c.chain_tx_hash)}
        if self.chain is None:
            return {**out, "verified": False, "reason": "no blockchain configured"}
        try:
            onchain = self.chain.get_root(exam_id)
        except Exception as exc:
            return {**out, "verified": False, "reason": f"chain unavailable: {type(exc).__name__}"}
        out["onchain"] = onchain
        out["verified"] = bool(onchain.get("exists")) and onchain.get("root") == c.merkle_root_sha256
        return out

    # ------------------------------------------------------------------ DISTRIBUTED
    def distribute(self, exam_id: str, *, candidates_per_centre: int = 3) -> dict:
        self._require(exam_id, ExamState.FROZEN, ExamState.DISTRIBUTED)
        v = self.verify_assignments(exam_id)
        if not v["ok"]:
            raise Conflict("assignment integrity check failed; refusing distribution", code="integrity_failure")
        out_dir = self.data_dir / "distribution" / exam_id
        out_dir.mkdir(parents=True, exist_ok=True)
        for cid in self._assignments(exam_id):
            path = out_dir / f"{cid}.bundle.json"
            cards_path = out_dir / f"{cid}.admit_cards.SYNTHETIC.json"
            if not path.exists():
                roster, cards = self._synthetic_roster(exam_id, cid, candidates_per_centre)
                path.write_text(json.dumps(self._bundle(exam_id, cid, roster)))
                cards_path.write_text(json.dumps(cards))
            self._set_centre_status(exam_id, cid, CentreStatus.STAGED)
        self.conn.commit()
        self.log.append(exam_id, AuditAction.PACKAGE_DISTRIBUTED, details={"bundles": len(self._assignments(exam_id))})
        self._transition(exam_id, ExamState.DISTRIBUTED)
        return {"bundles": len(self._assignments(exam_id)), "directory": str(out_dir)}

    def _synthetic_roster(self, exam_id: str, cid: str, n: int) -> tuple[list[dict], list[dict]]:
        roster, cards = [], []
        for k in range(1, n + 1):
            cand = f"{cid}-CAND{k:03d}"
            pin = f"{secrets.randbelow(10**6):06d}"
            salt = secrets.token_bytes(16)
            digest = hashlib.scrypt(pin.encode(), salt=salt, n=2**12, r=8, p=1).hex()
            roster.append({"candidate_id": cand, "salt_hex": salt.hex(), "pin_scrypt_hex": digest})
            cards.append({"candidate_id": cand, "pin": pin, "note": "SYNTHETIC admit card; no real identity data"})
        return roster, cards

    def _bundle(self, exam_id: str, cid: str, roster: list[dict]) -> dict:
        roster_body = canonical_json({"exam_id": exam_id, "centre_id": cid, "roster": roster})
        return {
            "format": "ghost-paper/centre-bundle/v1",
            "exam_id": exam_id, "centre_id": cid,
            "package": self.package(exam_id, cid).model_dump(mode="json"),
            "assignment_proof": self.proof(exam_id, cid).model_dump(mode="json"),
            "assignment_commitment": self.assignment_commitment(exam_id).model_dump(mode="json"),
            "trust_anchors": {"authority_public_b64": b64e(self.authority.public)},
            "roster": roster,
            "roster_signature_b64": b64e(ed25519_sign(self.authority.private, ROSTER_LABEL, roster_body)),
        }

    def bundle(self, exam_id: str, centre_id: str) -> dict:
        self._require(exam_id, ExamState.DISTRIBUTED, ExamState.RELEASE_READY, ExamState.RELEASED)
        path = self.data_dir / "distribution" / exam_id / f"{centre_id}.bundle.json"
        if not path.exists():
            raise NotFound("no bundle for centre")
        return json.loads(path.read_text())

    # ------------------------------------------------------------------ approvals
    def approval_statement(self, exam_id: str) -> dict:
        c = self.assignment_commitment(exam_id)
        return {"exam_id": exam_id, "merkle_root_sha256": c.merkle_root_sha256,
                "release_at": self._exam(exam_id)["release_at"], "num_assignments": c.num_assignments}

    def submit_approval(self, approval: TrusteeApproval) -> dict:
        exam_id = approval.exam_id
        self._require(exam_id, ExamState.DISTRIBUTED, ExamState.RELEASE_READY, ExamState.RELEASED)
        st = self.approval_statement(exam_id)
        trustee = self.trustees.get(approval.trustee_id)
        try:
            verify_approval(approval, trustee.public, exam_id=exam_id, merkle_root=st["merkle_root_sha256"],
                            release_at=st["release_at"], num_assignments=st["num_assignments"])
        except CryptoError as exc:
            self.log.append(exam_id, AuditAction.AUTH_REJECTED, details={"stage": "trustee_approval",
                                                                         "trustee_id": approval.trustee_id})
            raise Forbidden(f"invalid trustee approval: {exc}", code="invalid_approval")
        existing = self.conn.execute("SELECT json FROM approvals WHERE exam_id=? AND trustee_id=?",
                                     (exam_id, approval.trustee_id)).fetchone()
        if existing:
            prev = TrusteeApproval.model_validate_json(existing[0])
            if prev.decision != approval.decision:
                raise Conflict("trustee already submitted a different decision", code="approval_conflict")
        else:
            self.conn.execute("INSERT INTO approvals VALUES (?,?,?,?)",
                              (exam_id, approval.trustee_id, approval.model_dump_json(), utc_now()))
            self.conn.commit()
            self.log.append(exam_id, AuditAction.TRUSTEE_APPROVED if approval.decision.value == "approve"
                            else AuditAction.TRUSTEE_REJECTED, subject_ids=[f"trustee-{approval.trustee_id}"],
                            details={"trustee_id": approval.trustee_id, "decision": approval.decision.value})
        valid = self._valid_approvers(exam_id)
        if len(valid) >= 3 and self.state(exam_id) == ExamState.DISTRIBUTED:
            self._transition(exam_id, ExamState.RELEASE_READY)
        return {"quorum_reached": len(valid) >= 3, "valid_approvals": sorted(valid), "required": 3,
                "duplicate": existing is not None}

    def trustee_sign(self, exam_id: str, trustee_id: int, *, approve: bool = True) -> TrusteeApproval:
        """Convenience for demos: the trustee object (own key, own storage) signs; the system only verifies."""
        st = self.approval_statement(exam_id)
        return self.trustees[trustee_id].approve(exam_id, st["merkle_root_sha256"], st["release_at"],
                                                 st["num_assignments"], approve=approve, signed_at=_ts())

    def approvals(self, exam_id: str) -> list[TrusteeApproval]:
        return [TrusteeApproval.model_validate_json(r[0]) for r in self.conn.execute(
            "SELECT json FROM approvals WHERE exam_id=? ORDER BY trustee_id", (exam_id,))]

    def _valid_approvers(self, exam_id: str) -> set[int]:
        st = self.approval_statement(exam_id)
        return valid_approvers(self.approvals(exam_id), {i: t.public for i, t in self.trustees.items()},
                               exam_id=exam_id, merkle_root=st["merkle_root_sha256"], release_at=st["release_at"],
                               num_assignments=st["num_assignments"])

    # ------------------------------------------------------------------ release
    def authenticate_centre(self, action: str, exam_id: str, centre_id: str, nonce: str, issued_at: str,
                            signature_b64: str) -> Centre:
        centre = self.centre(centre_id)
        try:
            ed25519_verify(b64d(centre.ed25519_verify_key_b64), CENTRE_REQUEST_LABEL,
                           centre_request_message(action, exam_id, centre_id, nonce, issued_at),
                           b64d(signature_b64, expected_len=64, what="centre signature"))
            t = datetime.strptime(issued_at[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc).timestamp()
            if abs(t - datetime.now(timezone.utc).timestamp()) > MAX_REQUEST_SKEW_S:
                raise CryptoError("stale request")
            if not (8 <= len(nonce) <= 64):
                raise CryptoError("bad nonce")
            self.conn.execute("INSERT INTO used_nonces VALUES (?,?,?)", (centre_id, nonce, utc_now()))
            self.conn.commit()
        except (CryptoError, ValueError, sqlite3.IntegrityError) as exc:
            reason = "replayed nonce" if isinstance(exc, sqlite3.IntegrityError) else str(exc)
            self.log.append(exam_id, AuditAction.AUTH_REJECTED, centre_id=centre_id,
                            details={"stage": action, "reason": reason[:80]})
            raise Forbidden("centre authentication failed", code="centre_auth_failed")
        self.log.append(exam_id, AuditAction.CENTRE_AUTHENTICATED, centre_id=centre_id, details={"action": action})
        return centre

    def readiness(self, exam_id: str) -> dict:
        ex = self._exam(exam_id)
        st = ExamState(ex["state"])
        frozen = at_least(st, ExamState.FROZEN)
        valid = sorted(self._valid_approvers(exam_id)) if frozen else []
        t = datetime.strptime(ex["release_at"][:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc).timestamp()
        ts_status = "unknown"
        try:
            self.time.epoch_public(exam_id, ex["release_at"])
            ts_status = "reachable"
        except TimeServiceUnavailable:
            ts_status = "unavailable"
        except Exception:
            ts_status = "error"
        integrity = self.verify_assignments(exam_id) if frozen else None
        gates = {
            "assignments_frozen": frozen,
            "assignment_integrity": bool(integrity and integrity["ok"]),
            "distributed": at_least(st, ExamState.DISTRIBUTED),
            "trustee_quorum": len(valid) >= 3,
            "time_service": ts_status,
        }
        return {"exam_id": exam_id, "state": st.value, "release_at": ex["release_at"],
                "seconds_until_release_central_clock": round(t - datetime.now(timezone.utc).timestamp(), 1),
                "note": "countdown uses the central clock for display only; release is gated by the time service",
                "valid_trustee_approvals": valid, "gates": gates}

    def _issue(self, exam_id: str, centre_id: str, *, offline: bool) -> ReleaseToken:
        self._require(exam_id, ExamState.RELEASE_READY, ExamState.RELEASED)
        ex = self._exam(exam_id)
        pkg = self.package(exam_id, centre_id)
        try:
            verify_package(pkg, self.authority.public)
        except CryptoError as exc:
            self._incident(exam_id, centre_id, "package_invalid", str(exc))
            raise Conflict("package failed verification", code="integrity_failure")
        original = self.assignment_commitment(exam_id)
        verify_assignment_commitment(original, self.authority.public)
        proof = self.proof(exam_id, centre_id)
        if not verify_proof(proof, original.merkle_root_sha256) or proof.leaf.package_sha256 != package_sha256(pkg):
            self._incident(exam_id, centre_id, "assignment_integrity", "proof does not match original root")
            self.log.append(exam_id, AuditAction.INTEGRITY_FAILURE, centre_id=centre_id, details={"stage": "release"})
            raise Conflict("assignment not verifiable against the original signed root", code="integrity_failure")
        valid = sorted(self._valid_approvers(exam_id))
        if len(valid) < 3:
            raise Conflict("fewer than three valid trustee approvals", code="no_quorum")
        try:
            tpriv = self.time.reveal(exam_id, ex["release_at"])
        except TimeNotReached as exc:
            raise Conflict("release time not reached (independent time service)", code="before_release_time",
                           status=409) from exc
        except TimeServiceError as exc:
            raise Unavailable(f"time service: {exc}", code="time_service_unavailable") from exc
        shares = []
        for i in valid[:3]:
            req = sign_share_request(self.coordinator.private, exam_id, centre_id, pkg.context.package_id, i,
                                     secrets.token_hex(12))
            shares.append((i, self.trustees[i].release_share(req, pkg, proof)))
        token = build_token(pkg, shares, tpriv, offline=offline)
        del shares, tpriv
        raw = encode_token(token)
        channel = "offline" if offline else "online"
        now = utc_now()
        prev = self.conn.execute("SELECT paper_id FROM releases WHERE exam_id=? AND centre_id=?",
                                 (exam_id, centre_id)).fetchall()
        if any(p[0] != pkg.context.paper_id for p in prev):
            raise Conflict("a different paper was already released to this centre", code="variant_conflict")
        self.conn.execute(
            "INSERT INTO releases VALUES (?,?,?,?,?,?,?,1) ON CONFLICT(exam_id, centre_id, channel) DO UPDATE SET "
            "last_released_at=excluded.last_released_at, count=count+1",
            (exam_id, centre_id, channel, pkg.context.paper_id, hashlib.sha256(raw).hexdigest(), now, now))
        self._set_centre_status(exam_id, centre_id,
                                CentreStatus.RELEASED_OFFLINE if offline else CentreStatus.RELEASED_ONLINE)
        self.conn.commit()
        if self.state(exam_id) == ExamState.RELEASE_READY:
            self.log.append(exam_id, AuditAction.TIME_FACTOR_PUBLISHED, details={"source": "time_service"})
            self._transition(exam_id, ExamState.RELEASED)
        self.log.append(exam_id, AuditAction.RELEASE_OFFLINE_TOKEN_ISSUED if offline else AuditAction.RELEASE_ONLINE,
                        centre_id=centre_id, details={"token_raw_bytes": len(raw), "trustees": ",".join(map(str, valid[:3]))})
        return token

    def release_online(self, exam_id: str, centre_id: str) -> ReleaseToken:
        """Call only after authenticate_centre(); the API enforces this."""
        return self._issue(exam_id, centre_id, offline=False)

    def issue_offline_token(self, exam_id: str, centre_id: str) -> dict:
        token = self._issue(exam_id, centre_id, offline=True)
        raw = encode_token(token)
        b64 = to_base64(token)
        return {"exam_id": exam_id, "centre_id": centre_id, "token_b64": b64, "raw_bytes": len(raw),
                "encoded_bytes": len(b64.encode("ascii")), "max_bytes": 200,
                "channel": "simulated SMS / QR / manual entry"}

    def close(self, exam_id: str) -> None:
        self._transition(exam_id, ExamState.CLOSED)

    # ------------------------------------------------------------------ audit sync
    def sync_audit(self, events) -> dict:
        res = self.audit.ingest(list(events))
        if res.accepted or res.duplicates:
            ex = events[0].exam_id if events else None
            if ex:
                self.log.append(ex, AuditAction.AUDIT_SYNCED, centre_id=events[0].centre_id, details={
                    "accepted": res.accepted, "duplicates": res.duplicates, "conflicts": res.conflicts,
                    "rejected": res.rejected})
        return res.__dict__

    # ------------------------------------------------------------------ views
    def releases(self, exam_id: str) -> list[dict]:
        cols = ("centre_id", "channel", "paper_id", "first_released_at", "last_released_at", "count")
        return [dict(zip(cols, r)) for r in self.conn.execute(
            "SELECT centre_id, channel, paper_id, first_released_at, last_released_at, count FROM releases "
            "WHERE exam_id=? ORDER BY centre_id", (exam_id,))]

    def dashboard(self, exam_id: str) -> dict:
        ex = self._exam(exam_id)
        centres = self.centres()
        statuses = Counter(self.centre_statuses(exam_id).values())
        rel = self.releases(exam_id)
        anchors = [dict(zip(("kind", "ref", "tx_hash", "block_number"), r)) for r in self.conn.execute(
            "SELECT kind, ref, tx_hash, block_number FROM chain_anchors WHERE exam_id=? ORDER BY id", (exam_id,))]
        incidents = self.conn.execute("SELECT COUNT(*) FROM incidents WHERE exam_id=?", (exam_id,)).fetchone()[0]
        frozen = at_least(ExamState(ex["state"]), ExamState.FROZEN)
        sel_methods = Counter(r[0] for r in self.conn.execute("SELECT method FROM selections WHERE exam_id=?", (exam_id,)))
        return {
            "exam": self.exam_summary(exam_id),
            "data_source": "SYNTHETIC FIXTURES (not GhostForge/M2 output)" if ex["synthetic"] else "ingested papers",
            "centres": {"registered": len(centres),
                        "offline_at_release": sum(c.connectivity_at_release.value == "offline" for c in centres),
                        "by_status": dict(statuses)},
            "selection": dict(sel_methods),
            "assignments": {"frozen": frozen,
                            "commitment": self.assignment_commitment(exam_id).model_dump(mode="json") if frozen else None},
            "approvals": {"valid": sorted(self._valid_approvers(exam_id)) if frozen else [], "required": 3},
            "releases": {"online": sum(r["channel"] == "online" for r in rel),
                         "offline": sum(r["channel"] == "offline" for r in rel)},
            # 'releases' counts TOKEN ISSUANCE (unchanged for compatibility). Decryption is confirmed
            # only by verified centre-signed PACKAGE_DECRYPTED events (backend/forensics/reader.py).
            "release_evidence": self._release_evidence_counts(exam_id),
            "chain": {"configured": self.chain is not None, "anchors": anchors},
            "audit": {"chains": len(self.audit.chains()), "central_chain_ok": self.audit.verify("central-authority").ok},
            "incidents": incidents,
        }

    def paper_analytics(self, exam_id: str) -> dict:
        """Aggregates for the dashboard (M4). Counts and statistics only: no question text, no answers,
        no paper membership, no setter-to-question mapping. Every value is measured from stored data."""
        import math
        from backend.core.compliance import evaluate
        ex = self._exam(exam_id)
        bank, papers = self._bank(exam_id), self._papers(exam_id)
        out: dict = {"exam_id": exam_id, "state": ex["state"],
                     "data_source": "SYNTHETIC FIXTURES" if ex["synthetic"] else "ingested papers",
                     "generator_versions": sorted({p.generator_version for p in papers.values()})}
        if not papers:
            return {**out, "papers_ingested": False}
        topics = Counter(q.content.topic_id for q in bank.values())
        setters = Counter(q.protected.setter_id for q in bank.values())
        assigns = self._assignments(exam_id)
        selected = [papers[a.selected_paper_id] for a in assigns.values() if a.selected_paper_id]

        def spreads(ps):
            r = {}
            for theta in (-1.0, 0.0, 1.0):
                es = [math.fsum(1 / (1 + math.exp(-(theta - bank[q].protected.difficulty))) for q in p.question_ids)
                      for p in ps]
                r[str(theta)] = {"min": round(min(es), 4), "max": round(max(es), 4),
                                 "spread": round(max(es) - min(es), 4)}
            return r

        def exposure(ps):
            use = Counter(q for p in ps for q in p.question_ids)
            vals = [use.get(q, 0) for q in bank]
            st = Counter()
            for p in ps:
                st.update(bank[q].protected.setter_id for q in p.question_ids)
            return {"question": {"min": min(vals), "max": max(vals), "mean": round(sum(vals) / len(vals), 3),
                                 "unused": sum(v == 0 for v in vals)},
                    "setter": {"min": min(st.values()), "max": max(st.values()),
                               "mean": round(sum(st.values()) / len(st), 3),
                               "max_in_any_paper": max(max(Counter(bank[q].protected.setter_id
                                                                   for q in p.question_ids).values()) for p in ps)}}

        rows = self.conn.execute("SELECT paper_a, paper_b, paper_c FROM allocations WHERE exam_id=?",
                                 (exam_id,)).fetchall()
        gen = None
        for (body,) in self.conn.execute("SELECT body_json FROM audit_events WHERE exam_id=? AND body_json LIKE ? "
                                         "ORDER BY rowid DESC LIMIT 1", (exam_id, '%"papers_generated"%')):
            d = json.loads(body).get("details", {})
            gen = {k[4:]: v for k, v in d.items() if k.startswith("gen_")} or None
        fr = self.conn.execute("SELECT json FROM fairness_reports WHERE exam_id=?", (exam_id,)).fetchone()
        report = None
        if fr:
            r = FairnessReport.model_validate_json(fr[0])
            report = {"report_id": r.report_id, "passed": r.passed,
                      "all_constraints_satisfied": r.all_constraints_satisfied,
                      "max_pairwise_overlap": r.max_pairwise_overlap, "mean_pairwise_overlap": r.mean_pairwise_overlap,
                      "max_question_reuse": r.max_question_reuse}
        comp = {c.requirement_id: {"status": c.status.value, "measured": c.measured_value}
                for c in evaluate(self, exam_id).checks if c.requirement_id in {f"R0{i}" for i in range(3, 10)}}
        return {**out, "papers_ingested": True,
                "questions": {"total": len(bank), "topics": dict(sorted(topics.items()))},
                "setters": {"total": len(setters), "per_setter": dict(sorted(setters.items()))},
                "candidate_papers": len(papers), "selected_papers": len(selected),
                "rasch_spreads": {"candidates": spreads(list(papers.values())),
                                  "selected": spreads(selected) if selected else None},
                "exposure": {"candidates": exposure(list(papers.values())),
                             "selected": exposure(selected) if selected else None},
                "centre_overlap": ({"mode": "precomputed_groups" if self._candidate_groups(exam_id) else "random",
                                    **sel.overlap_stats([[papers[x] for x in r] for r in rows])} if rows else None),
                "generation_performance": gen,
                "fairness_report": report,
                "compliance_R03_R09": comp}

    def _release_evidence_counts(self, exam_id: str) -> dict | None:
        from backend.forensics.reader import ForensicReader
        try:
            rep = ForensicReader.from_system(self).release_evidence(exam_id)
        except ValueError:  # in-memory database: reader needs a file-backed DB
            return None
        return {**rep.counts, "basis": "token_issued counts issuance; decryption_confirmed requires a verified "
                                      "centre-signed event (centre attestation)"}

    def forensic_view(self, exam_id: str) -> dict:
        """INVESTIGATOR-ONLY (M3): paper membership + selected/released/unselected status. No answer keys."""
        papers = self._papers(exam_id)
        assigns = self._assignments(exam_id)
        released = {r["centre_id"] for r in self.releases(exam_id)}
        status = {pid: {"status": "unselected", "centre_id": None} for pid in papers}
        for cid, ca in assigns.items():
            for pid in ca.candidate_paper_ids:
                status[pid]["centre_id"] = cid
            status[ca.selected_paper_id]["status"] = "released" if cid in released else "selected"
        return {"exam_id": exam_id, "papers": [
            {"paper_id": pid, "paper_sha256": p.paper_sha256, "question_ids": p.question_ids, **status[pid]}
            for pid, p in sorted(papers.items())],
            "assignment_root": self.assignment_commitment(exam_id).merkle_root_sha256 if assigns else None}
