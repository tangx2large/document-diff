"""Diff accuracy against hand-defined expected answers."""

import unicodedata

import pytest

from document_diff.core.aligner import AlignedPair, align
from document_diff.core.cancellation import CancelToken, OperationCancelled
from document_diff.core.diff_engine import build_units, compare_documents
from document_diff.core.models import (
    ChangeType,
    CompareOptions,
    Document,
    DocumentFormat,
    DocumentMetadata,
    Equation,
    Granularity,
    Table,
    TableCell,
    UnitKind,
)

from conftest import changed, diff, kinds, make_document

BASE = [
    "제1조 본 계약은 용역의 범위를 정한다.",
    "제2조 계약 기간은 6개월로 한다.",
    "제3조 대금은 납품 후 30일 이내에 지급한다.",
    "제4조 분쟁은 협의하여 해결한다.",
]


def test_identical_documents_have_no_changes():
    result = diff(BASE, list(BASE))
    assert kinds(result) == ["unchanged"] * 4
    assert not result.summary.has_changes
    assert result.summary.unchanged == 4
    assert result.significant_changes == []


def test_two_empty_documents():
    result = diff([], [])
    assert result.entries == []
    assert not result.summary.has_changes


def test_empty_against_content_is_all_added():
    result = diff([], BASE)
    assert kinds(result) == ["added"] * 4
    assert result.summary.added == 4
    result = diff(BASE, [])
    assert kinds(result) == ["deleted"] * 4


def test_word_added():
    result = diff(["을은 결과를 통지한다."], ["을은 결과를 서면으로 통지한다."])
    (entry,) = result.entries
    assert entry.type is ChangeType.MODIFIED
    assert changed(entry.old_segments) == []
    assert changed(entry.new_segments) == ["서면으로 "]


def test_word_deleted():
    result = diff(["을은 결과를 즉시 통지한다."], ["을은 결과를 통지한다."])
    (entry,) = result.entries
    assert changed(entry.old_segments) == ["즉시 "]
    assert changed(entry.new_segments) == []


def test_sentence_modified_in_place():
    old = ["첫 문장은 그대로다. 둘째 문장은 바뀐다. 셋째 문장도 그대로다."]
    new = ["첫 문장은 그대로다. 둘째 문장은 수정되었다. 셋째 문장도 그대로다."]
    result = diff(old, new, granularity=Granularity.SENTENCE)
    (entry,) = result.entries
    assert changed(entry.old_segments) == ["둘째 문장은 바뀐다. "]
    assert changed(entry.new_segments) == ["둘째 문장은 수정되었다. "]


def test_segments_always_reassemble_the_original_text():
    old = ["The  quick brown fox, 3.5kg — 그리고 여우."]
    new = ["The quick red fox, 4.5kg — 그리고 늑대!"]
    for granularity in Granularity:
        (entry,) = diff(old, new, granularity=granularity).entries
        assert "".join(s.text for s in entry.old_segments) == old[0]
        assert "".join(s.text for s in entry.new_segments) == new[0]


def test_character_granularity_marks_only_the_digit():
    result = diff(["합계 1000원"], ["합계 1500원"], granularity=Granularity.CHARACTER)
    (entry,) = result.entries
    assert changed(entry.old_segments) == ["0"]
    assert changed(entry.new_segments) == ["5"]


def test_paragraph_granularity_marks_everything():
    (entry,) = diff(["가 나 다"], ["가 라 다"], granularity=Granularity.PARAGRAPH).entries
    assert changed(entry.old_segments) == ["가 나 다"]


def test_inserted_and_removed_paragraphs():
    new = [BASE[0], "제1조의2 새로 추가된 조항이다.", BASE[1], BASE[3]]
    result = diff(BASE, new)
    assert kinds(result) == ["unchanged", "added", "unchanged", "deleted", "unchanged"]
    assert result.summary.added == 1
    assert result.summary.deleted == 1


def test_modified_paragraph_is_paired_not_split():
    new = list(BASE)
    new[2] = "제3조 대금은 납품 후 45일 이내에 지급한다."
    result = diff(BASE, new)
    assert kinds(result) == ["unchanged", "unchanged", "modified", "unchanged"]
    entry = result.entries[2]
    assert changed(entry.old_segments) == ["30"]
    assert changed(entry.new_segments) == ["45"]
    assert entry.similarity is not None and entry.similarity > 0.8


def test_unrelated_paragraphs_are_not_forced_into_a_pair():
    result = diff(["오늘 날씨가 매우 맑습니다."], ["The contract ends in December."])
    assert sorted(kinds(result)) == ["added", "deleted"]


def test_reordered_paragraphs_are_reported_as_moves():
    new = [BASE[0], BASE[2], BASE[1], BASE[3]]
    result = diff(BASE, new)
    assert result.summary.moved == 1
    assert result.summary.added == 0 and result.summary.deleted == 0
    moved = [entry for entry in result.entries if entry.is_moved]
    assert len(moved) == 2
    assert {entry.type for entry in moved} == {ChangeType.ADDED, ChangeType.DELETED}
    assert moved[0].move_id == moved[1].move_id
    assert (moved[0].old or moved[0].new).text == (moved[1].old or moved[1].new).text
    # A move is not a content change, so nothing "significant" is reported.
    assert result.significant_changes == []


def test_move_detection_can_be_turned_off():
    new = [BASE[0], BASE[2], BASE[1], BASE[3]]
    result = diff(BASE, new, detect_moves=False)
    assert result.summary.moved == 0
    assert result.summary.added == 1 and result.summary.deleted == 1


def test_duplicate_paragraphs_align_one_to_one():
    old = ["반복", "반복", "고유 A", "반복"]
    new = ["반복", "고유 A", "반복", "반복"]
    result = diff(old, new)
    # Three "반복" and one "고유 A" exist on both sides; nothing is modified.
    assert result.summary.modified == 0
    texts_old = [e.old.text for e in result.entries if e.old]
    texts_new = [e.new.text for e in result.entries if e.new]
    assert texts_old == old and texts_new == new
    # Ambiguous duplicates must not be guessed to be moves.
    assert result.summary.moved == 0


def test_removing_one_of_several_duplicates():
    result = diff(["가", "같은 줄", "같은 줄", "같은 줄", "나"], ["가", "같은 줄", "같은 줄", "나"])
    assert result.summary.deleted == 1
    assert result.summary.unchanged == 4


def test_whitespace_differences_are_ignored_on_request():
    old = ["계약 금액은  100만 원 이다."]
    new = ["계약금액은 100만원이다."]
    assert kinds(diff(old, new)) == ["modified"]
    assert kinds(diff(old, new, ignore_whitespace=True)) == ["unchanged"]


def test_ignoring_whitespace_never_joins_digits_or_latin_words():
    assert kinds(diff(["값 3 4"], ["값 34"], ignore_whitespace=True)) == ["modified"]
    assert kinds(diff(["to day"], ["today"], ignore_whitespace=True)) == ["modified"]


def test_ignore_whitespace_highlights_only_the_real_change():
    result = diff(["계약 금액은 100만 원"], ["계약금액은 150만 원"], ignore_whitespace=True)
    (entry,) = result.entries
    assert changed(entry.old_segments) == ["100"]
    assert changed(entry.new_segments) == ["150"]


def test_line_break_differences_inside_a_paragraph():
    old = ["첫 줄에서 시작하여\n둘째 줄로 이어진다."]
    new = ["첫 줄에서 시작하여 둘째 줄로 이어진다."]
    assert diff(old, new).summary.has_changes
    assert kinds(diff(old, new, ignore_line_breaks=True)) == ["unchanged"]


FLOW_TEXT = (
    "제1조 (목적)",
    "이 계약은 용역의 범위를 정한다. 대금은 100만 원으로 한다.",
    "1. 갑은 자료를 제공한다.",
    "2. 을은 결과물을 납품한다.",
)


def test_ignoring_line_breaks_compares_sentences_wherever_lines_and_paragraphs_break():
    as_paragraphs = list(FLOW_TEXT)
    hard_wrapped = [
        "제1조 (목적)\n이 계약은 용역의\n범위를 정한다. 대금은\n100만 원으로 한다.\n"
        "1. 갑은 자료를\n제공한다.\n2. 을은 결과물을 납품한다."
    ]
    one_line_each = [
        "제1조 (목적)",
        "이 계약은 용역의 범위를 정한다.",
        "대금은 100만 원으로 한다.",
        "1. 갑은 자료를 제공한다.",
        "2. 을은 결과물을 납품한다.",
    ]
    for other in (hard_wrapped, one_line_each):
        result = diff(as_paragraphs, other, ignore_line_breaks=True)
        assert not result.summary.has_changes, kinds(result)
        assert "flow_comparison" in {notice.code for notice in result.engine_notices}
    assert diff(as_paragraphs, hard_wrapped).summary.has_changes


def test_flow_units_are_sentences_and_list_markers_stay_attached():
    units = build_units(make_document(list(FLOW_TEXT)), CompareOptions(ignore_line_breaks=True))
    assert [unit.text for unit in units] == [
        "제1조 (목적)\n이 계약은 용역의 범위를 정한다.",
        "대금은 100만 원으로 한다.",
        "1. 갑은 자료를 제공한다.",
        "2. 을은 결과물을 납품한다.",
    ]
    assert [unit.location.paragraph for unit in units] == [1, 2, 3, 4]


def test_flow_rows_keep_the_location_of_their_own_paragraph_or_line():
    result = diff(list(FLOW_TEXT), list(FLOW_TEXT), ignore_line_breaks=True)
    assert [entry.old.location.paragraph for entry in result.entries] == [1, 2, 2, 3, 4]

    wrapped = (
        "제1조 (목적)\n이 계약은 용역의\n범위를 정한다. 대금은\n100만 원으로 한다.\n"
        "1. 갑은 자료를\n제공한다.\n2. 을은 결과물을 납품한다."
    )
    units = build_units(make_document([wrapped]), CompareOptions(ignore_line_breaks=True))
    assert [unit.location.line for unit in units] == [1, 3, 5, 7]
    assert units[0].location_at(len("제1조 (목적)\n")).line == 2


def test_flow_change_is_reported_on_its_own_sentence_only():
    revised = [
        FLOW_TEXT[0],
        "이 계약은 용역의\n범위를 정한다. 대금은 150만 원으로 한다.",
        *FLOW_TEXT[2:],
    ]
    result = diff(list(FLOW_TEXT), revised, ignore_line_breaks=True)
    assert result.summary.modified == 1 and result.summary.added == result.summary.deleted == 0
    (entry,) = [e for e in result.entries if e.display_kind == "modified"]
    assert changed(entry.old_segments) == ["100"]
    assert changed(entry.new_segments) == ["150"]
    assert [(c.old_value, c.new_value) for c in result.significant_changes] == [
        ("100만 원", "150만 원")
    ]


def test_unchanged_flow_rows_split_where_both_sides_break_the_line():
    result = diff(list(FLOW_TEXT), list(FLOW_TEXT), ignore_line_breaks=True)
    assert [entry.old.text for entry in result.entries][:2] == [
        "제1조 (목적)",
        "이 계약은 용역의 범위를 정한다.",
    ]
    assert result.summary.unchanged == 5
    assert [entry.index for entry in result.entries] == list(range(5))


def test_flow_text_without_punctuation_falls_back_to_lines():
    names = [f"항목 {number} 이름" for number in range(600)]
    old = ["\n".join(names)]
    new = ["\n".join([*names[:300], "새 항목", *names[300:]])]
    result = diff(old, new, ignore_line_breaks=True)
    assert (result.summary.added, result.summary.deleted, result.summary.modified) == (1, 0, 0)


def test_decimal_points_and_abbreviated_numbers_do_not_end_a_flow_sentence():
    units = build_units(
        make_document(["원주율은 3.14이다. 버전 v1.2를 쓴다"]),
        CompareOptions(ignore_line_breaks=True),
    )
    assert [unit.text for unit in units] == ["원주율은 3.14이다.", "버전 v1.2를 쓴다"]


def test_blank_lines_matter_only_in_exact_mode():
    old = ["가", "", "나"]
    new = ["가", "나"]
    assert kinds(diff(old, new)) == ["unchanged", "deleted", "unchanged"]
    assert kinds(diff(old, new, ignore_whitespace=True)) == ["unchanged", "unchanged"]


def test_case_differences():
    assert kinds(diff(["Hello World"], ["hello world"])) == ["modified"]
    assert kinds(diff(["Hello World"], ["hello world"], ignore_case=True)) == ["unchanged"]


def test_unicode_normalisation_option():
    composed = "한글 정규화 테스트"
    decomposed = unicodedata.normalize("NFD", composed)
    assert kinds(diff([composed], [decomposed])) == ["unchanged"]
    exact = compare_documents(
        make_document([composed]), make_document([decomposed]), CompareOptions.exact()
    )
    # Code point by code point the two share nothing, so they are not even paired.
    assert exact.summary.has_changes
    assert "unchanged" not in kinds(exact)


def test_highlight_maps_back_onto_decomposed_original():
    old = unicodedata.normalize("NFD", "가격은 천 원")
    new = "가격은 만 원"
    (entry,) = diff([old], [new]).entries
    assert changed(entry.old_segments) == [unicodedata.normalize("NFD", "천")]
    assert "".join(s.text for s in entry.old_segments) == old


def test_tables_and_equations_become_units():
    document = Document(
        metadata=DocumentMetadata(file_name="t.docx", format=DocumentFormat.DOCX),
        blocks=[
            Table(
                [[TableCell("항목"), TableCell("금액")], [TableCell("개발"), TableCell("100\n원")]]
            ),
            Equation("x^2 + y^2 = z^2", "hwp-script"),
        ],
    )
    units = build_units(document, CompareOptions())
    assert [unit.kind for unit in units] == [
        UnitKind.TABLE_ROW,
        UnitKind.TABLE_ROW,
        UnitKind.EQUATION,
    ]
    assert units[1].text == "개발\t100 원"
    assert units[1].location.row == 2
    result = compare_documents(document, document)
    assert {notice.code for notice in result.engine_notices} == {
        "tables_compared_as_rows",
        "equations_compared_as_text",
    }


def test_cancellation_stops_the_comparison():
    token = CancelToken()
    token.cancel()
    with pytest.raises(OperationCancelled):
        compare_documents(make_document(BASE), make_document(BASE), cancel=token)


def test_progress_is_reported_in_order():
    stages: list[str] = []
    compare_documents(
        make_document(BASE),
        make_document(BASE[:2]),
        progress=lambda stage, _fraction: stages.append(stage),
    )
    seen = list(dict.fromkeys(stages))
    assert seen == ["normalize", "align", "inline", "detect"]


def test_align_preserves_order_and_covers_every_unit():
    old = ["a" * 40, "b" * 40, "c" * 40 + "x", "d" * 40]
    new = ["z" * 40, "a" * 40, "c" * 40 + "y", "d" * 40, "e" * 40]
    pairs = align(old, new)
    assert [p.old for p in pairs if p.old is not None] == list(range(len(old)))
    assert [p.new for p in pairs if p.new is not None] == list(range(len(new)))
    assert AlignedPair(2, 2, pairs[[p.old for p in pairs].index(2)].similarity) in pairs


def test_banded_alignment_pairs_edits_in_a_large_gap():
    # Every paragraph is edited, so there are no exact anchors at all and the
    # gap (400 x 400) is too large for the full table.
    old = [
        f"문단 {i:04d} 은 고유한 내용 {i * 7919} 을 담고 있는 충분히 긴 문장이다."
        for i in range(400)
    ]
    new = [text.replace("충분히 긴", "꽤 길고 수정된") for text in old]
    pairs = align(old, new)
    assert all(p.old == p.new for p in pairs)
    assert len(pairs) == 400
