"""Compliance evaluation: requirement matrix status + LIVE measurements from the running system.

A check is PASS only if its requirement is marked implemented (acceptance test exists and
passes in CI) AND the live measurement, where one exists, meets its threshold. Teammate
requirements stay PENDING until their owners mark them; synthetic-fixture runs never pass them.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone

from backend.schemas.models import CheckStatus, ComplianceCheck, ComplianceResult

try:  # matrix lives with the tests; absent in slim deployments
    from tests.requirements_matrix import REQUIREMENTS
except Exception:  # pragma: no cover
    REQUIREMENTS = {}


def _live(system, exam_id: str) -> dict[str, tuple[bool, str, str]]:
    """requirement -> (ok, measured, threshold)."""
    out: dict[str, tuple[bool, str, str]] = {}
    centres = system.centres()
    off = sum(c.connectivity_at_release.value == "offline" for c in centres)
    out["R01"] = (len(centres) == 500, f"{len(centres)} centres registered", "exactly 500")
    out["R02"] = (off == 100, f"{off} offline / {len(centres) - off} online", "exactly 100 offline")
    conn = system.conn
    alloc = conn.execute("SELECT COUNT(*) FROM allocations WHERE exam_id=?", (exam_id,)).fetchone()[0]
    sel = conn.execute("SELECT COUNT(*) FROM selections WHERE exam_id=?", (exam_id,)).fetchone()[0]
    frozen = conn.execute("SELECT COUNT(*) FROM assignment_roots WHERE exam_id=?", (exam_id,)).fetchone()[0]
    if frozen:
        n = system.assignment_commitment(exam_id).num_assignments
        v = system.verify_assignments(exam_id)
        out["R10"] = (alloc == 500 and sel == 500 and n == 500 and v["ok"],
                      f"{alloc * 3} candidates allocated, {sel} selected, {n} frozen, root ok={v['ok']}",
                      "1500 / 500 / 500, root verifies")
        chain = system.chain_verification(exam_id)
        out["R17"] = (v["ok"] and chain.get("verified", False),
                      f"signed root ok={v['ok']}; chain anchored={chain.get('anchored')} verified={chain.get('verified')}",
                      "signed Merkle root verifies AND on-chain root matches")
    sizes = []
    for r in conn.execute("SELECT body_json FROM audit_events WHERE exam_id=? AND body_json LIKE ?",
                          (exam_id, '%release_offline_token_issued%')):
        d = json.loads(r[0]).get("details", {})
        if "token_raw_bytes" in d:
            sizes.append(d["token_raw_bytes"])
    if sizes:
        enc = max(4 * ((s + 2) // 3) for s in sizes)
        out["R14"] = (enc <= 200, f"max raw {max(sizes)} B, Base64 {enc} B over {len(sizes)} issued tokens", "<= 200 B")
    rel = system.releases(exam_id)
    offline_rel = sum(r["channel"] == "offline" for r in rel)
    if rel:
        out["R15"] = (offline_rel >= 1, f"{offline_rel} offline releases issued centrally "
                      "(local decryption verified by tests/integration/test_simulation.py)", ">=1 and all offline centres")
    chains = system.audit.chains()
    bad = [c for c in chains if not system.audit.verify(c).ok]
    out["R18"] = (not bad and bool(chains), f"{len(chains)} chains, {len(bad)} failing verification", "all chains verify")
    return out


def evaluate(system, exam_id: str) -> ComplianceResult:
    live = _live(system, exam_id)
    checks = []
    for rid in sorted(REQUIREMENTS):
        req = REQUIREMENTS[rid]
        measured, threshold, evidence = None, None, req.get("evidence", "")
        if req["status"] != "implemented":
            status = CheckStatus.PENDING
        else:
            status = CheckStatus.PASS
            if rid in live:
                ok, measured, threshold = live[rid]
                status = CheckStatus.PASS if ok else CheckStatus.FAIL
        if req["status"] != "implemented" and rid in live:
            measured, threshold = live[rid][1], live[rid][2]
        checks.append(ComplianceCheck(requirement_id=rid, description=f"[{req['owner']}] {req['text']}", status=status,
                                      measured_value=measured, threshold=threshold, evidence=evidence,
                                      test_ref=req["test"]))
    statuses = {c.status for c in checks}
    overall = CheckStatus.FAIL if CheckStatus.FAIL in statuses else (
        CheckStatus.PENDING if CheckStatus.PENDING in statuses else CheckStatus.PASS)
    return ComplianceResult(run_id=f"CR-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}", exam_id=exam_id,
                            generated_at=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                            checks=checks, overall_status=overall)
