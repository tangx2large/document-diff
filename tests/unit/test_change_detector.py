"""Significant-change detection: numbers, amounts, dates, operators, IDs."""

import pytest

from document_diff.core.change_detector import extract_entities
from document_diff.core.models import ChangeType
from document_diff.core.models import SignificanceCategory as C

from conftest import diff


def entities(text: str) -> list[tuple[C, str]]:
    return [(entity.category, entity.value) for entity in extract_entities(text)]


def significant(old: str, new: str, **options):
    result = diff([old], [new], **options)
    return [
        (change.category, change.type, change.old_value, change.new_value)
        for change in result.significant_changes
    ]


@pytest.mark.parametrize(
    "text, expected",
    [
        ("계약 금액은 100만 원으로 한다", [(C.MONEY, "100만 원")]),
        ("총 1억 5,000만 원", [(C.MONEY, "1억 5,000만 원")]),
        ("1,500,000원을 지급", [(C.MONEY, "1,500,000원")]),
        ("가격 ₩12,000", [(C.MONEY, "₩12,000")]),
        ("USD 1,200.50 송금", [(C.MONEY, "USD 1,200.50")]),
        ("이율 3.5%", [(C.PERCENT, "3.5%")]),
        ("2024년 3월 1일부터", [(C.DATE, "2024년 3월 1일")]),
        ("기한 2024-12-31", [(C.DATE, "2024-12-31")]),
        ("작성일 2024. 1. 5.", [(C.DATE, "2024. 1. 5.")]),
        ("무게 2.5kg", [(C.QUANTITY, "2.5kg")]),
        ("면적 84㎡", [(C.QUANTITY, "84㎡")]),
        ("기간 6개월", [(C.QUANTITY, "6개월")]),
        ("값은 42 입니다", [(C.NUMBER, "42")]),
        ("원주율 3.14159", [(C.NUMBER, "3.14159")]),
        ("연락처 010-1234-5678", [(C.PHONE, "010-1234-5678")]),
        ("대표번호 1588-0000", [(C.PHONE, "1588-0000")]),
        ("등록번호 123-45-67890", [(C.IDENTIFIER, "123-45-67890")]),
        ("x ≤ 10", [(C.COMPARISON, "≤"), (C.NUMBER, "10")]),
        ("3 × 4", [(C.NUMBER, "3"), (C.MATH_SYMBOL, "×"), (C.NUMBER, "4")]),
        (
            "5 + 7 = 12",
            [
                (C.NUMBER, "5"),
                (C.MATH_SYMBOL, "+"),
                (C.NUMBER, "7"),
                (C.MATH_SYMBOL, "="),
                (C.NUMBER, "12"),
            ],
        ),
        ("기온 -5℃", [(C.QUANTITY, "-5℃")]),
        ("10% 이상", [(C.PERCENT, "10%"), (C.COMPARISON, "이상")]),
    ],
)
def test_entity_extraction(text, expected):
    assert entities(text) == expected


@pytest.mark.parametrize(
    "text",
    [
        "서울 - 부산 구간",  # dash in prose is not subtraction
        "<별표 1> 참조",  # angle-bracket quotation is not a comparison
        "e-mail 주소",
        "이상 기후 현상",  # "이상" without a number is an ordinary word
    ],
)
def test_ambiguous_text_is_not_classified_as_an_operator(text):
    found = entities(text)
    assert all(category in (C.NUMBER,) for category, _ in found), found


def test_article_numbers_are_not_read_as_amounts():
    # "8조" alone would be 8 trillion; after 제 it is "Article 8".
    assert [(e.category, e.value) for e in extract_entities("제8조 제3항 제2호")] == [
        (C.NUMBER, "8"),
        (C.NUMBER, "3"),
        (C.NUMBER, "2"),
    ]
    assert [(e.category, e.value) for e in extract_entities("예산 8조 원, 3개 항목")] == [
        (C.MONEY, "8조 원"),
        (C.QUANTITY, "3개"),
    ]


def test_invalid_dates_fall_back_to_plain_numbers():
    found = entities("코드 2024-13-45")
    assert C.DATE not in [category for category, _ in found]


def test_contract_amount_change_is_listed():
    changes = significant("계약 금액은 100만 원으로 한다.", "계약 금액은 150만 원으로 한다.")
    assert changes == [(C.MONEY, ChangeType.MODIFIED, "100만 원", "150만 원")]


def test_percent_date_and_number_changes():
    assert significant("이자율은 연 3.5%이다", "이자율은 연 4.5%이다") == [
        (C.PERCENT, ChangeType.MODIFIED, "3.5%", "4.5%")
    ]
    assert significant("만료일은 2024-12-31이다", "만료일은 2025-12-31이다") == [
        (C.DATE, ChangeType.MODIFIED, "2024-12-31", "2025-12-31")
    ]
    assert significant("오차는 0.5 이내", "오차는 0.05 이내") == [
        (C.NUMBER, ChangeType.MODIFIED, "0.5", "0.05")
    ]


def test_comparison_operator_change():
    assert significant("x ≤ 10 이면 통과", "x < 10 이면 통과") == [
        (C.COMPARISON, ChangeType.MODIFIED, "≤", "<")
    ]
    assert significant("점수가 60점 이상인 경우", "점수가 60점 초과인 경우") == [
        (C.COMPARISON, ChangeType.MODIFIED, "이상", "초과")
    ]


def test_math_symbol_change():
    assert significant("a = 3 + 4", "a = 3 − 4") == [(C.MATH_SYMBOL, ChangeType.MODIFIED, "+", "−")]
    assert significant("넓이 = 5 × 2", "넓이 = 5 ÷ 2") == [
        (C.MATH_SYMBOL, ChangeType.MODIFIED, "×", "÷")
    ]


def test_sign_change_is_significant():
    assert significant("변화율 +5%", "변화율 -5%") == [
        (C.PERCENT, ChangeType.MODIFIED, "+5%", "-5%")
    ]


def test_superscript_change_is_not_lost():
    # NFKC would turn x² into x2; the engine must keep them apart.
    result = diff(["면적은 x² 이다"], ["면적은 x2 이다"])
    assert result.summary.modified == 1


def test_phone_and_identifier_changes():
    assert significant("문의 02-555-0100", "문의 02-555-0199") == [
        (C.PHONE, ChangeType.MODIFIED, "02-555-0100", "02-555-0199")
    ]
    assert significant("번호 123-45-67890", "번호 123-45-67891") == [
        (C.IDENTIFIER, ChangeType.MODIFIED, "123-45-67890", "123-45-67891")
    ]


def test_rewording_around_an_unchanged_amount_is_not_significant():
    assert significant("대금 100만 원을 지급한다", "대금 100만 원을 즉시 송금한다") == []


def test_spacing_inside_an_amount_is_not_a_value_change():
    assert significant("대금 100만 원", "대금 100만원") == []


def test_added_and_removed_values():
    assert significant("기한 없음", "기한은 30일로 한다") == [
        (C.QUANTITY, ChangeType.ADDED, None, "30일")
    ]
    assert significant("위약금 500만 원을 부과한다", "위약금을 부과한다") == [
        (C.MONEY, ChangeType.DELETED, "500만 원", None)
    ]


def test_different_kinds_are_not_claimed_to_replace_each_other():
    changes = significant("기준은 50% 이다", "기준은 2024-01-01 이다")
    assert changes == [
        (C.PERCENT, ChangeType.DELETED, "50%", None),
        (C.DATE, ChangeType.ADDED, None, "2024-01-01"),
    ]


def test_values_in_whole_added_paragraphs_are_listed():
    result = diff(["제1조"], ["제1조", "위약금은 300만 원으로 한다."])
    assert [(c.category, c.type, c.new_value) for c in result.significant_changes] == [
        (C.MONEY, ChangeType.ADDED, "300만 원")
    ]
    assert result.summary.significant == 1
