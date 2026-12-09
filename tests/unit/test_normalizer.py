import unicodedata

import pytest

from document_diff.core.normalizer import (
    normalize,
    split_lines,
    split_sentences,
    tokenize,
    whitespace_key,
    whitespace_key_with_map,
)


def test_plain_text_is_untouched_with_identity_map():
    result = normalize("계약 금액 100만 원")
    assert result.text == "계약 금액 100만 원"
    assert result.starts is None
    assert result.to_original(3, 5) == (3, 5)


def test_decomposed_hangul_equals_precomposed():
    composed = "한글 문서"
    decomposed = unicodedata.normalize("NFD", composed)
    assert decomposed != composed
    assert normalize(decomposed).text == composed
    # Without NFC the two stay different: "compare exactly" must see it.
    assert normalize(decomposed, unicode_nfc=False).text == decomposed


def test_nfc_map_points_back_to_whole_jamo_cluster():
    decomposed = unicodedata.normalize("NFD", "가나다")  # 6 code points
    result = normalize(decomposed)
    assert result.text == "가나다"
    assert result.to_original(1, 2) == (2, 4)  # "나" came from two jamo
    assert result.to_original(0, 3) == (0, 6)


def test_combining_accent_composes_and_maps():
    result = normalize("café ok")
    assert result.text == "café ok"
    assert result.to_original(3, 4) == (3, 5)
    assert result.to_original(5, 7) == (6, 8)


@pytest.mark.parametrize(
    "left, right",
    [("x²", "x2"), ("１２３", "123"), ("㎡", "m2"), ("①", "1"), ("−5", "-5"), ("≤", "<=")],
)
def test_compatibility_characters_are_never_merged(left, right):
    assert normalize(left).text != normalize(right).text


def test_line_breaks_become_single_spaces():
    result = normalize("첫 줄 \r\n  둘째 줄\n\n셋째", ignore_line_breaks=True)
    assert result.text == "첫 줄 둘째 줄 셋째"
    # The inserted space maps back to the whole whitespace/line-break run.
    space = result.text.index("둘") - 1
    assert result.to_original(space, space + 1) == (3, 8)


def test_edge_line_breaks_are_dropped():
    assert normalize("\n본문\n", ignore_line_breaks=True).text == "본문"


def test_case_folding_keeps_positions():
    result = normalize("Hello WORLD", ignore_case=True)
    assert result.text == "hello world"
    folded = normalize("Straße", ignore_case=True)
    assert folded.text == "strasse"
    assert folded.to_original(4, 6) == (4, 5)  # "ss" came from "ß"


def test_whitespace_key_removes_korean_spacing_only():
    assert whitespace_key("계약 금액은  100 만 원") == whitespace_key("계약금액은 100만원")
    assert whitespace_key("a b") != whitespace_key("ab")
    assert whitespace_key("3 4") != whitespace_key("34")
    assert whitespace_key("  앞뒤 공백\t") == "앞뒤공백"
    assert whitespace_key("a\u200bb") == "ab"  # zero-width space is not a real gap


def test_whitespace_key_map_is_consistent():
    text = " 가 나 a  b 다"
    key, index_map = whitespace_key_with_map(text)
    assert key == whitespace_key(text) == "가나a b다"
    assert len(index_map) == len(key)
    assert [text[i] for i in index_map] == ["가", "나", "a", " ", "b", "다"]


def test_tokenize_keeps_numbers_whole_and_tiles_the_text():
    text = "금액은 1,500,000원(3.14%)입니다"
    tokens = tokenize(text)
    pieces = [text[start:end] for start, end, _ in tokens]
    assert "".join(pieces) == text
    assert "1,500,000" in pieces
    assert "3.14" in pieces
    assert "금액은" in pieces


def test_split_sentences_respects_decimals():
    text = "원주율은 3.14이다. 다음 문장! 끝"
    spans = split_sentences(text)
    assert [text[s:e] for s, e in spans] == ["원주율은 3.14이다. ", "다음 문장! ", "끝"]


def test_split_lines_handles_all_line_breaks():
    assert split_lines("a\r\nb\nc\rd\u2028e") == ["a", "b", "c", "d", "e"]
