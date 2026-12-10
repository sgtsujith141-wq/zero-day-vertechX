"""R03 (3,000 questions, 10 topics) and R04 (40 setters x 75)."""

import ipaddress
import math
import re
from collections import Counter

from backend.paper_engine.config import STRATA_CENTRES, TOPICS
from backend.paper_engine.question_bank import build_bank, validate_bank
from backend.schemas.canonical import canonical_sha256
from backend.schemas.models import Question


def _answer(q):
    return next(o.text for o in q.content.options if o.label == q.protected.correct_option)


def test_r03_3000_questions_10_topics(bank):
    assert len(bank) == 3000
    assert {q.content.question_id for q in bank} == {f"Q{i:04d}" for i in range(1, 3001)}
    tc = Counter(q.content.topic_id for q in bank)
    assert sorted(tc) == sorted(TOPICS) and set(tc.values()) == {300}


def test_r04_40_setters_exactly_75(bank):
    sc = Counter(q.protected.setter_id for q in bank)
    assert len(sc) == 40 and set(sc.values()) == {75}
    assert set(sc) == {f"S{i:02d}" for i in range(1, 41)}


def test_bank_independent_validation_and_schema(bank):
    assert validate_bank(bank) == []
    for q in bank[::97]:
        assert Question.model_validate(q.model_dump(mode="json")) == q
        assert canonical_sha256(q.content) == q.protected.content_sha256


def test_unique_stems_distinct_options_difficulty(bank):
    assert len({q.content.stem for q in bank}) == 3000
    assert all(len({o.text for o in q.content.options}) == 4 for q in bank)
    b = [q.protected.difficulty for q in bank]
    assert all(-4 <= x <= 4 for x in b)
    # each topic: nine strata, each 33-34 questions within +/-0.1 of its centre
    for t in TOPICS:
        bt = [q.protected.difficulty for q in bank if q.content.topic_id == t]
        per = Counter(min(range(9), key=lambda s: abs(x - STRATA_CENTRES[s])) for x in bt)
        assert sorted(per.values()) == [33] * 6 + [34] * 3


def test_reproducible():
    assert [q.model_dump() for q in build_bank(5)[:50]] == [q.model_dump() for q in build_bank(5)[:50]]


def test_template_answers_recomputed(bank):
    """Independently recompute answers for several computational templates."""
    checked = Counter()
    for q in bank:
        s, a = q.content.stem, _answer(q)
        if m := re.fullmatch(r"(?:In Python 3, what does the expression|In Python, what does|What is the value of the Python 3 expression) `([-\d +*/%&|^<>()]+)` (?:evaluate to)?\??", s):
            assert str(eval(m.group(1))) == a, s  # noqa: S307 (digits/operators only)
            checked["python"] += 1
        elif m := re.fullmatch(r"What is (\d+)\^(\d+) mod (\d+)\?", s):
            assert pow(*map(int, m.groups())) == int(a)
            checked["modpow"] += 1
        elif m := re.fullmatch(r"How many usable host addresses does an IPv4 /(\d+) subnet provide\?", s):
            assert 2 ** (32 - int(m.group(1))) - 2 == int(a)
            checked["hosts"] += 1
        elif m := re.fullmatch(r"What is the (network|broadcast) address of the subnet containing host ([\d.]+)/(\d+)\?", s):
            net = ipaddress.IPv4Network(f"{m.group(2)}/{m.group(3)}", strict=False)
            assert str(net.network_address if m.group(1) == "network" else net.broadcast_address) == a
            checked["subnet"] += 1
        elif m := re.fullmatch(r"In how many ways can a committee of (\d+) be chosen from (\d+) people\?", s):
            assert math.comb(int(m.group(2)), int(m.group(1))) == int(a)
            checked["comb"] += 1
        elif m := re.fullmatch(r"How many edges does the complete graph K_(\d+) have\?", s):
            n = int(m.group(1))
            assert n * (n - 1) // 2 == int(a)
            checked["kn"] += 1
    assert sum(checked.values()) >= 100, checked
