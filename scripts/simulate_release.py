"""Full-scale GhostPaper release simulation (Member 1).

    .venv/bin/python scripts/simulate_release.py --workdir data/sim [--lead 60] [--chain-rpc http://127.0.0.1:8545]

* 500 centres generate their OWN credentials; 100 (seeded random) are offline at release.
* 1,500 SYNTHETIC candidate papers (labelled; not GhostForge/M2 output).
* The independent time service runs as a SEPARATE PROCESS on its own storage and clock.
* 400 online centres: Ed25519-authenticated release request -> token -> local decryption.
* 100 offline centres: token via simulated SMS outbox; the time service is then STOPPED and all
  100 decrypt in a separate subprocess in which every socket operation is blocked.
* Adversarial probes run against the real objects. Every number in the report is measured.
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import random
import secrets
import signal
import socket
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.core.database import connect, init_db  # noqa: E402
from backend.core.system import (  # noqa: E402
    CENTRE_REQUEST_LABEL,
    Conflict,
    Forbidden,
    GhostPaperSystem,
    centre_request_message,
)
from backend.integrity import selection as sel  # noqa: E402
from backend.integrity.audit import utc_now  # noqa: E402
from backend.integrity.paper_gate import synthetic_fairness_report  # noqa: E402
from backend.integrity.synthetic import synthetic_bank, synthetic_papers  # noqa: E402
from backend.schemas.token_codec import to_base64  # noqa: E402
from backend.security.keystore import load_or_create_signing  # noqa: E402
from backend.security.package import decrypt_package  # noqa: E402
from backend.security.primitives import CryptoError, b64d, b64e, ed25519_sign  # noqa: E402
from offline_client.edge import CentreCredential, EdgeError, create_credential, release_locally, verify_bundle  # noqa: E402
from offline_client.sms import SimulatedSmsGateway  # noqa: E402
from time_service.client import TimeServiceClient  # noqa: E402

EXAM = "EX-SIM500"
BLOCK_NETWORK = (ROOT / "scripts" / "run_disconnected.py")


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _start_time_service(workdir: Path, authority_pub_b64: str) -> tuple[subprocess.Popen, str]:
    port = _free_port()
    log = open(workdir / "time_service.log", "w")
    proc = subprocess.Popen([sys.executable, "-m", "time_service", "--port", str(port), "--data-dir",
                             str(workdir / "time_service"), "--authority-public-b64", authority_pub_b64],
                            cwd=ROOT, stdout=log, stderr=subprocess.STDOUT)
    url = f"http://127.0.0.1:{port}"
    import httpx
    for _ in range(100):
        try:
            if httpx.get(url + "/v1/health", timeout=0.5).status_code == 200:
                return proc, url
        except httpx.HTTPError:
            time.sleep(0.1)
    proc.kill()
    raise RuntimeError("time service did not start")


def _signed(cred: CentreCredential, action: str) -> dict:
    nonce = secrets.token_hex(12)
    issued = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    sig = ed25519_sign(cred.ed25519_private, CENTRE_REQUEST_LABEL,
                       centre_request_message(action, EXAM, cred.centre_id, nonce, issued))
    return {"nonce": nonce, "issued_at": issued, "signature_b64": b64e(sig)}


def load_ghostforge(out_dir: Path):
    """Read a GhostForge export (backend/paper_engine/exporter.py) without importing M2 code."""
    from backend.schemas.models import FairnessReport, Paper, Question
    r, rep = out_dir / "restricted", out_dir / "reports"
    bank = [Question.model_validate(q) for q in json.loads((r / "bank.json").read_text(encoding="utf-8"))]
    papers = [Paper.model_validate(p) for p in json.loads((r / "papers.json").read_text(encoding="utf-8"))]
    report = FairnessReport.model_validate(json.loads((rep / "fairness_report.json").read_text(encoding="utf-8")))
    groups = [g["paper_ids"] for g in json.loads((rep / "candidate_groups.json").read_text(encoding="utf-8"))["groups"]]
    return bank, papers, report, groups


def _forensic_phase(system, cid: str, rng: random.Random, leak_id: str = "LK-SIM-001") -> dict:
    """A leak of a RELEASED paper, investigated by the real GhostTrace and production GhostBrain (M3) through
    M1's ForensicContext / EvidenceVault / IncidentStore. Advisory only: nothing is executed."""
    from backend.forensics.integration import GhostTraceAdapter, build_forensic_context, load_ghostbrain, load_investigator
    from backend.forensics.response_auth import authenticated_caller
    from backend.forensics.vault import Actor
    from backend.schemas.canonical import canonical_json
    from backend.schemas.models import LeakSubmission

    out: dict = {}
    t = time.perf_counter()
    selected = system._assignments(EXAM)[cid].selected_paper_id
    bank = system._bank(EXAM)
    qids = rng.sample(list(system._papers(EXAM)[selected].question_ids), 30)
    items = [bank[q].content.stem for q in qids] + [
        f"In the case study about a regional transit timetable, the manager recorded {rng.randint(11, 97)} anomalies. "
        "Explain which governance control would most likely have prevented the first anomaly." for _ in range(3)]
    leak = LeakSubmission(leak_id=leak_id, exam_id=EXAM, received_at=utc_now()[:19] + "Z", items=items,
                          source_description="SYNTHETIC simulated leak: 30 released-paper items + 3 fabricated")
    inv_actor = Actor("investigator", "sim-investigator")
    ctx = build_forensic_context(system)
    ev = ctx.vault.store(EXAM, canonical_json(leak.model_dump(mode="json")), inv_actor,
                         declared_media_type="application/json", original_name="leak.json")
    out["leak"] = {"items": len(items), "fabricated_items": 3, "source_centre": cid, "true_paper": selected,
                   "evidence_id": ev.evidence_id}
    # step 17: GhostTrace through M1's adapter (the /leaks path)
    trace = GhostTraceAdapter(load_investigator(), ctx).investigate(EXAM, leak, inv_actor)
    rep = trace["report"]
    out["ghosttrace"] = {"adapter_mode": trace["adapter_mode"], "source_class": rep["source_class"],
                         "score_kind": rep["score_kind"],
                         "top_paper": rep["paper_attributions"][0]["paper_id"] if rep["paper_attributions"] else None,
                         "top_paper_correct": bool(rep["paper_attributions"]) and rep["paper_attributions"][0]["paper_id"] == selected,
                         "source_centre_listed": bool(rep["paper_attributions"]) and cid in rep["paper_attributions"][0]["centre_ids"],
                         "decoys_published_as_matches": sum(1 for m_ in rep["item_matches"][30:] if m_["question_id"]),
                         "evidence_bundle_vaulted": bool(trace["evidence_bundle_id"])}
    # steps 18-20: production GhostBrain over M1 persistence
    brain = load_ghostbrain(ctx)
    res = brain.analyze_leak(leak, source_evidence_id=ev.evidence_id, caller=authenticated_caller("investigator", "sim-investigator"),
                             actor=inv_actor)
    iid = res.incident_id
    recs = brain.get_recommendations(EXAM, iid, actor=inv_actor)
    seq, created = brain.record_human_review(EXAM, iid, decision="needs_more_evidence", idempotency_key="sim-review-1",
                                             reviewer=Actor("admin", "sim-admin"), comment="simulation review")
    _, again = brain.record_human_review(EXAM, iid, decision="needs_more_evidence", idempotency_key="sim-review-1",
                                         reviewer=Actor("admin", "sim-admin"), comment="simulation review")
    replay = brain.analyze_leak(leak, source_evidence_id=ev.evidence_id,
                                caller=authenticated_caller("investigator", "sim-investigator"), actor=inv_actor)
    out["ghostbrain"] = {"service": type(brain).__name__, "status": res.status, "incident_id": iid,
                         "ranked_hypotheses": len(res.ranked_hypotheses),
                         "hypothesis_score_kinds": sorted({h["score_kind"] for h in res.ranked_hypotheses}),
                         "timeline_entries": len(brain.get_timeline(EXAM, iid, actor=inv_actor)),
                         "recommendations": len(recs), "recommendations_executed": any(r.get("executed") for r in recs
                                                                                       if isinstance(r, dict)),
                         "human_review_sequence": seq, "human_review_created": created,
                         "human_review_replay_created": again, "replay_same_incident": replay.incident_id == iid}
    out["forensic_s"] = round(time.perf_counter() - t, 2)
    return out


def run_simulation(workdir: Path, *, lead_s: float = 60.0, n_centres: int = 500, n_offline: int = 100,
                   superintendent_fraction: float = 0.9, chain=None, seed: int = 2027,
                   ghostforge_dir: Path | None = None, forensics: bool = True) -> dict:
    workdir = Path(workdir)
    workdir.mkdir(parents=True, exist_ok=True)
    rng = random.Random(seed)
    m: dict = {"data_source": "SYNTHETIC FIXTURES (papers/bank are not GhostForge/M2 output)",
               "started_at": utc_now(), "centres": n_centres, "offline_centres": n_offline}
    t_total = time.perf_counter()

    authority = load_or_create_signing(workdir / "data" / "central" / "authority.json", "authority")
    ts_proc, ts_url = _start_time_service(workdir, b64e(authority.public))
    m["time_service"] = {"process_pid": ts_proc.pid, "url": ts_url, "separate_process": True}
    try:
        import httpx
        ts_pub = b64d(httpx.get(ts_url + "/v1/identity").json()["service_public_key_b64"], expected_len=32)
        tclient = TimeServiceClient(ts_pub, base_url=ts_url)
        conn = connect(workdir / "data" / "central.sqlite3")
        init_db(conn)
        system = GhostPaperSystem(conn, workdir / "data", tclient, chain=chain)

        # --- centres generate their own credentials; central registers public records only
        t = time.perf_counter()
        ids = [f"C{i:03d}" for i in range(1, n_centres + 1)]
        offline = set(rng.sample(ids, n_offline))
        creds: dict[str, Path] = {}
        for cid in ids:
            path = workdir / "centres" / cid / "credential.json"
            system.register_centre(create_credential(cid, path, offline=cid in offline))
            creds[cid] = path
        m["centre_registration_s"] = round(time.perf_counter() - t, 3)

        # --- papers: real GhostForge export (M2) or labelled synthetic fixtures
        t = time.perf_counter()
        groups = None
        if ghostforge_dir:
            bank, papers, gf_report, groups = load_ghostforge(Path(ghostforge_dir))
            if {p.exam_id for p in papers} != {EXAM}:
                raise SystemExit(f"GhostForge papers must be generated for {EXAM} (cli generate --exam {EXAM})")
            m["data_source"] = f"GhostForge (M2) export: {ghostforge_dir}"
            m["paper_load_s"] = round(time.perf_counter() - t, 3)
        else:
            bank = synthetic_bank()
            papers = synthetic_papers(bank, EXAM, count=3 * n_centres)
            gf_report = None
            m["paper_fixture_generation_s"] = round(time.perf_counter() - t, 3)

        release_at = (datetime.now(timezone.utc) + timedelta(seconds=lead_s)).strftime("%Y-%m-%dT%H:%M:%SZ")
        system.create_exam(EXAM, release_at, synthetic=not ghostforge_dir)
        t_provision = time.perf_counter()
        m["release_at"] = release_at
        m["lead_s"] = lead_s
        t = time.perf_counter()
        report = gf_report or synthetic_fairness_report(papers, bank, EXAM, utc_now()[:19] + "Z")
        gate = system.ingest(EXAM, bank, papers, report, expected_papers=3 * n_centres, candidate_groups=groups)
        m["paper_gate"] = {**gate, "seconds": round(time.perf_counter() - t, 3)}
        alloc = system.allocate(EXAM)
        m["allocation"] = {"candidates_allocated": conn.execute("SELECT COUNT(*) FROM allocation_papers").fetchone()[0],
                           "centres": alloc["centres"], "commitment": alloc["allocation_commitment"],
                           "mode": alloc["mode"], "intra_centre_overlap": alloc["intra_centre_overlap"]}

        # --- blind selection: most superintendents choose, the rest fall back
        choosers = rng.sample(ids, int(superintendent_fraction * n_centres))
        for cid in choosers:
            cred = CentreCredential.load(creds[cid])
            label = rng.choice(sel.LABELS)
            lc = system.selection_options(EXAM, cid)["label_commitment"]
            system.submit_selection(EXAM, cid, label, b64e(ed25519_sign(
                cred.ed25519_private, sel.SELECTION_LABEL, sel.selection_message(EXAM, cid, label, lc))))
        m["selection"] = system.finalize_selection(EXAM)

        # --- freeze: 500 packages + deposits + signed Merkle root
        t = time.perf_counter()
        commitment = system.freeze(EXAM)
        m["freeze_s"] = round(time.perf_counter() - t, 3)
        m["packages"] = conn.execute("SELECT COUNT(*) FROM packages WHERE exam_id=?", (EXAM,)).fetchone()[0]
        m["frozen_assignments"] = commitment.num_assignments
        m["merkle_root"] = commitment.merkle_root_sha256
        t = time.perf_counter()
        from backend.integrity.merkle import MerkleTree
        MerkleTree(system._tree(EXAM).leaves)
        m["merkle_build_ms"] = round((time.perf_counter() - t) * 1000, 2)
        t = time.perf_counter()
        from backend.integrity.merkle import verify_proof
        assert all(verify_proof(system.proof(EXAM, cid), commitment.merkle_root_sha256) for cid in ids)
        m["merkle_verify_all_500_ms"] = round((time.perf_counter() - t) * 1000, 2)
        m["chain_anchor"] = system.chain_verification(EXAM)
        system.distribute(EXAM)

        # --- trustees: 1 rejects, 3 approve; a duplicate submission is ignored
        system.submit_approval(system.trustee_sign(EXAM, 2, approve=False))
        for i in (1, 3, 5):
            system.submit_approval(system.trustee_sign(EXAM, i))
        dup = system.submit_approval(system.approvals(EXAM)[0])
        m["approvals"] = {"valid": sorted(system._valid_approvers(EXAM)), "duplicate_ignored": dup["duplicate"]}

        # --- adversarial before T
        adv: dict = {}
        before = datetime.strptime(release_at, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc) > datetime.now(timezone.utc)
        if before:
            try:
                system.release_online(EXAM, ids[0])
                adv["early_release_blocked"] = False
            except Conflict as exc:
                adv["early_release_blocked"] = exc.code == "before_release_time"
            # all five trustees' shares + centre credential, still before T: no time factor
            # Collusion model: every trustee opens its OWN share store with its OWN key (bypassing all
            # policy), and the centre contributes its private credential.
            pkg = system.package(EXAM, ids[0])
            from backend.release.trustee import SEAL_LABEL
            from backend.security.primitives import unseal
            shares = []
            for i, tr in system.trustees.items():
                sealed = json.loads(tr._db.execute("SELECT sealed_json FROM shares WHERE package_id=?",
                                                   (pkg.context.package_id,)).fetchone()[0])
                shares.append((i, unseal(tr.sealing.private, SEAL_LABEL, sealed, aad=pkg.context.package_id.encode())))
            try:
                decrypt_package(pkg, system.authority.public, CentreCredential.load(creds[ids[0]]).x25519_private,
                                shares, None)
                adv["all_trustees_plus_centre_before_T"] = "DECRYPTED (FAIL)"
            except CryptoError:
                adv["all_trustees_plus_centre_before_T"] = "blocked (no time factor)"
        else:
            adv["early_release_blocked"] = ("not tested: provisioning finished after T; increase --lead "
                                            "(or GHOST_SIM_LEAD_S for the test)")
        m["provisioning_s"] = round(time.perf_counter() - t_provision, 2)  # exam created -> release-ready
        m["seconds_before_T_when_ready"] = round(
            (datetime.strptime(release_at, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
             - datetime.now(timezone.utc)).total_seconds(), 1)

        # --- wait for T (the time service decides; we only sleep)
        while True:
            try:
                tclient.reveal(EXAM, release_at)
                break
            except Exception:
                time.sleep(0.5)

        # --- 400 online centres
        online_ids = [c for c in ids if c not in offline]
        ok, issue_ms, dec_ms = 0, [], []
        bundles = {}
        for cid in online_ids:
            cred = CentreCredential.load(creds[cid])
            t = time.perf_counter()
            system.authenticate_centre("release", EXAM, cid, **_signed(cred, "release"))
            tok = system.release_online(EXAM, cid)
            issue_ms.append((time.perf_counter() - t) * 1000)
            vb = verify_bundle(json.loads((workdir / "data" / "distribution" / EXAM / f"{cid}.bundle.json").read_text()))
            bundles[cid] = vb
            t = time.perf_counter()
            paper = release_locally(vb, cred, to_base64(tok), channel="online")
            dec_ms.append((time.perf_counter() - t) * 1000)
            ok += paper.paper_id == system._assignments(EXAM)[cid].selected_paper_id and len(paper.questions) == 90
        m["online"] = {"centres": len(online_ids), "succeeded": ok, "success_rate": ok / len(online_ids),
                       "token_issue_ms_mean": round(sum(issue_ms) / len(issue_ms), 2),
                       "local_verify_decrypt_ms_mean": round(sum(dec_ms) / len(dec_ms), 2)}

        # --- 100 offline centres: tokens via simulated SMS
        sms = SimulatedSmsGateway(workdir / "sms_outbox.jsonl")
        sizes = []
        t = time.perf_counter()
        for cid in sorted(offline):
            info = system.issue_offline_token(EXAM, cid)
            sizes.append((info["raw_bytes"], info["encoded_bytes"]))
            sms.send(cid, info["token_b64"])
        m["offline_token_issue_s_total"] = round(time.perf_counter() - t, 3)
        m["offline_token_sizes"] = {"raw_bytes": sorted({s[0] for s in sizes}), "base64_bytes": sorted({s[1] for s in sizes}),
                                    "max_transmitted_bytes": max(s[1] for s in sizes), "limit": 200,
                                    "sms_segment_chars": 160}

        # --- adversarial after T (real objects)
        a, b = sorted(offline)[:2]
        ta, tb = sms.receive(a), sms.receive(b)
        vba = verify_bundle(json.loads((workdir / "data" / "distribution" / EXAM / f"{a}.bundle.json").read_text()))
        cred_a, cred_b = CentreCredential.load(creds[a]), CentreCredential.load(creds[b])

        def rejected(fn) -> bool:
            try:
                fn()
                return False
            except (EdgeError, CryptoError, Forbidden, Conflict):
                return True

        raw = bytearray(base64.b64decode(ta))
        raw[30] ^= 0x40
        adv.update({
            "wrong_centre_token_rejected": rejected(lambda: release_locally(vba, cred_a, tb)),
            "corrupted_token_rejected": rejected(lambda: release_locally(vba, cred_a, base64.b64encode(bytes(raw)).decode())),
            "wrong_credential_rejected": rejected(lambda: release_locally(vba, CentreCredential(a, cred_b.x25519_private, cred_b.ed25519_private), ta)),
            "forged_centre_request_rejected": rejected(lambda: system.authenticate_centre(
                "release", EXAM, a, **_signed(cred_b, "release"))),
            "missing_time_factor_rejected": rejected(lambda: decrypt_package(
                vba.package, vba.authority_public, cred_a.x25519_private,
                [(s.trustee_id, bytes.fromhex(s.share_hex)) for s in __import__("offline_client.edge", fromlist=["x"]).parse_token_text(ta).shares], None)),
            "duplicate_approval_counted_once": m["approvals"]["valid"] == [1, 3, 5],
        })
        m["adversarial"] = adv

        # --- stop the time service; offline centres decrypt in a network-blocked subprocess
        ts_proc.send_signal(signal.SIGTERM)
        ts_proc.wait(timeout=10)
        m["time_service_stopped_before_offline_decrypt"] = True
        manifest = [{"centre_id": cid, "bundle": str(workdir / "data" / "distribution" / EXAM / f"{cid}.bundle.json"),
                     "credential": str(creds[cid]), "token": sms.receive(cid)} for cid in sorted(offline)]
        (workdir / "offline_manifest.json").write_text(json.dumps(manifest))
        env = {k: v for k, v in os.environ.items() if not k.startswith("GHOST_")}
        env["PYTHONPATH"] = str(ROOT)
        t = time.perf_counter()
        proc = subprocess.run([sys.executable, str(BLOCK_NETWORK), "batch-release", "--manifest",
                               str(workdir / "offline_manifest.json")], capture_output=True, text=True, env=env,
                              cwd=workdir, timeout=600)
        res = json.loads(proc.stdout) if proc.stdout.strip().startswith("{") else {"results": [], "error": proc.stderr[-500:]}
        good = sum(r.get("ok", False) and r["paper_id"] == system._assignments(EXAM)[r["centre_id"]].selected_paper_id
                   for r in res["results"])
        m["offline"] = {"centres": len(offline), "succeeded": good, "success_rate": good / len(offline),
                        "network_blocked_subprocess": True, "subprocess_exit": proc.returncode,
                        "subprocess_total_s": round(time.perf_counter() - t, 3),
                        "decrypt_ms_mean": round(sum(r.get("decrypt_ms", 0) for r in res["results"]) / max(1, len(res["results"])), 2)}

        # --- steps 16-20: leak -> GhostTrace -> GhostBrain incident -> advisory recommendations -> human review
        if forensics:
            m["forensics"] = _forensic_phase(system, online_ids[0], rng)

        # --- integrity + audit
        m["assignment_verification"] = system.verify_assignments(EXAM)
        t = time.perf_counter()
        reports = {c: system.audit.verify(c).ok for c in system.audit.chains()}
        m["audit"] = {"chains": len(reports), "all_verify": all(reports.values()),
                      "events": conn.execute("SELECT COUNT(*) FROM audit_events").fetchone()[0],
                      "verify_s": round(time.perf_counter() - t, 3)}
        m["checkpoint"] = system.anchor_checkpoint(EXAM, "central-authority")
        m["dashboard"] = {k: v for k, v in system.dashboard(EXAM).items() if k in ("centres", "selection", "releases")}
        m["state"] = system.state(EXAM).value
        from backend.core.compliance import evaluate
        comp = evaluate(system, EXAM)
        m["compliance"] = {"overall": comp.overall_status.value,
                           "by_status": {st: sorted(c.requirement_id for c in comp.checks if c.status.value == st)
                                         for st in sorted({c.status.value for c in comp.checks})}}
    finally:
        if ts_proc.poll() is None:
            ts_proc.kill()
    m["total_s"] = round(time.perf_counter() - t_total, 2)
    (workdir / "simulation_report.json").write_text(json.dumps(m, indent=2, default=str))
    return m


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workdir", default="data/sim")
    ap.add_argument("--lead", type=float, default=60.0, help="seconds from exam creation to T")
    ap.add_argument("--centres", type=int, default=500)
    ap.add_argument("--offline", type=int, default=100)
    ap.add_argument("--chain-rpc", help="deploy GhostLedger to this RPC and anchor the root")
    ap.add_argument("--ghostforge-dir", help=f"use a GhostForge export generated with --exam {EXAM}")
    ap.add_argument("--no-forensics", action="store_true", help="skip steps 16-20 (leak, GhostTrace, GhostBrain)")
    a = ap.parse_args()
    wd = Path(a.workdir)
    if wd.exists() and any(wd.iterdir()):
        print(f"refusing to reuse non-empty workdir {wd}", file=sys.stderr)
        return 2
    chain = None
    if a.chain_rpc:
        from backend.integrity.chain import GhostChain
        chain = GhostChain.deploy(a.chain_rpc, wd / "chain" / "deployment.json")
    m = run_simulation(wd, lead_s=a.lead, n_centres=a.centres, n_offline=a.offline, chain=chain,
                       ghostforge_dir=a.ghostforge_dir, forensics=not a.no_forensics)
    print(json.dumps(m, indent=2, default=str))
    ok = m["online"]["success_rate"] == 1.0 and m["offline"]["success_rate"] == 1.0
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
