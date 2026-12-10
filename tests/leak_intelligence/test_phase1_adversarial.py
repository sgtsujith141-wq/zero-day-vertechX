"""Targeted adversarial tests for Phase 1 GhostTrace security & statistical integrity."""

from __future__ import annotations

from backend.integrity.synthetic import paper_sha256
from backend.leak_intelligence import make_investigator
from backend.leak_intelligence.fingerprints import assess_paper_fingerprints
from backend.leak_intelligence.simulator import generate_synthetic_world
from backend.schemas.canonical import canonical_sha256
from backend.schemas.models import (
    LeakSourceClass,
    LeakSubmission,
    OptionLabel,
    Paper,
    PaperStatus,
    ProtectedQuestionMetadata,
    Question,
    QuestionContent,
    QuestionOption,
)


def _make_similar_stem_bank(n: int = 100) -> list[Question]:
    qs: list[Question] = []
    for i in range(n):
        qid = f"Q{i + 1:04d}"
        tid = f"T{(i % 10) + 1:02d}"
        sid = f"S{(i % 20) + 1:02d}"
        # No (Qxxxx) identifier in stem; very similar phrasing
        stem = f"Calculate the steady-state energy of system {i + 1} under load {10 + (i % 7)}."
        opts = [
            QuestionOption(label=OptionLabel.A, text=f"{i + 1} J"),
            QuestionOption(label=OptionLabel.B, text=f"{i + 2} J"),
            QuestionOption(label=OptionLabel.C, text=f"{i + 3} J"),
            QuestionOption(label=OptionLabel.D, text=f"{i + 4} J"),
        ]
        c = QuestionContent(question_id=qid, topic_id=tid, stem=stem, options=opts)
        p = ProtectedQuestionMetadata(
            question_id=qid,
            setter_id=sid,
            correct_option=OptionLabel.A,
            difficulty=0.0,
            content_sha256=canonical_sha256(c),
        )
        qs.append(Question(content=c, protected=p))
    return qs


def test_heavily_overlapping_papers_produce_inconclusive_abstention() -> None:
    bank = _make_similar_stem_bank(100)
    # Build two papers that share the first 85 questions out of 90
    shared_qids = [q.content.question_id for q in bank[:85]]
    p1_qids = shared_qids + [q.content.question_id for q in bank[85:90]]
    p2_qids = shared_qids + [q.content.question_id for q in bank[90:95]]

    def make_paper(pid: str, qids: list[str]) -> Paper:
        t_counts = {f"T{t:02d}": 9 for t in range(1, 11)}
        s_counts: dict[str, int] = {}
        for q in bank:
            if q.content.question_id in qids:
                s_counts[q.protected.setter_id] = s_counts.get(q.protected.setter_id, 0) + 1
        return Paper(
            paper_id=pid,
            exam_id="EX-OVLP01",
            status=PaperStatus.SELECTED,
            question_ids=qids,
            topic_counts=t_counts,
            setter_counts=s_counts,
            generator_version="adv-1.0",
            generation_seed=1,
            paper_sha256=canonical_sha256(qids),
        )

    p1 = make_paper("P0001", p1_qids)
    p2 = make_paper("P0002", p2_qids)

    # Leak 25 items strictly from the shared 85 questions -> exact 2-way tie!
    sub = LeakSubmission(
        leak_id="LK-TIE",
        exam_id="EX-OVLP01",
        received_at="2026-12-10T12:00:00Z",
        items=[q.content.stem for q in bank[:25]],
    )
    inv = make_investigator()
    report = inv.investigate(sub, bank, [p1, p2], [])
    assert report.source_class == LeakSourceClass.INCONCLUSIVE
    assert report.overall_confidence < 0.5


def test_content_hash_not_claimed_as_cryptographically_authenticated() -> None:
    world = generate_synthetic_world(num_questions=180, num_centres=3, seed=7)
    p0 = world.papers[0]
    fp = assess_paper_fingerprints(
        [f"Hash: {p0.paper_sha256}"],
        f"Claiming {p0.paper_id}",
        world.papers,
        set(p0.question_ids[:20]),
    )
    assert p0.paper_id in fp.verified_paper_ids
    assert any("no Ed25519 signature" in n for n in fp.notes)


def test_m1_question_id_fingerprint_is_recognized_without_signature_claim() -> None:
    world = generate_synthetic_world(num_questions=180, num_centres=3, seed=8)
    paper = world.papers[0].model_copy(
        update={"paper_sha256": paper_sha256(world.papers[0].question_ids)}
    )
    fp = assess_paper_fingerprints(
        [f"Hash: {paper.paper_sha256}"],
        "",
        [paper],
        set(paper.question_ids[:20]),
    )

    assert paper.paper_id in fp.verified_paper_ids
    assert any("no Ed25519 signature" in note for note in fp.notes)
