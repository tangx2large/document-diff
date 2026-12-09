"""Paragraph alignment: which unit on the left corresponds to which on the right.

Two stages keep this fast on long documents:

1. Exact matches on the normalised keys anchor the alignment
   (``difflib.SequenceMatcher`` over whole units, after trimming the common
   prefix and suffix).
2. Only inside the gaps between anchors, a dynamic programme pairs *similar*
   units so that an edited paragraph shows up as "modified" rather than as an
   unrelated deletion and insertion. Large gaps are solved inside a band
   around the diagonal, so cost grows linearly rather than quadratically.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from difflib import SequenceMatcher

from document_diff.core.cancellation import CancelToken, check

#: Minimum similarity for two different units to be shown as one modified unit.
SIMILARITY_THRESHOLD = 0.5
#: Gaps up to this many cells are solved exactly.
MAX_FULL_CELLS = 90_000
#: Cell budget for the banded solver on larger gaps.
MAX_BAND_CELLS = 300_000
MIN_BAND = 8
#: Strings no longer than this are compared with an exact ratio.
SHORT_TEXT = 32

_UP, _LEFT, _DIAG = 1, 2, 3


@dataclass(frozen=True, slots=True)
class AlignedPair:
    """Indices into the old/new unit lists; ``None`` means no counterpart."""

    old: int | None
    new: int | None
    similarity: float | None = None


class _Similarity:
    """Character-bigram Dice coefficient with cached profiles."""

    def __init__(self) -> None:
        self._profiles: dict[str, tuple[dict[str, int], int]] = {}

    def _profile(self, text: str) -> tuple[dict[str, int], int]:
        cached = self._profiles.get(text)
        if cached is None:
            counts: dict[str, int] = {}
            for i in range(len(text) - 1):
                gram = text[i : i + 2]
                counts[gram] = counts.get(gram, 0) + 1
            cached = (counts, max(len(text) - 1, 0))
            self._profiles[text] = cached
        return cached

    def ratio(self, left: str, right: str) -> float:
        if left == right:
            return 1.0
        len_left, len_right = len(left), len(right)
        if not len_left or not len_right:
            return 0.0
        # Cheap upper bound from lengths alone.
        if 2 * min(len_left, len_right) / (len_left + len_right) < SIMILARITY_THRESHOLD:
            return 0.0
        if max(len_left, len_right) <= SHORT_TEXT:
            return SequenceMatcher(None, left, right, autojunk=False).ratio()
        counts_left, total_left = self._profile(left)
        counts_right, total_right = self._profile(right)
        if len(counts_left) > len(counts_right):
            counts_left, counts_right = counts_right, counts_left
        get = counts_right.get
        shared = 0
        for gram, count in counts_left.items():
            other = get(gram)
            if other:
                shared += count if count < other else other
        return 2 * shared / (total_left + total_right)


def align(
    old_keys: Sequence[str],
    new_keys: Sequence[str],
    cancel: CancelToken | None = None,
) -> list[AlignedPair]:
    """Align two sequences of unit keys, preserving order on both sides."""
    size_old, size_new = len(old_keys), len(new_keys)
    limit = min(size_old, size_new)

    prefix = 0
    while prefix < limit and old_keys[prefix] == new_keys[prefix]:
        prefix += 1
    suffix = 0
    while suffix < limit - prefix and old_keys[-1 - suffix] == new_keys[-1 - suffix]:
        suffix += 1

    pairs = [AlignedPair(i, i, 1.0) for i in range(prefix)]
    check(cancel)

    core_old = old_keys[prefix : size_old - suffix]
    core_new = new_keys[prefix : size_new - suffix]
    if core_old or core_new:
        similarity = _Similarity()
        matcher = SequenceMatcher(None, core_old, core_new)
        for tag, i1, i2, j1, j2 in matcher.get_opcodes():
            check(cancel)
            if tag == "equal":
                pairs.extend(
                    AlignedPair(prefix + i1 + k, prefix + j1 + k, 1.0) for k in range(i2 - i1)
                )
            elif tag == "delete":
                pairs.extend(AlignedPair(prefix + i, None) for i in range(i1, i2))
            elif tag == "insert":
                pairs.extend(AlignedPair(None, prefix + j) for j in range(j1, j2))
            else:
                block = _align_block(core_old[i1:i2], core_new[j1:j2], similarity, cancel)
                for old_index, new_index, score in block:
                    pairs.append(
                        AlignedPair(
                            None if old_index is None else prefix + i1 + old_index,
                            None if new_index is None else prefix + j1 + new_index,
                            score,
                        )
                    )

    pairs.extend(
        AlignedPair(size_old - suffix + k, size_new - suffix + k, 1.0) for k in range(suffix)
    )
    return pairs


def _align_block(
    old_keys: Sequence[str],
    new_keys: Sequence[str],
    similarity: _Similarity,
    cancel: CancelToken | None,
) -> list[tuple[int | None, int | None, float | None]]:
    """Pair similar units inside one unmatched gap (order-preserving).

    Maximises the summed similarity of pairs whose similarity reaches
    :data:`SIMILARITY_THRESHOLD`. Unpaired units become deletions/insertions.
    """
    rows, cols = len(old_keys), len(new_keys)
    if rows * cols <= MAX_FULL_CELLS:
        band = max(rows, cols)
    else:
        band = max(MIN_BAND, MAX_BAND_CELLS // (2 * max(rows, cols)), cols // rows + 2)

    # Row i covers columns lo[i]..hi[i] (both inclusive, 0..cols).
    lo = [max(0, i * cols // rows - band) for i in range(rows + 1)]
    hi = [min(cols, i * cols // rows + band) for i in range(rows + 1)]
    hi[rows] = cols

    previous = [0.0] * (hi[0] - lo[0] + 1)
    first_choice = bytearray([_LEFT]) * len(previous)
    choices: list[bytearray] = [first_choice]
    ratio = similarity.ratio

    for i in range(1, rows + 1):
        if i % 64 == 0:
            check(cancel)
        row_lo, row_hi = lo[i], hi[i]
        prev_lo, prev_hi = lo[i - 1], hi[i - 1]
        current = [0.0] * (row_hi - row_lo + 1)
        choice = bytearray(row_hi - row_lo + 1)
        old_key = old_keys[i - 1]
        for j in range(row_lo, row_hi + 1):
            best = -1.0
            pick = _LEFT
            if prev_lo <= j <= prev_hi:
                best = previous[j - prev_lo]
                pick = _UP
            if j > row_lo:
                value = current[j - 1 - row_lo]
                if value > best:
                    best = value
                    pick = _LEFT
            if j >= 1 and prev_lo <= j - 1 <= prev_hi:
                score = ratio(old_key, new_keys[j - 1])
                if score >= SIMILARITY_THRESHOLD:
                    value = previous[j - 1 - prev_lo] + score
                    if value > best:
                        best = value
                        pick = _DIAG
            current[j - row_lo] = best
            choice[j - row_lo] = pick
        choices.append(choice)
        previous = current

    # Walk back from the bottom-right corner.
    reverse: list[tuple[int | None, int | None]] = []
    i, j = rows, cols
    while i > 0 or j > 0:
        if i == 0:
            pick = _LEFT
        elif j < lo[i]:
            pick = _UP
        else:
            pick = choices[i][j - lo[i]]
        if pick == _DIAG:
            reverse.append((i - 1, j - 1))
            i -= 1
            j -= 1
        elif pick == _UP:
            reverse.append((i - 1, None))
            i -= 1
        else:
            reverse.append((None, j - 1))
            j -= 1
    reverse.reverse()

    # Within each run of unpaired units, list deletions before insertions.
    ordered: list[tuple[int | None, int | None, float | None]] = []
    deletions: list[int] = []
    insertions: list[int] = []

    def flush() -> None:
        ordered.extend((index, None, None) for index in deletions)
        ordered.extend((None, index, None) for index in insertions)
        deletions.clear()
        insertions.clear()

    for old_index, new_index in reverse:
        if old_index is not None and new_index is not None:
            flush()
            ordered.append((old_index, new_index, ratio(old_keys[old_index], new_keys[new_index])))
        elif old_index is not None:
            deletions.append(old_index)
        elif new_index is not None:
            insertions.append(new_index)
    flush()
    return ordered
