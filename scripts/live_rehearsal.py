"""Scripted end-to-end rehearsal against RUNNING Ghost Paper hosts (main + centre servers), over HTTPS.

This drives the same public APIs the dashboards use, records every step's real HTTP outcome, and writes a
JSON report. It is an AUTOMATED API rehearsal: it does not establish that two physical devices work
together (that requires the manual two-device rehearsal in docs/DEPLOYMENT.md), and "offline" for the
second centre is the centre server's connectivity switch, not an unplugged cable.

    .venv/bin/python scripts/live_rehearsal.py --central https://127.0.0.1:8443 --ca PKI/ca.crt \
        --centre C001=https://127.0.0.1:8444=DATA1 --centre C002=https://127.0.0.1:8445=DATA2 \
        --sheet ~/ghost-deploy/credentials.json --exam EX-LIVE01 --lead-min 4 --work ~/ghost-deploy/rehearsal

--centre ID=URL=DATA_DIR: DATA_DIR is the centre's data dir (operator token + public record), as the
superintendent would read them on that laptop. The second centre must be registered offline-at-release.
"""
from __future__ import annotations

import argparse
import base64
import json
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from trustee_signer.core import check_statement, init_keystore, load_keystore, sign_approval  # noqa: E402

REPORT: list[dict] = []


def step(name: str, r: httpx.Response | None, ok: bool, note: str = "") -> None:
    rec = {"step": name, "ok": ok, "status": r.status_code if r is not None else None, "note": note[:300]}
    REPORT.append(rec)
    print(f"[{'PASS' if ok else 'FAIL'}] {name} {rec['status'] or ''} {note[:140]}", flush=True)
    if not ok:
        raise SystemExit(f"rehearsal stopped at: {name}")


def expect(name: str, r: httpx.Response, codes: tuple[int, ...], note: str = "") -> dict:
    try:
        body = r.json()
    except ValueError:
        body = {"raw": r.text[:200]}
    step(name, r, r.status_code in codes, note or json.dumps(body)[:200])
    return body


class Api:
    def __init__(self, base: str, ca: str, token: str | None = None, operator: str | None = None):
        h = {"X-GP-Request": "1"}  # centre cookie sessions require it on state-changing requests (D051)
        if token:
            h["Authorization"] = f"Bearer {token}"
        if operator:
            h["X-Operator-Token"] = operator
        self.c = httpx.Client(base_url=base, verify=ca, headers=h, timeout=600)

    def get(self, p, **k):
        return self.c.get(p, **k)

    def post(self, p, **k):
        return self.c.post(p, **k)

    def put(self, p, **k):
        return self.c.put(p, **k)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--central", required=True)
    ap.add_argument("--ca", required=True)
    ap.add_argument("--centre", action="append", required=True, help="ID=URL=DATA_DIR")
    ap.add_argument("--sheet", required=True, help="credential sheet from backend.core.provision")
    ap.add_argument("--exam", required=True)
    ap.add_argument("--lead-min", type=float, default=4.0, help="minutes from now to release time T")
    ap.add_argument("--work", required=True, help="dir for trustee keystores + report (outside the repo)")
    ap.add_argument("--from-investigation", action="store_true",
                    help="resume: exam already released by an earlier run; run investigation + compliance only")
    a = ap.parse_args()
    work = Path(a.work).expanduser()
    work.mkdir(parents=True, exist_ok=True)
    centres = []
    for spec in a.centre:
        cid, url, data = spec.split("=", 2)
        centres.append({"id": cid, "url": url, "data": Path(data).expanduser()})
    sheet = {x["username"]: x for x in json.loads(Path(a.sheet).expanduser().read_text())["accounts"]}
    ex = a.exam
    anon = Api(a.central, a.ca)

    def login(user: str, hint: str, centre: str | None = None) -> Api:
        body = {"identifier": user, "password": sheet[user]["password"], "selected_role_hint": hint}
        if centre:
            body["centre_id_hint"] = centre
        b = expect(f"login {user}", anon.post("/api/v1/auth/login", json=body), (200,))
        return Api(a.central, a.ca, b["session"]["access_token"])

    try:
        # ---------------------------------------------------------------- auth
        expect("invalid credentials rejected", anon.post("/api/v1/auth/login", json={
            "identifier": "authority.01", "password": "wrong-password-123", "selected_role_hint": "exam_authority"}),
            (401,))
        auth = login("authority.01", "exam_authority")
        inv = login("investigator.01", "security_ops")
        setter = login("setter.s01", "paper_setter")
        supts = {c["id"]: login(f"supt.{c['id'].lower()}", "centre_admin", c["id"]) for c in centres}
        expect("role mismatch rejected", anon.post("/api/v1/auth/login", json={
            "identifier": "setter.s01", "password": sheet["setter.s01"]["password"],
            "selected_role_hint": "exam_authority"}), (401, 403))

        if a.from_investigation:
            return investigate_and_close(a, ex, auth, inv, setter)
        # ---------------------------------------------------------------- exam + setter
        t = (datetime.now(timezone.utc) + timedelta(minutes=a.lead_min)).replace(microsecond=0)
        release_at = t.strftime("%Y-%m-%dT%H:%M:%SZ")
        expect("create exam", auth.post("/api/v1/exams", json={"exam_id": ex, "release_at": release_at}), (200, 201))
        expect("setter cannot allocate (RBAC)", setter.post(f"/api/v1/exams/{ex}/allocation"), (401, 403))
        port = expect("setter portfolio", setter.get(f"/api/v1/exams/{ex}/setter/portfolio"), (200,))
        topic = port["assigned_topics"][0]["topic_id"]
        q = expect("setter drafts question", setter.post(f"/api/v1/exams/{ex}/setter/questions", json={
            "topic_id": topic, "stem": f"Rehearsal question authored live by setter S01 at {release_at}: which option is right?",
            "options": ["The first option", "The second option", "The third option", "The fourth option"],
            "correct_option_index": 2, "difficulty_b": 0.1}), (201,))
        expect("setter submits", setter.post(f"/api/v1/exams/{ex}/setter/questions/{q['question_id']}:submit"), (200,))
        expect("setter finalises", setter.post(f"/api/v1/exams/{ex}/setter:finalize", json={"confirm": True}), (200,))

        # ---------------------------------------------------------------- centres + roster
        admit: dict[str, list[dict]] = {}
        for c in centres:
            rec = json.loads((c["data"] / f"{c['id']}.public.json").read_text())
            expect(f"register centre {c['id']}", auth.post("/api/v1/centres", json=rec), (200, 201))
            admit[c["id"]] = []
            for n in range(1, 3):
                b = expect(f"{c['id']} registers candidate {n}", supts[c["id"]].post(
                    f"/api/v1/exams/{ex}/centres/{c['id']}/candidates",
                    json={"candidate_id": f"CAND-{c['id']}-{n:02d}", "hall_id": "HALL-A"}), (201,))
                admit[c["id"]].append(b["admit_card"])
        other = centres[1]["id"] if len(centres) > 1 else None
        if other:
            expect("superintendent cross-centre roster denied", supts[centres[0]["id"]].get(
                f"/api/v1/exams/{ex}/centres/{other}/candidates"), (403,))

        # ---------------------------------------------------------------- generation + selection
        g = expect("GhostForge generation (registered centres)", auth.post(
            f"/api/v1/exams/{ex}/papers:generate", json={"seed": 2026, "scale": "registered_centres"}), (200,))
        step("setter question used by GhostForge", None, g["question_sources"]["setter_contributed"] >= 1,
             json.dumps(g["question_sources"]))
        an = expect("fairness analytics", auth.get(f"/api/v1/exams/{ex}/analytics/papers"), (200,))
        step("fairness passed", None, bool(an.get("fairness_report", {}).get("passed")), json.dumps(an.get("fairness_report")))
        expect("allocate groups", auth.post(f"/api/v1/exams/{ex}/allocation"), (200,))
        for i, c in enumerate(centres):
            op = (c["data"] / "operator_token").read_text().strip()
            c["op"] = Api(c["url"], a.ca, operator=op)
            c["anon"] = Api(c["url"], a.ca)
            v = expect(f"{c['id']} sees blind options", c["op"].get("/local/v1/selection"), (200,))
            expect(f"{c['id']} signs selection", c["op"].post("/local/v1/selection", json={"label": v["options"][i % 3]}), (200,))
        expect("finalize selection", auth.post(f"/api/v1/exams/{ex}/selection:finalize"), (200,))
        expect("freeze assignments", auth.post(f"/api/v1/exams/{ex}/assignments:freeze"), (200,))
        anc = expect("anchor root on GhostLedger", auth.post(f"/api/v1/exams/{ex}/chain:anchor"), (200,))
        step("anchor transaction recorded", None, bool(anc.get("anchored")), json.dumps(anc))
        ch = expect("on-chain root verification", auth.get(f"/api/v1/exams/{ex}/chain"), (200,))
        step("on-chain root matches", None, bool(ch.get("verified")), json.dumps(ch)[:200])
        expect("distribute packages", auth.post(f"/api/v1/exams/{ex}/distribute"), (200,))
        for c in centres:
            expect(f"{c['id']} fetches + verifies bundle", c["op"].post("/local/v1/bundle:fetch"), (200,))
            cand = admit[c["id"]][0]
            s = expect(f"{c['id']} candidate login (before release)", c["anon"].post("/local/v1/sessions", json={
                "candidate_id": cand["candidate_id"], "pin": cand["pin"]}), (200,))
            cand["sid"] = s["session_id"]
            step(f"{c['id']} session id alone is not authorisation", None,
                 httpx.get(f"{c['url']}/local/v1/sessions/{s['session_id']}/paper", verify=a.ca).status_code == 401, "")
            expect(f"{c['id']} paper unavailable before decryption", c["anon"].get(f"/local/v1/sessions/{s['session_id']}/paper"), (409,))
        expect("wrong PIN rejected", centres[0]["anon"].post("/local/v1/sessions", json={
            "candidate_id": admit[centres[0]["id"]][1]["candidate_id"], "pin": "000000"}), (403,))

        # ---------------------------------------------------------------- rejections
        c1 = centres[0]
        expect("release without quorum rejected", c1["op"].post("/local/v1/release/online"), (409,))
        from offline_client.edge import CentreCredential, create_credential
        from offline_client.server import signed_centre_headers
        rogue_path = work / "rogue-credential.json"  # a fresh key claiming to be C001: never registered
        if not rogue_path.exists():
            create_credential(c1["id"], rogue_path)
        rogue = CentreCredential.load(rogue_path)
        expect("invalid centre credential rejected", anon.post(f"/api/v1/exams/{ex}/release/{c1['id']}",
               headers=signed_centre_headers(rogue, "release", ex)), (401, 403))

        # ---------------------------------------------------------------- trustees (local keys)
        auth_pub = anon.get("/api/v1/trust-anchors").json()["authority_public_b64"]
        pw = "rehearsal-passphrase-not-secret"
        for i in range(1, 6):
            ksp = work / f"trustee-T{i}.json"
            ks = load_keystore(ksp) if ksp.exists() else init_keystore(ksp, i, pw, authority_public_b64=auth_pub)
            expect(f"enrol T{i} device key", auth.post(f"/api/v1/trustees/{i}/key",
                   json={"public_key_b64": base64.b64encode(ks.public).decode()}), (200, 409))
        st = expect("release statement", anon.get(f"/api/v1/exams/{ex}/approvals/statement"), (200,))
        com = expect("signed commitment", anon.get(f"/api/v1/exams/{ex}/assignments/commitment"), (200,))
        for i in (1, 3, 5):
            ks = load_keystore(work / f"trustee-T{i}.json")
            checks = check_statement(ks, st, com)
            ap_ = sign_approval(ks, pw, st, decision="approve")
            tr = login(f"trustee.0{i}", "trustee")
            expect(f"T{i} signs locally + submits ({len(checks)} checks)", tr.post(
                f"/api/v1/exams/{ex}/approvals", json=ap_.model_dump(mode="json")), (200,))
        status = expect("approval status", auth.get(f"/api/v1/exams/{ex}/approvals/status"), (200,))
        step("quorum reached with verified signatures", None, bool(status.get("quorum_reached")),
             json.dumps([(x["trustee_id"], x["signature"]) for x in status["trustees"]]))
        if datetime.now(timezone.utc) < t - timedelta(seconds=5):
            expect("release before T rejected", c1["op"].post("/local/v1/release/online"), (409, 425))
        while datetime.now(timezone.utc) < t + timedelta(seconds=2):
            time.sleep(1)

        # ---------------------------------------------------------------- online release + exam (C001)
        rel = expect(f"{c1['id']} online release + local decryption", c1["op"].post("/local/v1/release/online"), (200,))
        cand = admit[c1["id"]][0]

        def take_exam(c, cand, label):
            pv = expect(f"{label}: paper view", c["anon"].get(f"/local/v1/sessions/{cand['sid']}/paper"), (200,))
            step(f"{label}: no answer key in paper", None,
                 not any("correct" in json.dumps(qq).lower() for qq in pv["questions"]), f"{len(pv['questions'])} questions")
            for qq in pv["questions"][:10]:
                expect(f"{label}: save {qq['question_id']}", c["anon"].put(f"/local/v1/sessions/{cand['sid']}/responses",
                       json={"question_id": qq["question_id"], "display_label": "B"}), (200,))
            pv2 = c["anon"].get(f"/local/v1/sessions/{cand['sid']}/paper").json()
            step(f"{label}: answers persisted", None, sum(1 for qq in pv2["questions"] if qq["answered"]) == 10,
                 f"deadline {pv2.get('deadline_at')}")
            expect(f"{label}: submit", c["anon"].post(f"/local/v1/sessions/{cand['sid']}/submit"), (200,))
            expect(f"{label}: change after submit rejected", c["anon"].put(
                f"/local/v1/sessions/{cand['sid']}/responses",
                json={"question_id": pv["questions"][0]["question_id"], "display_label": "A"}), (409,))
        take_exam(c1, cand, f"{c1['id']} candidate")
        expect(f"{c1['id']} audit sync", c1["op"].post("/local/v1/sync"), (200,))

        # ---------------------------------------------------------------- offline centre (C002)
        if len(centres) > 1:
            c2 = centres[1]
            expect(f"{c2['id']} link set offline (software switch)", c2["op"].post("/local/v1/connectivity", json={"online": False}), (200,))
            expect(f"{c2['id']} online release refused while offline", c2["op"].post("/local/v1/release/online"), (503,))
            tok = expect(f"central issues offline token for {c2['id']}", auth.post(
                f"/api/v1/exams/{ex}/release/{c2['id']}/offline-token?qr=true"), (200,))
            step("offline token is compact", None, tok["encoded_bytes"] <= 200, f"{tok['raw_bytes']} B raw / {tok['encoded_bytes']} B")
            expect(f"{c2['id']} tampered token rejected", c2["op"].post("/local/v1/release", json={
                "token_b64": tok["token_b64"][:-4] + ("AAAA" if not tok["token_b64"].endswith("AAAA") else "BBBB"),
                "channel": "manual"}), (400, 403, 422))
            expect(f"{c2['id']} offline release with manual token", c2["op"].post("/local/v1/release", json={
                "token_b64": tok["token_b64"], "channel": "manual"}), (200,))
            take_exam(c2, admit[c2["id"]][0], f"{c2['id']} offline candidate")
            stt = c2["op"].get("/local/v1/status").json()
            step(f"{c2['id']} has unsynced events while offline", None, stt["unsynced_audit_events"] > 0, json.dumps(stt)[:200])
            expect(f"{c2['id']} reconnect", c2["op"].post("/local/v1/connectivity", json={"online": True}), (200,))
            sy = expect(f"{c2['id']} sync after reconnect", c2["op"].post("/local/v1/sync"), (200,))
            stt = c2["op"].get("/local/v1/status").json()
            step(f"{c2['id']} fully synced", None, stt["unsynced_audit_events"] == 0, json.dumps(sy))

        return investigate_and_close(a, ex, auth, inv, setter)
    finally:
        out = work / "rehearsal_report.json"
        out.write_text(json.dumps({"kind": "automated API rehearsal (NOT physical multi-device verification)",
                                   "exam_id": ex, "finished_at": datetime.now(timezone.utc).isoformat(),
                                   "steps": REPORT}, indent=2))
        print(f"report: {out} ({sum(s['ok'] for s in REPORT)}/{len(REPORT)} steps passed)")


def investigate_and_close(a, ex, auth, inv, setter) -> int:
    # ---------------------------------------------------------------- investigation
    papers = expect("forensic papers (post-release)", inv.get(f"/api/v1/exams/{ex}/forensics/papers"), (200,))
    bank = expect("forensic bank (post-release)", inv.get(f"/api/v1/exams/{ex}/forensics/bank"), (200,))
    rp = next(p for p in papers["papers"] if p["status"] == "released")
    stems = {qq["content"]["question_id"]: qq["content"]["stem"] for qq in bank["questions"]}
    items = [stems[qid] for qid in rp["question_ids"][:30]]
    leak_id = f"LEAK-{int(time.time())}"
    sub = {"schema_version": "1.2.0", "leak_id": leak_id, "exam_id": ex,
           "received_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
           "source_description": f"SYNTHETIC rehearsal leak from released paper {rp['paper_id']}", "items": items}
    raw = json.dumps(sub).encode()
    evb = expect("store leak as evidence", inv.post(f"/api/v1/exams/{ex}/evidence", content=raw, headers={
        "Content-Type": "application/octet-stream", "X-Original-Name": f"{leak_id}.json",
        "X-Declared-Media-Type": "application/json"}), (200,))
    rep = expect("GhostTrace attribution", inv.post(f"/api/v1/exams/{ex}/leaks", json=sub), (200,))
    top = rep["report"]["paper_attributions"][0] if rep["report"]["paper_attributions"] else {}
    step("leak attributed to the released paper", None, top.get("paper_id") == rp["paper_id"],
         f"top={top.get('paper_id')} heuristic={top.get('heuristic_score')} kind={rep['report']['score_kind']}")
    step("no probability/credible interval in report", None,
         "credible_interval" not in json.dumps(rep) and "posterior\":" not in json.dumps(rep).replace("calibrated_posterior", ""), "")
    inc = expect("GhostBrain incident", inv.post(f"/api/v1/exams/{ex}/incidents",
                 json={"dedup_key": f"leak:{leak_id}", "summary": "rehearsal leak"}), (200, 201))
    iid = inc["incident_id"]
    co = expect("GhostBrain correlate from evidence bytes", inv.post(f"/api/v1/exams/{ex}/incidents/{iid}/correlate",
                json={"evidence_id": evb["evidence"]["evidence_id"]}), (200,))
    step("analysis not executed", None, co.get("executed") is False, co.get("interpretation", ""))
    expect("hypotheses", inv.get(f"/api/v1/exams/{ex}/incidents/{iid}/hypotheses"), (200,))
    expect("timeline", inv.get(f"/api/v1/exams/{ex}/incidents/{iid}/timeline"), (200,))
    rc = expect("advisory recommendations", inv.get(f"/api/v1/exams/{ex}/incidents/{iid}/recommendations"), (200,))
    step("recommendations advisory only", None, rc["executed"] is False and all(
        x.get("execution_status") == "not_executed" for x in rc["recommendations"]), f"{len(rc['recommendations'])} recs")
    expect("human review recorded", inv.post(f"/api/v1/exams/{ex}/incidents/{iid}/reviews", json={
        "decision": "needs_more_evidence", "idempotency_key": f"rev-{leak_id}", "comment": "rehearsal"}), (200,))
    expect("setter cannot read incidents", setter.get(f"/api/v1/exams/{ex}/incidents"), (401, 403))

    # ---------------------------------------------------------------- compliance + audit
    comp = expect("compliance report", auth.get(f"/api/v1/exams/{ex}/compliance"), (200,))
    step("28 requirements reported", None, len(comp["checks"]) == 28,
         " ".join(f"{c['requirement_id']}:{c['status']}" for c in comp["checks"]))
    au = expect("audit chains verify", auth.get(f"/api/v1/exams/{ex}/audit"), (200,))
    step("all audit chains valid", None, all(v["ok"] for v in au["verification"].values()),
         json.dumps({k: v["length"] for k, v in au["verification"].items()}))
    expect("logout", auth.post("/api/v1/auth/logout"), (200, 204))
    expect("token revoked after logout", auth.get("/api/v1/auth/session"), (401,))
    return 0


if __name__ == "__main__":
    sys.exit(main())
