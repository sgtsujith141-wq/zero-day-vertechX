"""Tests for exact/fuzzy matching, R19 (20-90 items), R20 (<=10% word edits), and semantic flips."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

from backend.leak_intelligence import make_investigator
from backend.leak_intelligence.matching import MatchConfig, QuestionBankIndex
from backend.leak_intelligence.simulator import generate_synthetic_case, generate_synthetic_world
from backend.schemas.models import LeakItemMatchType, Question


def test_synthetic_question_stems_do_not_embed_question_ids() -> None:
    world = generate_synthetic_world(num_questions=450, num_centres=10, seed=10)

    assert all(
        question.content.question_id not in question.content.stem
        for question in world.bank
    )


def test_r19_investigate_20_and_90_question_leaks() -> None:
    world = generate_synthetic_world(num_questions=450, num_centres=10, seed=11)
    inv = make_investigator()

    for scenario, expected_n in (("min_20_question_leak", 20), ("max_90_question_leak", 90)):
        case = generate_synthetic_case(world, scenario, leak_id=f"LK-{expected_n}", seed=201)
        report = inv.investigate(case.submission, world.bank, world.papers, world.assignments)
        assert report.num_items == expected_n
        assert len(report.item_matches) == expected_n
        matched = sum(1 for m in report.item_matches if m.match_type == LeakItemMatchType.EXACT)
        assert matched == expected_n


def test_r20_altered_leaks_up_to_10_percent_word_edits() -> None:
    world = generate_synthetic_world(num_questions=450, num_centres=10, seed=12)
    case = generate_synthetic_case(world, "word_edits_10pct", leak_id="LK-EDIT", seed=202)
    assert 0.0 < case.ground_truth.measured_edit_fraction <= 0.10

    inv = make_investigator()
    report = inv.investigate(case.submission, world.bank, world.papers, world.assignments)
    matched = sum(
        1 for m, gt in zip(report.item_matches, case.ground_truth.true_question_ids)
        if m.match_type in (LeakItemMatchType.EXACT, LeakItemMatchType.EDITED) and m.question_id == gt
    )
    assert matched >= 27  # >= 90% of 30 edited items matched accurately


def test_r20_single_insertion_deletion_and_substitution_within_tolerance() -> None:
    world = generate_synthetic_world(num_questions=450, num_centres=10, seed=121)
    question = world.bank[0]
    options = " ".join(
        f"{option.label.value}) {option.text}" for option in question.content.options
    )
    words = f"{question.content.stem} {options}".split()
    insertion_variant = " ".join(words + ["and"])
    stopword_index = words.index("for")
    deleted = " ".join(words[:stopword_index] + words[stopword_index + 1 :])
    substituted_words = list(words)
    substituted_words[stopword_index] = "with"
    substituted = " ".join(substituted_words)

    matches = QuestionBankIndex([question]).match_items(
        [insertion_variant, deleted, substituted]
    )
    assert all(match.match_type == LeakItemMatchType.EDITED for match in matches)
    assert all(match.question_id == question.content.question_id for match in matches)
    assert all(match.estimated_word_edit_fraction is not None for match in matches)
    assert all(match.estimated_word_edit_fraction <= 0.1 for match in matches)


def test_changed_negation_and_numeric_values_flagged_and_penalized() -> None:
    world = generate_synthetic_world(num_questions=100, num_centres=3, seed=13)
    q0 = world.bank[0]
    q1 = world.bank[1]

    # Flip negation on q0 and numeric value on q1
    neg_stem = "Do not " + q0.content.stem
    num_stem = q1.content.stem + " 99999"

    index = QuestionBankIndex(world.bank)
    matches = index.match_items([neg_stem, num_stem], config=MatchConfig())
    assert "negation_changed" in matches[0].meaningful_changes
    assert "numeric_or_unit_changed" in matches[1].meaningful_changes
    assert matches[0].similarity < 1.0
    assert matches[1].similarity < 1.0


def test_generic_shared_phrase_not_matched_and_duplicates_handled() -> None:
    world = generate_synthetic_world(num_questions=200, num_centres=4, seed=14)
    index = QuestionBankIndex(world.bank)
    generic = "determine the resulting invariant quantity in general"
    q0_stem = world.bank[0].content.stem
    matches = index.match_items([generic, q0_stem, q0_stem], config=MatchConfig())
    assert matches[0].question_id is None
    assert matches[0].match_type in (LeakItemMatchType.DECOY, LeakItemMatchType.UNMATCHED)
    assert matches[1].question_id == world.bank[0].content.question_id
    assert matches[2].duplicate_of_index == 1


def test_reproducible_analysis_same_inputs_same_hash() -> None:
    world = generate_synthetic_world(num_questions=450, num_centres=10, seed=15)
    case = generate_synthetic_case(world, "partial_leak", leak_id="LK-DET", seed=205)
    inv = make_investigator()
    r1 = inv.investigate(case.submission, world.bank, world.papers, world.assignments)
    r2 = inv.investigate(case.submission, world.bank, world.papers, world.assignments)
    assert r1.evidence_sha256 == r2.evidence_sha256
    assert r1.model_dump() == r2.model_dump()


def test_index_cache_tracks_exam_scope_and_question_content() -> None:
    world = generate_synthetic_world(num_questions=100, num_centres=3, seed=16)
    investigator = make_investigator()
    original = world.bank[0]
    original_index = investigator._get_or_build_index("EX-CACHE-A", [original])

    updated_content = original.content.model_copy(
        update={"stem": original.content.stem + " Revised wording."}
    )
    updated = original.model_copy(update={"content": updated_content})
    updated_index = investigator._get_or_build_index("EX-CACHE-A", [updated])
    assert updated_index is not original_index
    assert original_index.match_items([original.content.stem])[0].match_type == LeakItemMatchType.EXACT
    assert updated_index.match_items([updated.content.stem])[0].match_type == LeakItemMatchType.EXACT

    other_exam_index = investigator._get_or_build_index("EX-CACHE-B", [updated])
    assert other_exam_index is not updated_index


def test_concurrent_index_cache_requests_keep_exam_content_isolated() -> None:
    world = generate_synthetic_world(num_questions=100, num_centres=3, seed=17)
    investigator = make_investigator()
    original = world.bank[0]
    revised = original.model_copy(
        update={
            "content": original.content.model_copy(
                update={"stem": original.content.stem + " Concurrent revision."}
            )
        }
    )
    requests = [
        ("EX-CACHE-A", original),
        ("EX-CACHE-B", revised),
    ] * 12

    def match_exact(request: tuple[str, Question]) -> bool:
        exam_id, question = request
        index = investigator._get_or_build_index(exam_id, [question])
        result = index.match_items([question.content.stem])[0]
        return result.match_type == LeakItemMatchType.EXACT

    with ThreadPoolExecutor(max_workers=8) as executor:
        assert all(executor.map(match_exact, requests))


def test_number_extraction_ignores_digits_inside_identifiers_and_missing_values_do_not_contradict() -> None:
    from backend.leak_intelligence.normalization import build_normalized_item, contradicts_bank, detect_meaningful_changes

    assert build_normalized_item("alt_63 units and x12, value 7", item_index=0).numbers == ("7",)
    assert build_normalized_item("value -4 and 10% of 5kg", item_index=0).numbers == ("-4", "10%", "5kg")
    bank = build_normalized_item("Given 63 units and a factor of 7, evaluate it", item_index=0)
    garbled = build_normalized_item("Given alt_63 units and a factor of 7, evaluate it", item_index=0)
    changed = build_normalized_item("Given 64 units and a factor of 7, evaluate it", item_index=0)
    assert detect_meaningful_changes(garbled, bank) == ("numeric_value_missing",)
    assert not contradicts_bank(detect_meaningful_changes(garbled, bank))
    assert detect_meaningful_changes(changed, bank) == ("numeric_or_unit_changed",)
    assert contradicts_bank(detect_meaningful_changes(changed, bank))


def test_dotted_values_are_fully_extracted_so_changes_inside_them_are_detected() -> None:
    from backend.leak_intelligence.normalization import build_normalized_item, contradicts_bank, detect_meaningful_changes

    bank = build_normalized_item("What is the broadcast address of host 74.160.176.112/26 in this subnet?", item_index=0)
    leak = build_normalized_item("What is the broadcast address of host 74.160.186.112/26 in this subnet?", item_index=0)
    assert contradicts_bank(detect_meaningful_changes(leak, bank))
