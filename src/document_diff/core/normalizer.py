"""Text normalisation that keeps a map back to the original string.

The engine compares *normalised* text but always displays *original* text, so
every normalised character remembers the original span it came from.

Design rules:

* Only NFC is applied. NFKC would erase meaningful differences such as
  ``x²`` vs ``x2`` or full-width vs ASCII digits.
* Digits, signs and symbols are never dropped or rewritten.
* Whitespace is only ignored when the caller asks for it, and even then a gap
  between two ASCII letters/digits is kept so ``3 4`` never equals ``34``.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable, Iterator
from dataclasses import dataclass

LINE_BREAK_CHARS = "\r\n\x0b\x0c\x85\u2028\u2029"
_LB = re.escape(LINE_BREAK_CHARS)

_LINE_SPLIT = re.compile(rf"\r\n|[{_LB}]")
_HAS_LINE_BREAK = re.compile(rf"[{_LB}]")
# Horizontal whitespace, then one or more (line break + horizontal whitespace).
_LINE_BREAK_RUN = re.compile(rf"[^\S{_LB}]*(?:[{_LB}][^\S{_LB}]*)+")
# Zero-width space and BOM are invisible separators; treat them as whitespace.
_WHITESPACE_RUN = re.compile(r"[\s\u200b\ufeff]+")

_HANGUL = "\uac00-\ud7a3\u1100-\u11ff\u3130-\u318f\ua960-\ua97f\ud7b0-\ud7ff"
_LATIN = "A-Za-zÀ-ÖØ-öø-ɏ"
_TOKEN = re.compile(
    rf"\d+(?:[.,]\d+)*"  # numbers keep their separators: 1,000,000 / 3.14
    rf"|[{_LATIN}]+(?:['’][{_LATIN}]+)*"  # latin words, with apostrophes
    rf"|[{_HANGUL}]+"  # hangul runs
    rf"|[\s\u200b\ufeff]+"  # whitespace
    rf"|.",  # any other single character (punctuation, symbols, CJK)
    re.DOTALL,
)

_SENTENCE_END = ".!?。！？"
_SENTENCE_CLOSERS = "\"'”’)]』」》〉"


@dataclass(frozen=True, slots=True)
class NormalizedText:
    """Normalised text plus, per character, the original span it stands for.

    ``starts``/``ends`` are ``None`` when the mapping is the identity.
    """

    text: str
    original_length: int
    starts: list[int] | None = None
    ends: list[int] | None = None

    def to_original(self, start: int, end: int) -> tuple[int, int]:
        """Map a non-empty normalised range to the original range covering it."""
        if self.starts is None or self.ends is None:
            return start, end
        if start >= end:
            pos = self.starts[start] if start < len(self.starts) else self.original_length
            return pos, pos
        return self.starts[start], self.ends[end - 1]


class _Mapped:
    """Mutable text with an index map, rewritten step by step."""

    __slots__ = ("ends", "starts", "text")

    def __init__(self, text: str) -> None:
        self.text = text
        self.starts: list[int] | None = None
        self.ends: list[int] | None = None

    def apply(self, pieces: Iterable[tuple[str | None, int, int]]) -> None:
        """Rebuild the text from ``(replacement, start, end)`` pieces.

        ``replacement=None`` copies ``text[start:end]`` unchanged. Source ranges
        not covered by any piece are deleted.
        """
        text, starts, ends = self.text, self.starts, self.ends
        out: list[str] = []
        new_starts: list[int] = []
        new_ends: list[int] = []
        for replacement, start, end in pieces:
            if end <= start:
                continue
            if replacement is None:
                out.append(text[start:end])
                if starts is None or ends is None:
                    new_starts.extend(range(start, end))
                    new_ends.extend(range(start + 1, end + 1))
                else:
                    new_starts.extend(starts[start:end])
                    new_ends.extend(ends[start:end])
                continue
            if not replacement:
                continue
            origin_start = start if starts is None else starts[start]
            origin_end = end if ends is None else ends[end - 1]
            out.append(replacement)
            new_starts.extend([origin_start] * len(replacement))
            new_ends.extend([origin_end] * len(replacement))
        self.text = "".join(out)
        self.starts = new_starts
        self.ends = new_ends


def _nfc_pieces(text: str) -> Iterator[tuple[str | None, int, int]]:
    """Split ``text`` into chunks that normalise independently.

    A chunk ends where appending the next character no longer interacts with
    it, i.e. ``NFC(chunk + c) == NFC(chunk) + NFC(c)``. That keeps conjoining
    jamo (``ᄒ``+``ᅡ``+``ᆫ``) and base+combining-mark sequences together.
    """
    nfc = unicodedata.normalize
    size = len(text)
    if size == 0:
        return
    start = 0
    chunk = text[0]
    chunk_nfc = nfc("NFC", chunk)
    for index in range(1, size):
        char = text[index]
        if char < "̀":
            boundary = True
            char_nfc = char
            joined = ""
        else:
            char_nfc = nfc("NFC", char)
            joined = nfc("NFC", chunk + char)
            boundary = joined == chunk_nfc + char_nfc
        if boundary:
            yield (None if chunk_nfc == chunk else chunk_nfc), start, index
            start, chunk, chunk_nfc = index, char, char_nfc
        else:
            chunk += char
            chunk_nfc = joined
    yield (None if chunk_nfc == chunk else chunk_nfc), start, size


def _line_break_pieces(text: str) -> Iterator[tuple[str | None, int, int]]:
    """Turn each run containing a line break into one space (none at the edges)."""
    pos = 0
    size = len(text)
    for match in _LINE_BREAK_RUN.finditer(text):
        start, end = match.span()
        if start > pos:
            yield None, pos, start
        if start > 0 and end < size:
            yield " ", start, end
        pos = end
    if pos < size:
        yield None, pos, size


def normalize(
    text: str,
    *,
    unicode_nfc: bool = True,
    ignore_line_breaks: bool = False,
    ignore_case: bool = False,
) -> NormalizedText:
    """Normalise ``text`` for comparison, keeping the map to the original."""
    mapped = _Mapped(text)
    if unicode_nfc and not unicodedata.is_normalized("NFC", text):
        mapped.apply(_nfc_pieces(text))
    if ignore_line_breaks and _HAS_LINE_BREAK.search(mapped.text):
        mapped.apply(_line_break_pieces(mapped.text))
    if ignore_case:
        folded = mapped.text.casefold()
        if folded != mapped.text:
            if len(folded) == len(mapped.text):
                # casefold never shrinks text, so equal length means 1:1.
                mapped.text = folded
            else:
                current = mapped.text
                mapped.apply((char.casefold(), i, i + 1) for i, char in enumerate(current))
    return NormalizedText(mapped.text, len(text), mapped.starts, mapped.ends)


def split_lines(text: str) -> list[str]:
    """Split on every kind of line break (``\\r\\n`` counts once)."""
    return _LINE_SPLIT.split(text)


def is_blank(text: str) -> bool:
    return _WHITESPACE_RUN.fullmatch(text) is not None or not text


def _is_ascii_alnum(char: str) -> bool:
    return char.isascii() and char.isalnum()


def _keeps_gap(text: str, match: re.Match[str]) -> bool:
    """True if this whitespace run separates two ASCII letters/digits.

    A run made only of zero-width characters is invisible and never a gap.
    """
    start, end = match.span()
    if start == 0 or end == len(text):
        return False
    if not (_is_ascii_alnum(text[start - 1]) and _is_ascii_alnum(text[end])):
        return False
    return any(char not in "\u200b\ufeff" for char in match.group())


def whitespace_key(text: str) -> str:
    """Comparison key that ignores whitespace differences.

    All whitespace is removed, except that a run sitting between two ASCII
    letters/digits becomes a single space. Korean spacing differences vanish;
    ``a b`` vs ``ab`` and ``3 4`` vs ``34`` stay different.
    """
    if not _WHITESPACE_RUN.search(text):
        return text
    return _WHITESPACE_RUN.sub(lambda match: " " if _keeps_gap(text, match) else "", text)


def whitespace_key_with_map(text: str) -> tuple[str, list[int]]:
    """Like :func:`whitespace_key`, also returning each key char's index in ``text``."""
    out: list[str] = []
    index_map: list[int] = []
    pos = 0
    size = len(text)
    for match in _WHITESPACE_RUN.finditer(text):
        start, end = match.span()
        if start > pos:
            out.append(text[pos:start])
            index_map.extend(range(pos, start))
        if _keeps_gap(text, match):
            out.append(" ")
            index_map.append(start)
        pos = end
    if pos < size:
        out.append(text[pos:])
        index_map.extend(range(pos, size))
    return "".join(out), index_map


def tokenize(text: str) -> list[tuple[int, int, bool]]:
    """Split into word-level tokens as ``(start, end, is_whitespace)``.

    Numbers stay whole (``1,500,000``, ``3.14``); Hangul and Latin runs are
    words; everything else is one token per character. Tokens tile the text.
    """
    tokens: list[tuple[int, int, bool]] = []
    for match in _TOKEN.finditer(text):
        start, end = match.span()
        first = text[start]
        tokens.append((start, end, first.isspace() or first in "\u200b\ufeff"))
    return tokens


_CJK_SENTENCE_END = "。！？"


def _is_list_label(text: str, start: int, end: int) -> bool:
    """True for a short marker such as ``1`` / ``가`` / ``a`` before its period."""
    label = text[start:end].strip()
    return 0 < len(label) <= 3 and label.isalnum()


def split_flow(text: str) -> list[tuple[int, int]]:
    """Split running text into sentence-sized chunks, ignoring line breaks.

    Unlike :func:`split_sentences`, a line break is ordinary whitespace here,
    so the result depends only on the words and punctuation, never on where a
    particular file format happened to wrap or end a paragraph. Two documents
    with the same content therefore split identically. List markers such as
    ``1.`` stay attached to the text that follows them.
    """
    spans: list[tuple[int, int]] = []
    size = len(text)
    start = 0
    index = 0
    while index < size:
        char = text[index]
        if char not in _SENTENCE_END:
            index += 1
            continue
        end = index + 1
        while end < size and text[end] in _SENTENCE_END:
            end += 1
        while end < size and text[end] in _SENTENCE_CLOSERS:
            end += 1
        followed_by_space = end >= size or text[end].isspace()
        if (followed_by_space or char in _CJK_SENTENCE_END) and not _is_list_label(
            text, start, index
        ):
            while end < size and text[end].isspace():
                end += 1
            spans.append((start, end))
            start = end
        index = end
    if start < size:
        spans.append((start, size))
    return spans


def line_break_runs(text: str) -> list[tuple[int, int]]:
    """Spans of each whitespace run that contains at least one line break."""
    return [match.span() for match in _LINE_BREAK_RUN.finditer(text)]


def split_sentences(text: str) -> list[tuple[int, int]]:
    """Split into sentence spans that tile the text (trailing space included).

    A sentence ends at ``. ! ?`` (or CJK equivalents), optionally followed by
    closing quotes/brackets, when whitespace or the end of text follows; or at
    a line break. ``3.14`` and ``v1.2`` therefore do not split.
    """
    spans: list[tuple[int, int]] = []
    size = len(text)
    start = 0
    index = 0
    while index < size:
        char = text[index]
        boundary = False
        if char in LINE_BREAK_CHARS:
            index += 1
            boundary = True
        elif char in _SENTENCE_END:
            index += 1
            while index < size and text[index] in _SENTENCE_END:
                index += 1
            while index < size and text[index] in _SENTENCE_CLOSERS:
                index += 1
            boundary = index >= size or text[index].isspace()
        else:
            index += 1
        if boundary:
            while index < size and text[index].isspace():
                index += 1
            spans.append((start, index))
            start = index
    if start < size:
        spans.append((start, size))
    return spans
