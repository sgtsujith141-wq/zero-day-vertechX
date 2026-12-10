"""Phase 2 item 1: how the paper reaches each candidate.
One decrypted paper per centre; each candidate gets the same question ids in a deterministic per-candidate order
with shuffled options; the server maps a displayed label back to the original option, so two candidates who
click DIFFERENT displayed letters for the same original correct option both score +1."""

import json

import pytest
from fastapi.testclient import TestClient

from offline_client.server import create_local_app
from tests.harness import EXAM, build, to_state

CID = "C005"  # offline centre


@pytest.fixture
def centre(tmp_path):
    env = to_state(build(tmp_path, 6, 2), "RELEASE_READY")
    env.after_T()
    tok = env.system.issue_offline_token(EXAM, CID)["token_b64"]
    app = create_local_app(env.bundle_path(CID), env.creds[CID], env.tmp / "local" / CID)
    op = {"X-Operator-Token": app.state.operator_token_path.read_text().strip(), "X-GP-Request": "1"}
    with TestClient(app, headers={"X-GP-Request": "1"}) as c:
        assert c.post("/local/v1/release", json={"token_b64": tok}, headers=op).status_code == 200
        cards = json.loads((env.tmp / "data" / "distribution" / EXAM / f"{CID}.admit_cards.SYNTHETIC.json").read_text())
        yield env, c, op, cards


def _login(c, card):
    # each candidate on their own terminal: a fresh client keeps cookies apart
    t = TestClient(c.app, headers={"X-GP-Request": "1"})
    r = t.post("/local/v1/sessions", json={"candidate_id": card["candidate_id"], "pin": card["pin"]})
    assert r.status_code == 200, r.text
    return t, r.json()["session_id"]


def test_same_ids_different_order_no_text_for_superintendent(centre):
    env, c, op, cards = centre
    (t1, s1), (t2, s2) = _login(c, cards[0]), _login(c, cards[1])
    d = c.get("/local/v1/delivery", headers=op)
    assert d.status_code == 200
    body = d.json()
    assert body["questions"] == 90 and body["all_same_question_set"] is True
    o1, o2 = (x["question_order"] for x in body["candidates"][:2])
    assert sorted(o1) == sorted(o2) and o1 != o2
    # ids and permutations only: no stem or option text reaches the superintendent view
    paper = t1.get(f"/local/v1/sessions/{s1}/paper").json()
    texts = [paper["questions"][0]["stem"]] + [o["text"] for o in paper["questions"][0]["options"]]
    assert not any(tx in d.text for tx in texts)
    assert c.get("/local/v1/delivery").status_code == 401  # superintendent only


def test_displayed_B_and_D_for_same_original_answer_both_score(centre):
    env, c, op, cards = centre
    s = env.system
    bank = s._bank(EXAM)
    sess = [(card, *_login(c, card)) for card in cards[:4]]
    views = [{q["question_id"]: q for q in t.get(f"/local/v1/sessions/{sid}/paper").json()["questions"]} for _, t, sid in sess]

    def shown(view_q, qid):  # displayed letter of the original correct option in this candidate's view
        correct_text = next(o.text for o in bank[qid].content.options if o.label == bank[qid].protected.correct_option)
        return next(o["display_label"] for o in view_q["options"] if o["text"] == correct_text)

    # seeds are random per session: search candidate pairs for one question shown as B to one and D to the other
    i, j, qid = next((i, j, q) for i in range(4) for j in range(4) if i != j for q in views[i]
                     if shown(views[i][q], q) == "B" and shown(views[j][q], q) == "D")
    (card1, t1, s1), (card2, t2, s2) = sess[i], sess[j]
    assert t1.put(f"/local/v1/sessions/{s1}/responses", json={"question_id": qid, "display_label": "B"}).status_code == 200
    assert t2.put(f"/local/v1/sessions/{s2}/responses", json={"question_id": qid, "display_label": "D"}).status_code == 200
    stored = {r["candidate_id"]: r["label"] for r in c.get("/local/v1/responses", headers=op).json()["responses"]
              if r["question_id"] == qid}
    correct = bank[qid].protected.correct_option.value
    assert stored == {card1["candidate_id"]: correct, card2["candidate_id"]: correct}
    score = {cand: int(lab == correct) for cand, lab in stored.items()}  # +1 correct, 0 otherwise (owner's policy)
    assert set(score.values()) == {1}
