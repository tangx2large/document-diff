"""Detection of high-impact changes: numbers, amounts, dates, operators, IDs.

The detector extracts typed *entities* from the old and new text of each
changed unit and diffs the two entity sequences. A change is reported only
when an entity's value actually differs, so rewording around an unchanged
amount produces nothing here.

Classification is intentionally conservative. Anything that is not clearly a
date, amount, percentage, etc. falls back to the generic ``number`` category,
and ambiguous punctuation (a hyphen in prose, ``<별표 1>``) is left as ordinary
text rather than guessed at.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass
from difflib import SequenceMatcher

from document_diff.core.models import (
    ChangeType,
    DiffEntry,
    SignificanceCategory,
    SignificantChange,
    UnitKind,
)

C = SignificanceCategory


@dataclass(frozen=True, slots=True)
class Entity:
    category: SignificanceCategory
    value: str
    start: int
    end: int


_NUM = r"(?:\d{1,3}(?:,\d{3})+(?!\d)(?:\.\d+)?|\d+(?:\.\d+)?)"
_KUNIT = r"[조억만천백]"
# "엔" is left out on purpose: it prefixes too many ordinary words (엔진, 엔지니어).
_CURRENCY_WORD = r"(?:원|달러|유로|위안|USD|KRW|EUR|JPY|CNY|GBP)"
# "원" directly followed by these syllables is usually another word (원칙, 원리 ...).
_WON_NOT_WORD = r"(?!(?<=원)[칙리소자료본고점형산장])"

_DATE_PATTERNS = (
    re.compile(r"(?P<y>\d{4})\s?년\s?(?P<m>\d{1,2})\s?월(?:\s?(?P<d>\d{1,2})\s?일)?"),
    re.compile(r"(?P<y>\d{4})(?P<sep>[-/])(?P<m>\d{1,2})(?P=sep)(?P<d>\d{1,2})(?!\d)"),
    re.compile(r"(?P<y>\d{4})\.\s?(?P<m>\d{1,2})\.\s?(?P<d>\d{1,2})(?!\d)\.?"),
    re.compile(r"(?P<m>\d{1,2})\s?월\s?(?P<d>\d{1,2})\s?일"),
)
_PHONE = re.compile(
    r"(?:01[016789]-\d{3,4}-\d{4}|0\d{1,2}-\d{3,4}-\d{4}|1[5-9]\d{2}-\d{4})(?![\d-])"
)
_PHONE_INTL = re.compile(r"\+82[- ]?\d{1,2}-\d{3,4}-\d{4}(?![\d-])")
_IDENTIFIER = re.compile(
    r"(?:\d{6}-[1-8]\d{6}|\d{3}-\d{2}-\d{5}|\d{2,6}(?:-\d{2,8}){2,4})(?![\d-])"
)
_MONEY_NUMBER_FIRST = re.compile(
    rf"{_NUM}(?:\s?{_KUNIT}+)?(?:\s?\d[\d,]*\s?{_KUNIT}*)*\s?{_CURRENCY_WORD}{_WON_NOT_WORD}"
)
_MONEY_SYMBOL_FIRST = re.compile(
    rf"(?:[₩￦$＄€¥£]|KRW|USD|EUR|JPY|CNY|GBP)\s?{_NUM}(?:\s?{_KUNIT}+)*(?:\s?원{_WON_NOT_WORD})?"
)
_PERCENT = re.compile(rf"{_NUM}\s?(?:%p|%|％|퍼센트포인트|퍼센트|‰|bp(?![A-Za-z]))")
_LATIN_UNITS = (
    "km²|m²|cm²|mm²|㎢|㎡|㎠|㎟|m³|cm³|㎥|㎤|kWh|MWh|kW|MW|GW|kHz|MHz|GHz|Hz|"
    "kg|mg|㎏|㎎|km|cm|mm|㎞|㎝|㎜|mL|ml|㎖|ℓ|GB|MB|KB|TB|℃|℉|°C|°F|m|g|L"
)
_KOREAN_UNITS = (
    "개월|주일|시간|페이지|퍼센트|차례|가지|년|월|일|주|분|초|세|살|명|인|개|건|회|번|배|장|부|권|대|"
    "평|층|호|항|조|쪽|매|통|곳|종|점|위|도|톤|리터|미터|킬로미터|킬로그램|그램"
)
_QUANTITY = re.compile(rf"{_NUM}\s?(?:(?:{_LATIN_UNITS})(?![A-Za-z])|°|(?:{_KOREAN_UNITS}))")
_NUMBER = re.compile(_NUM)
_KOREAN_COMPARISON = re.compile(r"\s?(이상|이하|초과|미만)")
_COMPARISON = re.compile(r"<=|>=|!=|=<|=>|≤|≥|≠|≦|≧|<|>")
_MATH_ALWAYS = "×÷±∓√∛∑∏∫∂∆∇∞∝∈∉⊂⊃⊆⊇∪∩∧∨¬≡≅≈≒−"
_MATH_ASCII = "+-*/^="
_SIGN_CHARS = "+-−"
_SIGN_LEFT_CONTEXT = "([{=<>≤≥:,|~"
# <별표 1>, <개정 2020.1.1> ... angle brackets used as quotation, not comparison.
_ANGLE_QUOTE = re.compile(r"<[^\s<>=\d][^<>\n]{0,60}?>")
_CANDIDATE = re.compile(
    r"[0-9₩￦$＄€¥£<>≤≥≠≦≧=!+\-*/^" + re.escape(_MATH_ALWAYS) + r"]|KRW|USD|EUR|JPY|CNY|GBP"
)
_SPACE = re.compile(r"\s+")


def _valid_date(match: re.Match[str]) -> bool:
    groups = match.groupdict()
    year, month, day = groups.get("y"), groups.get("m"), groups.get("d")
    if year is not None and not 1000 <= int(year) <= 2999:
        return False
    if month is not None and not 1 <= int(month) <= 12:
        return False
    return day is None or 1 <= int(day) <= 31


def _neighbour(text: str, index: int, step: int) -> str:
    """Nearest non-space character from ``index`` going ``step``; '' if none."""
    size = len(text)
    while 0 <= index < size:
        if not text[index].isspace():
            return text[index]
        index += step
    return ""


def _is_operand_edge(text: str, index: int, step: int) -> bool:
    """True if the neighbour looks like a number, bracket or one-letter variable."""
    size = len(text)
    while 0 <= index < size and text[index].isspace():
        index += step
    if not 0 <= index < size:
        return False
    char = text[index]
    if char.isdigit() or char in "()[]":
        return True
    if char.isascii() and char.isalpha():
        beyond = index + step
        return not (0 <= beyond < size and text[beyond].isascii() and text[beyond].isalnum())
    return False


def _match_numeric(text: str, pos: int) -> tuple[SignificanceCategory, int] | None:
    """Longest-meaning match for an entity starting with a digit at ``pos``."""
    for pattern in _DATE_PATTERNS:
        match = pattern.match(text, pos)
        if match and _valid_date(match):
            return C.DATE, match.end()
    match = _PHONE.match(text, pos)
    if match:
        return C.PHONE, match.end()
    match = _IDENTIFIER.match(text, pos)
    if match:
        return C.IDENTIFIER, match.end()
    match = _MONEY_NUMBER_FIRST.match(text, pos)
    if match:
        return C.MONEY, match.end()
    match = _PERCENT.match(text, pos)
    if match:
        return C.PERCENT, match.end()
    match = _QUANTITY.match(text, pos)
    if match:
        return C.QUANTITY, match.end()
    match = _NUMBER.match(text, pos)
    if match:
        return C.NUMBER, match.end()
    return None


def extract_entities(text: str) -> list[Entity]:
    """Find significant tokens in ``text`` in order of appearance."""
    entities: list[Entity] = []
    quoted = [m.span() for m in _ANGLE_QUOTE.finditer(text)] if "<" in text else []

    def in_angle_quote(index: int) -> bool:
        return any(start == index or end - 1 == index for start, end in quoted)

    def add(category: SignificanceCategory, start: int, end: int) -> None:
        entities.append(Entity(category, text[start:end], start, end))

    def add_trailing_comparison(end: int) -> int:
        match = _KOREAN_COMPARISON.match(text, end)
        if match:
            add(C.COMPARISON, match.start(1), match.end(1))
            return match.end()
        return end

    pos = 0
    size = len(text)
    while pos < size:
        found = _CANDIDATE.search(text, pos)
        if found is None:
            break
        index = found.start()
        char = text[index]

        if char.isdigit():
            if index > 0 and (text[index - 1].isdigit() or text[index - 1] == "제"):
                # Either the tail of a digit run that an earlier pattern split, or
                # an ordinal label such as 제8조 / 제3항. Reading "8조" there as an
                # amount (8 trillion) would be wrong, so it is a plain number.
                match = _NUMBER.match(text, index)
                assert match is not None
                add(C.NUMBER, index, match.end())
                pos = match.end()
                continue
            result = _match_numeric(text, index)
            assert result is not None
            category, end = result
            add(category, index, end)
            pos = add_trailing_comparison(end) if category is not C.PHONE else end
            continue

        if char in "₩￦$＄€¥£" or char in "KUEJCG":
            match = _MONEY_SYMBOL_FIRST.match(text, index)
            if match:
                add(C.MONEY, index, match.end())
                pos = add_trailing_comparison(match.end())
            else:
                pos = index + 1
            continue

        if char == "+" and text.startswith("+82", index):
            match = _PHONE_INTL.match(text, index)
            if match:
                add(C.PHONE, index, match.end())
                pos = match.end()
                continue

        if char in _SIGN_CHARS and index + 1 < size and text[index + 1].isdigit():
            before = text[index - 1] if index > 0 else ""
            if not before or before.isspace() or before in _SIGN_LEFT_CONTEXT:
                result = _match_numeric(text, index + 1)
                assert result is not None
                category, end = result
                if category in (C.DATE, C.PHONE, C.IDENTIFIER):
                    category, end = C.NUMBER, _NUMBER.match(text, index + 1).end()  # type: ignore[union-attr]
                add(category, index, end)
                pos = add_trailing_comparison(end)
                continue

        match = _COMPARISON.match(text, index)
        if match:
            if not (char in "<>" and len(match.group()) == 1 and in_angle_quote(index)):
                add(C.COMPARISON, index, match.end())
            pos = match.end()
            continue

        if char in _MATH_ALWAYS or (
            char in _MATH_ASCII
            and (_is_operand_edge(text, index - 1, -1) and _is_operand_edge(text, index + 1, 1))
        ):
            add(C.MATH_SYMBOL, index, index + 1)
        pos = index + 1
    return entities


def _is_ordinal_label(text: str, entity: Entity) -> bool:
    """True for the number in an ordinal label such as 제8조 or 제3항."""
    return entity.category is C.NUMBER and entity.start > 0 and text[entity.start - 1] == "제"


def _canonical(value: str, unicode_nfc: bool) -> str:
    value = _SPACE.sub("", value)
    return unicodedata.normalize("NFC", value) if unicode_nfc else value


def _pair_entities(
    entry_index: int,
    old_entities: Sequence[Entity],
    new_entities: Sequence[Entity],
    unicode_nfc: bool,
) -> list[SignificantChange]:
    old_keys = [(e.category, _canonical(e.value, unicode_nfc)) for e in old_entities]
    new_keys = [(e.category, _canonical(e.value, unicode_nfc)) for e in new_entities]
    if old_keys == new_keys:
        return []
    changes: list[SignificantChange] = []

    def removed(entity: Entity) -> None:
        changes.append(
            SignificantChange(entry_index, entity.category, ChangeType.DELETED, entity.value, None)
        )

    def inserted(entity: Entity) -> None:
        changes.append(
            SignificantChange(entry_index, entity.category, ChangeType.ADDED, None, entity.value)
        )

    matcher = SequenceMatcher(None, old_keys, new_keys, autojunk=False)
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            continue
        old_run = old_entities[i1:i2]
        new_run = new_entities[j1:j2]
        common = min(len(old_run), len(new_run))
        for old_entity, new_entity in zip(old_run[:common], new_run[:common], strict=True):
            if old_entity.category is new_entity.category:
                changes.append(
                    SignificantChange(
                        entry_index,
                        old_entity.category,
                        ChangeType.MODIFIED,
                        old_entity.value,
                        new_entity.value,
                    )
                )
            else:
                # Different kinds of thing: do not claim one became the other.
                removed(old_entity)
                inserted(new_entity)
        for entity in old_run[common:]:
            removed(entity)
        for entity in new_run[common:]:
            inserted(entity)
    return changes


def detect_significant_changes(
    entries: Sequence[DiffEntry], *, unicode_nfc: bool = True
) -> list[SignificantChange]:
    """Collect significant changes across all changed entries.

    Relocated units are skipped: their content did not change.
    """
    changes: list[SignificantChange] = []
    for entry in entries:
        if entry.type is ChangeType.UNCHANGED or entry.is_moved:
            continue
        old_text = entry.old.text if entry.old is not None else ""
        new_text = entry.new.text if entry.new is not None else ""
        unit = entry.old or entry.new
        if unit is not None and unit.kind is UnitKind.EQUATION:
            changes.append(
                SignificantChange(
                    entry.index, C.EQUATION, entry.type, old_text or None, new_text or None
                )
            )
            continue
        old_entities = extract_entities(old_text)
        new_entities = extract_entities(new_text)
        if entry.old is None or entry.new is None:
            # A whole clause came or went. Its own label (제8조) says nothing more
            # than that; the values inside it (12개월, 500만 원) still do.
            old_entities = [e for e in old_entities if not _is_ordinal_label(old_text, e)]
            new_entities = [e for e in new_entities if not _is_ordinal_label(new_text, e)]
        changes.extend(_pair_entities(entry.index, old_entities, new_entities, unicode_nfc))
    return changes
