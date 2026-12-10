"""Question-setter authoring and the central candidate roster (final full-stack integration).

Setter authoring
* A setter account is bound to one setter id (S01..S40). GhostForge assigns every setter to exactly one topic
  (SETTERS_PER_TOPIC per topic), so the setter may author only for that topic.
* Drafts are editable until submitted; submission locks the item; finalising locks the portfolio. All
  authoring is refused once the exam has left DRAFT (papers generated).
* Integration with GhostForge: at generation time each FINALISED portfolio's submitted questions replace
  the same number of that setter's GhostForge template questions in the same topic (nearest stated
  difficulty first). Bank size, topic and setter distribution are unchanged and the bank is re-validated.
  A setter's difficulty is the setter's own UNCALIBRATED estimate; the fairness verifier then measures the
  resulting papers. Remaining slots stay GhostForge synthetic template questions, and the generation result
  says how many of each were used.

Candidate roster
* Candidates are registered per centre before distribution. A 6-digit PIN is generated server-side and
  returned exactly once (the admit card); only scrypt(PIN) is stored and later signed into the centre bundle.
* centre_admin accounts can manage only their own centre.
"""

from __future__ import annotations

import hashlib
import json
import re
import secrets
import sqlite3

from backend.core.lifecycle import ExamState
from backend.integrity.audit import utc_now
from backend.schemas.canonical import canonical_sha256
from backend.schemas.common import QUESTIONS_PER_SETTER
from backend.schemas.models import ProtectedQuestionMetadata, Question, QuestionContent, QuestionOption

LABELS = ("A", "B", "C", "D")
CANDIDATE_RE = re.compile(r"^[A-Z0-9][A-Z0-9-]{3,40}$")
PIN_SCRYPT = dict(n=2**12, r=8, p=1)  # must match offline_client roster verification (D029)


class WorkspaceError(Exception):
    def __init__(self, status: int, code: str, detail: str):
        super().__init__(detail)
        self.status, self.code, self.detail = status, code, detail


def _topics() -> tuple[list[str], dict[str, str], int]:
    from backend.paper_engine.config import SETTERS_PER_TOPIC, TOPICS
    return sorted(TOPICS), dict(TOPICS), SETTERS_PER_TOPIC


def setter_topic(setter_id: str) -> str:
    order, _, per = _topics()
    n = int(setter_id[1:])
    if not 1 <= n <= len(order) * per:
        raise WorkspaceError(422, "invalid_setter", f"unknown setter {setter_id}")
    return order[(n - 1) // per]


def _norm(stem: str) -> str:
    return " ".join(stem.strip().lower().split())


class SetterService:
    def __init__(self, conn: sqlite3.Connection, exam_state, *, min_submissions: int = 1):
        self.conn = conn
        self.exam_state = exam_state  # callable exam_id -> ExamState (raises NotFound)
        self.min_submissions = min_submissions

    def _finalized(self, exam_id: str, setter_id: str) -> str | None:
        r = self.conn.execute("SELECT finalized_at FROM setter_portfolios WHERE exam_id=? AND setter_id=?",
                              (exam_id, setter_id)).fetchone()
        return r[0] if r else None

    def _editable(self, exam_id: str, setter_id: str) -> None:
        if self.exam_state(exam_id) != ExamState.DRAFT:
            raise WorkspaceError(409, "exam_not_draft", "authoring is closed: papers have been generated")
        if self._finalized(exam_id, setter_id):
            raise WorkspaceError(409, "portfolio_finalized", "portfolio is finalised and locked")

    @staticmethod
    def _item(r) -> dict:
        return {"question_id": r["draft_id"], "exam_id": r["exam_id"], "topic_id": r["topic_id"],
                "setter_id": r["setter_id"], "stem": r["stem"], "options": json.loads(r["options_json"]),
                "correct_option_index": r["correct_index"], "difficulty_b": r["difficulty_estimate"],
                "difficulty_kind": "setter_estimate_uncalibrated", "status": r["status"],
                "fingerprint_hash": r["fingerprint"], "created_at": r["created_at"], "updated_at": r["updated_at"]}

    def _validate(self, body: dict, setter_id: str) -> dict:
        topic = setter_topic(setter_id)
        if body["topic_id"] != topic:
            raise WorkspaceError(403, "topic_not_assigned", f"setter {setter_id} is assigned topic {topic} only")
        stem = body["stem"].strip()
        opts = [o.strip() for o in body["options"]]
        if len(stem) < 15:
            raise WorkspaceError(422, "stem_too_short", "stem must be at least 15 characters")
        if len(opts) != 4 or any(not o for o in opts) or len({o.lower() for o in opts}) != 4:
            raise WorkspaceError(422, "invalid_options", "exactly four distinct, non-empty options are required")
        if not 0 <= body["correct_option_index"] <= 3:
            raise WorkspaceError(422, "invalid_correct_option", "correct_option_index must be 0-3")
        b = float(body["difficulty_b"])
        if not -3.0 <= b <= 3.0:
            raise WorkspaceError(422, "invalid_difficulty", "difficulty estimate must be within -3..3 logits")
        return {"topic_id": topic, "stem": stem, "options": opts, "correct": body["correct_option_index"], "b": b}

    def _fingerprint(self, v: dict) -> str:
        return hashlib.sha256(json.dumps([_norm(v["stem"]), v["options"], v["correct"]]).encode()).hexdigest()

    def portfolio(self, exam_id: str, setter_id: str, status: str | None = None) -> dict:
        state = self.exam_state(exam_id)
        _, names, _ = _topics()
        topic = setter_topic(setter_id)
        rows = self.conn.execute("SELECT * FROM setter_questions WHERE exam_id=? AND setter_id=? ORDER BY draft_id",
                                 (exam_id, setter_id)).fetchall()
        items = [self._item(r) for r in rows if status is None or r["status"] == status]
        submitted = sum(1 for r in rows if r["status"] == "submitted")
        return {"exam_id": exam_id, "setter_id": setter_id, "exam_state": state.value,
                "quota_required": QUESTIONS_PER_SETTER, "submitted_count": submitted,
                "draft_count": len(rows) - submitted, "approved_count": 0,
                "portfolio_finalized": self._finalized(exam_id, setter_id) is not None,
                "assigned_topics": [{"topic_id": topic, "topic_name": names[topic],
                                     "target_count": QUESTIONS_PER_SETTER}],
                "pagination": {"page": 1, "page_size": len(items), "total_items": len(items)}, "items": items}

    def create(self, exam_id: str, setter_id: str, body: dict) -> dict:
        self._editable(exam_id, setter_id)
        v = self._validate(body, setter_id)
        n = self.conn.execute("SELECT COUNT(*) FROM setter_questions WHERE exam_id=? AND setter_id=?",
                              (exam_id, setter_id)).fetchone()[0]
        if n >= QUESTIONS_PER_SETTER:
            raise WorkspaceError(409, "quota_full", f"setter quota of {QUESTIONS_PER_SETTER} questions reached")
        draft_id = f"SQ-{setter_id}-{secrets.token_hex(4).upper()}"
        now = utc_now()
        try:
            self.conn.execute("INSERT INTO setter_questions VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                              (exam_id, draft_id, setter_id, v["topic_id"], v["stem"], _norm(v["stem"]),
                               json.dumps(v["options"]), v["correct"], v["b"], "draft", self._fingerprint(v), now, now))
            self.conn.commit()
        except sqlite3.IntegrityError as exc:
            raise WorkspaceError(409, "duplicate_stem", "an identical question stem already exists") from exc
        return self.get(exam_id, setter_id, draft_id)

    def get(self, exam_id: str, setter_id: str, draft_id: str) -> dict:
        r = self.conn.execute("SELECT * FROM setter_questions WHERE exam_id=? AND draft_id=?",
                              (exam_id, draft_id)).fetchone()
        if r is None:
            raise WorkspaceError(404, "not_found", "question not found")
        if r["setter_id"] != setter_id:
            raise WorkspaceError(403, "not_owner", "question belongs to another setter")
        return self._item(r)

    def update(self, exam_id: str, setter_id: str, draft_id: str, body: dict) -> dict:
        cur = self.get(exam_id, setter_id, draft_id)
        self._editable(exam_id, setter_id)
        if cur["status"] != "draft":
            raise WorkspaceError(409, "question_locked", "submitted questions cannot be edited")
        v = self._validate(body, setter_id)
        try:
            self.conn.execute("UPDATE setter_questions SET stem=?, stem_norm=?, options_json=?, correct_index=?, "
                              "difficulty_estimate=?, fingerprint=?, updated_at=? WHERE exam_id=? AND draft_id=?",
                              (v["stem"], _norm(v["stem"]), json.dumps(v["options"]), v["correct"], v["b"],
                               self._fingerprint(v), utc_now(), exam_id, draft_id))
            self.conn.commit()
        except sqlite3.IntegrityError as exc:
            raise WorkspaceError(409, "duplicate_stem", "an identical question stem already exists") from exc
        return self.get(exam_id, setter_id, draft_id)

    def submit(self, exam_id: str, setter_id: str, draft_id: str) -> dict:
        cur = self.get(exam_id, setter_id, draft_id)
        self._editable(exam_id, setter_id)
        if cur["status"] != "draft":
            raise WorkspaceError(409, "question_locked", "question already submitted")
        now = utc_now()
        self.conn.execute("UPDATE setter_questions SET status='submitted', updated_at=? WHERE exam_id=? AND draft_id=?",
                          (now, exam_id, draft_id))
        self.conn.commit()
        return {"question_id": draft_id, "status": "submitted", "updated_at": now}

    def review(self, exam_id: str, setter_id: str) -> dict:
        p = self.portfolio(exam_id, setter_id)
        warnings = []
        if p["draft_count"]:
            warnings.append(f"{p['draft_count']} draft question(s) are not submitted and will not be used")
        if p["submitted_count"] < QUESTIONS_PER_SETTER:
            warnings.append(f"{QUESTIONS_PER_SETTER - p['submitted_count']} of this setter's slots will be filled "
                            "with GhostForge synthetic template questions")
        ready = (p["submitted_count"] >= self.min_submissions and not p["portfolio_finalized"]
                 and p["exam_state"] == ExamState.DRAFT.value)
        return {"exam_id": exam_id, "setter_id": setter_id, "quota_required": QUESTIONS_PER_SETTER,
                "submitted_count": p["submitted_count"],
                "remaining_quota": QUESTIONS_PER_SETTER - p["submitted_count"],
                "topics_covered": 1 if p["submitted_count"] else 0, "duplicate_question_ids": [],
                "validation_warnings": warnings, "minimum_submissions": self.min_submissions,
                "ready_to_finalize": ready, "portfolio_finalized": p["portfolio_finalized"]}

    def finalize(self, exam_id: str, setter_id: str) -> dict:
        self._editable(exam_id, setter_id)
        r = self.review(exam_id, setter_id)
        if r["submitted_count"] < self.min_submissions:
            raise WorkspaceError(422, "quota_unmet",
                                 f"at least {self.min_submissions} submitted question(s) required to finalise")
        now = utc_now()
        self.conn.execute("INSERT INTO setter_portfolios VALUES (?,?,?)", (exam_id, setter_id, now))
        self.conn.commit()
        return {"exam_id": exam_id, "setter_id": setter_id, "portfolio_finalized": True, "finalized_at": now,
                "submitted_count": r["submitted_count"]}

    # ------------------------------------------------------------------ GhostForge integration
    def contributions(self, exam_id: str) -> dict[str, list[dict]]:
        rows = self.conn.execute(
            "SELECT q.* FROM setter_questions q JOIN setter_portfolios p ON p.exam_id=q.exam_id AND "
            "p.setter_id=q.setter_id WHERE q.exam_id=? AND q.status='submitted' ORDER BY q.setter_id, q.created_at",
            (exam_id,)).fetchall()
        out: dict[str, list[dict]] = {}
        for r in rows:
            out.setdefault(r["setter_id"], []).append(self._item(r))
        return out


def apply_contributions(bank: list[Question], contributions: dict[str, list[dict]]) -> tuple[list[Question], dict]:
    """Replace each contributing setter's GhostForge template items with the setter's submitted questions."""
    from backend.paper_engine.question_bank import validate_bank
    by_id = {q.content.question_id: q for q in bank}
    stems = {_norm(q.content.stem) for q in bank}
    used = 0
    for setter_id, items in sorted(contributions.items()):
        slots = [q for q in bank if q.protected.setter_id == setter_id]
        free = {q.content.question_id: q for q in slots}
        for it in items:
            if _norm(it["stem"]) in stems:
                raise WorkspaceError(409, "duplicate_stem", f"{it['question_id']} duplicates a bank stem")
            qid = min(free, key=lambda k: (abs(free[k].protected.difficulty - it["difficulty_b"]), k))
            slot = free.pop(qid)
            content = QuestionContent(question_id=qid, topic_id=slot.content.topic_id, stem=it["stem"],
                                      options=[QuestionOption(label=LABELS[i], text=t)
                                               for i, t in enumerate(it["options"])])
            prot = ProtectedQuestionMetadata(question_id=qid, setter_id=setter_id,
                                             correct_option=LABELS[it["correct_option_index"]],
                                             difficulty=it["difficulty_b"], content_sha256=canonical_sha256(content))
            stems.discard(_norm(slot.content.stem))
            stems.add(_norm(it["stem"]))
            by_id[qid] = Question(content=content, protected=prot)
            used += 1
    new_bank = [by_id[q.content.question_id] for q in bank]
    errs = validate_bank(new_bank)
    if errs:
        raise WorkspaceError(422, "bank_invalid", "; ".join(errs[:5]))
    return new_bank, {"setter_contributed": used, "ghostforge_template": len(new_bank) - used,
                      "contributing_setters": sorted(contributions),
                      "setter_difficulty": "setter estimates, uncalibrated"}


class RosterService:
    def __init__(self, conn: sqlite3.Connection, exam_state, centre_exists):
        self.conn = conn
        self.exam_state = exam_state
        self.centre_exists = centre_exists

    @staticmethod
    def _entry(r) -> dict:
        return {"candidate_id": r["candidate_id"], "exam_id": r["exam_id"], "centre_id": r["centre_id"],
                "hall_id": r["hall_id"], "terminal_id": r["terminal_id"],
                "registration_status": r["registration_status"], "local_session_id": None,
                "session_status": "unknown_central", "updated_at": r["created_at"]}

    def list(self, exam_id: str, centre_id: str) -> dict:
        self.exam_state(exam_id)
        self.centre_exists(centre_id)
        rows = self.conn.execute("SELECT * FROM roster WHERE exam_id=? AND centre_id=? ORDER BY candidate_id",
                                 (exam_id, centre_id)).fetchall()
        return {"exam_id": exam_id, "centre_id": centre_id,
                "pagination": {"page": 1, "page_size": len(rows), "total_items": len(rows)},
                "counts": {"total": len(rows)},
                "session_status_source": "Session progress is held by the centre's local server (/local/v1).",
                "candidates": [self._entry(r) for r in rows]}

    def register(self, exam_id: str, centre_id: str, candidate_id: str, hall_id: str | None,
                 terminal_id: str | None) -> dict:
        state = self.exam_state(exam_id)
        self.centre_exists(centre_id)
        if state not in (ExamState.DRAFT, ExamState.GENERATED, ExamState.FROZEN):
            raise WorkspaceError(409, "roster_closed", "the roster is sealed into centre bundles at distribution")
        if not CANDIDATE_RE.match(candidate_id):
            raise WorkspaceError(422, "invalid_candidate_id", "candidate id: 4-41 chars, A-Z 0-9 -")
        pin = f"{secrets.randbelow(10**6):06d}"
        salt = secrets.token_bytes(16)
        digest = hashlib.scrypt(pin.encode(), salt=salt, **PIN_SCRYPT).hex()
        try:
            self.conn.execute("INSERT INTO roster VALUES (?,?,?,?,?,?,?,?,?)",
                              (exam_id, centre_id, candidate_id, hall_id, terminal_id, salt.hex(), digest,
                               "registered", utc_now()))
            self.conn.commit()
        except sqlite3.IntegrityError as exc:
            raise WorkspaceError(409, "duplicate_candidate", "candidate already registered for this exam") from exc
        r = self.conn.execute("SELECT * FROM roster WHERE exam_id=? AND candidate_id=?",
                              (exam_id, candidate_id)).fetchone()
        return {**self._entry(r), "admit_card": {"candidate_id": candidate_id, "pin": pin,
                                                 "note": "Shown once. Only scrypt(PIN) is stored."}}

    def bundle_roster(self, exam_id: str, centre_id: str) -> list[dict]:
        rows = self.conn.execute("SELECT candidate_id, salt_hex, pin_scrypt_hex FROM roster WHERE exam_id=? AND "
                                 "centre_id=? ORDER BY candidate_id", (exam_id, centre_id)).fetchall()
        return [{"candidate_id": r[0], "salt_hex": r[1], "pin_scrypt_hex": r[2]} for r in rows]
