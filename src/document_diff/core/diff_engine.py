"""Hierarchical document comparison.

Pipeline::

    Document ──build_units──▶ units ──normalise──▶ keys
        keys ──align──▶ pairs ──inline diff (modified pairs only)──▶ DiffEntry
        entries ──change_detector──▶ significant changes

Units that align exactly are never tokenised or re-compared, so the expensive
inline work is proportional to what actually changed.
"""

from __future__ import annotations

import time
from bisect import bisect_left, bisect_right
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from datetime import datetime
from difflib import SequenceMatcher

from document_diff.core.aligner import align
from document_diff.core.cancellation import CancelToken, check
from document_diff.core.change_detector import detect_significant_changes
from document_diff.core.models import (
    ChangeType,
    CompareOptions,
    ComparisonResult,
    ComparisonUnit,
    DiffEntry,
    DiffSummary,
    Document,
    DocumentFormat,
    Equation,
    ExtractionConfidence,
    Granularity,
    Notice,
    Paragraph,
    Role,
    Segment,
    Severity,
    SourceLocation,
    Table,
    UnitKind,
    table_row_text,
)
from document_diff.core.normalizer import (
    NormalizedText,
    is_blank,
    line_break_runs,
    normalize,
    split_flow,
    split_lines,
    split_sentences,
    tokenize,
    whitespace_key,
    whitespace_key_with_map,
)

ProgressCallback = Callable[[str, float], None]

#: Above this many pieces in one unit pair, inline highlighting is skipped.
MAX_INLINE_PIECES = 300_000
#: Token-pair products up to this size use the exact (no auto-junk) matcher.
EXACT_MATCH_PRODUCT = 1_000_000
#: Character refinement is skipped for regions larger than this product.
CHAR_REFINE_PRODUCT = 4_000_000
#: A relocated unit must have at least this many significant characters.
MOVE_MIN_CHARS = 8
#: Running text without sentence punctuation for this long is cut at line breaks.
FLOW_MAX_CHARS = 2_000

Span = tuple[int, int]


@dataclass(slots=True)
class _Prepared:
    unit: ComparisonUnit
    norm: NormalizedText
    key: str


# --------------------------------------------------------------------------- #
# Units
# --------------------------------------------------------------------------- #


def _flow_spans(text: str) -> list[Span]:
    """Sentence-sized spans of running text.

    Text with no sentence punctuation for :data:`FLOW_MAX_CHARS` characters (a
    long list, a column of names) is cut at its line breaks instead, so one
    edit in it is not reported as the whole list having changed.
    """
    spans: list[Span] = []
    for start, end in split_flow(text):
        if end - start <= FLOW_MAX_CHARS:
            spans.append((start, end))
            continue
        position = start
        for _run_start, run_end in line_break_runs(text[start:end]):
            spans.append((position, start + run_end))
            position = start + run_end
        if position < end:
            spans.append((position, end))
    return spans


def build_units(document: Document, options: CompareOptions) -> list[ComparisonUnit]:
    """Flatten a document into the ordered list of things to compare.

    Normally:

    * Paragraphs: one unit per line.
    * Tables: one unit per row (cells separated by a tab).
    * Equations: one unit each.

    When line breaks are ignored, paragraphs *and table rows* are joined into
    running text and cut into sentence-sized units by punctuation alone. Where
    a file wraps lines, ends paragraphs or draws a table then has no influence,
    which is what makes PDF, TXT, DOCX and HWPX comparable with each other: a
    PDF has no tables or paragraphs, only lines of text.

    Blank units are dropped when whitespace or line breaks are ignored.
    """
    units: list[ComparisonUnit] = []
    drop_blank = options.ignore_whitespace or options.ignore_line_breaks
    flowing = options.ignore_line_breaks
    flow: list[tuple[str, SourceLocation, Role]] = []

    def add(kind: UnitKind, text: str, location: SourceLocation, role: Role) -> None:
        if drop_blank and is_blank(text):
            return
        units.append(ComparisonUnit(len(units), kind, text, location, role))

    def flush_flow() -> None:
        if not flow:
            return
        offsets: list[int] = []
        position = 0
        for item_text, _location, _role in flow:
            offsets.append(position)
            position += len(item_text) + 1
        text = "\n".join(item[0] for item in flow)
        for start, end in _flow_spans(text):
            chunk = text[start:end]
            stripped = chunk.strip()
            if not stripped:
                continue
            first = start + (len(chunk) - len(chunk.lstrip()))
            item = bisect_right(offsets, first) - 1
            _text, location, role = flow[item]
            if location.line is not None:
                # A text file keeps a paragraph's lines together; count down to ours.
                location = replace(
                    location, line=location.line + text.count("\n", offsets[item], first)
                )
            last = first + len(stripped)
            anchors = tuple(
                (offsets[later] - first, flow[later][1])
                for later in range(item + 1, bisect_left(offsets, last))
            )
            if not is_blank(stripped):
                units.append(
                    ComparisonUnit(
                        len(units), UnitKind.PARAGRAPH, stripped, location, role, anchors
                    )
                )
        flow.clear()

    def add_to_flow(text: str, location: SourceLocation, role: Role) -> None:
        if flow and flow[-1][2] is not role:
            flush_flow()  # body text never runs into a header, footnote or text box
        flow.append((text, location, role))

    for block in document.blocks:
        if isinstance(block, Paragraph):
            if flowing:
                add_to_flow(block.text, block.location, block.role)
                continue
            base = block.location
            for offset, line in enumerate(split_lines(block.text)):
                location = base
                if offset and base.line is not None:
                    location = replace(base, line=base.line + offset)
                add(UnitKind.PARAGRAPH, line, location, block.role)
        elif isinstance(block, Table):
            for row_number, row in enumerate(block.rows, start=1):
                location = replace(block.location, row=row_number)
                if flowing:
                    add_to_flow(table_row_text(row), location, block.role)
                else:
                    add(UnitKind.TABLE_ROW, table_row_text(row), location, block.role)
        elif isinstance(block, Equation):
            flush_flow()
            add(UnitKind.EQUATION, block.text, block.location, block.role)
    flush_flow()
    return units


def _prepare(
    units: Sequence[ComparisonUnit], options: CompareOptions, cancel: CancelToken | None
) -> list[_Prepared]:
    prepared: list[_Prepared] = []
    for count, unit in enumerate(units):
        if count % 512 == 0:
            check(cancel)
        norm = normalize(
            unit.text,
            unicode_nfc=options.unicode_nfc,
            ignore_line_breaks=options.ignore_line_breaks,
            ignore_case=options.ignore_case,
        )
        key = whitespace_key(norm.text) if options.ignore_whitespace else norm.text
        prepared.append(_Prepared(unit, norm, key))
    return prepared


# --------------------------------------------------------------------------- #
# Inline diff
# --------------------------------------------------------------------------- #


def _pieces(text: str, options: CompareOptions) -> list[Span]:
    if options.granularity is Granularity.SENTENCE:
        return split_sentences(text)
    skip_whitespace = options.ignore_whitespace
    return [
        (start, end)
        for start, end, is_space in tokenize(text)
        if not (skip_whitespace and is_space)
    ]


def _common_prefix(left: str, right: str) -> int:
    limit = min(len(left), len(right))
    count = 0
    while count < limit and left[count] == right[count]:
        count += 1
    return count


def _common_suffix(left: str, right: str, prefix: int) -> int:
    limit = min(len(left), len(right)) - prefix
    count = 0
    while count < limit and left[-1 - count] == right[-1 - count]:
        count += 1
    return count


def _region_key(text: str, start: int, end: int, ignore_whitespace: bool):
    region = text[start:end]
    if ignore_whitespace:
        return whitespace_key_with_map(region)
    return region, None


def _key_position(index_map: list[int] | None, offset: int) -> int:
    return offset if index_map is None else bisect_left(index_map, offset)


def _key_range_to_text(
    index_map: list[int] | None, region_start: int, key_start: int, key_end: int
) -> Span:
    if index_map is None:
        return region_start + key_start, region_start + key_end
    return region_start + index_map[key_start], region_start + index_map[key_end - 1] + 1


def _changed_spans(
    old: _Prepared, new: _Prepared, options: CompareOptions
) -> tuple[list[Span], list[Span]] | None:
    """Changed ranges in *normalised* coordinates, or ``None`` if too large."""
    old_text, new_text = old.norm.text, new.norm.text
    old_pieces = _pieces(old_text, options)
    new_pieces = _pieces(new_text, options)
    if len(old_pieces) + len(new_pieces) > MAX_INLINE_PIECES:
        return None

    ignore_ws = options.ignore_whitespace
    by_sentence = options.granularity is Granularity.SENTENCE

    def piece_key(text: str, span: Span) -> str:
        piece = text[span[0] : span[1]]
        return whitespace_key(piece) if (ignore_ws and by_sentence) else piece

    old_keys = [piece_key(old_text, span) for span in old_pieces]
    new_keys = [piece_key(new_text, span) for span in new_pieces]
    exact = len(old_keys) * len(new_keys) <= EXACT_MATCH_PRODUCT
    matcher = SequenceMatcher(None, old_keys, new_keys, autojunk=not exact)

    old_spans: list[Span] = []
    new_spans: list[Span] = []
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            continue
        if tag == "delete":
            old_spans.append((old_pieces[i1][0], old_pieces[i2 - 1][1]))
            continue
        if tag == "insert":
            new_spans.append((new_pieces[j1][0], new_pieces[j2 - 1][1]))
            continue

        # "replace": the pieces differ, but the underlying text may still share
        # a prefix/suffix (or be equal once whitespace is ignored).
        old_start, old_end = old_pieces[i1][0], old_pieces[i2 - 1][1]
        new_start, new_end = new_pieces[j1][0], new_pieces[j2 - 1][1]
        old_key, old_map = _region_key(old_text, old_start, old_end, ignore_ws)
        new_key, new_map = _region_key(new_text, new_start, new_end, ignore_ws)
        if old_key == new_key:
            continue
        prefix = _common_prefix(old_key, new_key)
        suffix = _common_suffix(old_key, new_key, prefix)

        if options.granularity is Granularity.CHARACTER:
            _refine_characters(
                old_key,
                old_map,
                old_start,
                new_key,
                new_map,
                new_start,
                prefix,
                suffix,
                old_spans,
                new_spans,
            )
            continue

        old_tail = len(old_key) - suffix
        for start, end in old_pieces[i1:i2]:
            key_start = _key_position(old_map, start - old_start)
            key_end = _key_position(old_map, end - old_start)
            if key_end <= prefix or key_start >= old_tail:
                continue
            old_spans.append((start, end))
        new_tail = len(new_key) - suffix
        for start, end in new_pieces[j1:j2]:
            key_start = _key_position(new_map, start - new_start)
            key_end = _key_position(new_map, end - new_start)
            if key_end <= prefix or key_start >= new_tail:
                continue
            new_spans.append((start, end))
    return old_spans, new_spans


def _refine_characters(
    old_key: str,
    old_map: list[int] | None,
    old_start: int,
    new_key: str,
    new_map: list[int] | None,
    new_start: int,
    prefix: int,
    suffix: int,
    old_spans: list[Span],
    new_spans: list[Span],
) -> None:
    """Character-level diff of the differing middle of one replaced region."""
    old_tail = len(old_key) - suffix
    new_tail = len(new_key) - suffix
    old_mid = old_key[prefix:old_tail]
    new_mid = new_key[prefix:new_tail]

    def add_old(start: int, end: int) -> None:
        if end > start:
            old_spans.append(_key_range_to_text(old_map, old_start, start, end))

    def add_new(start: int, end: int) -> None:
        if end > start:
            new_spans.append(_key_range_to_text(new_map, new_start, start, end))

    if not old_mid or not new_mid or len(old_mid) * len(new_mid) > CHAR_REFINE_PRODUCT:
        add_old(prefix, old_tail)
        add_new(prefix, new_tail)
        return
    matcher = SequenceMatcher(None, old_mid, new_mid, autojunk=False)
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            continue
        add_old(prefix + i1, prefix + i2)
        add_new(prefix + j1, prefix + j2)


def _to_segments(text: str, norm: NormalizedText, spans: list[Span]) -> tuple[Segment, ...]:
    """Convert normalised changed spans into segments over the original text."""
    if not text:
        return ()
    original: list[Span] = []
    for start, end in spans:
        mapped = norm.to_original(start, end)
        if mapped[1] > mapped[0]:
            original.append(mapped)
    original.sort()

    merged: list[list[int]] = []
    for start, end in original:
        if merged:
            last = merged[-1]
            gap = text[last[1] : start]
            if start <= last[1] or is_blank(gap):
                last[1] = max(last[1], end)
                continue
        merged.append([start, end])

    segments: list[Segment] = []
    pos = 0
    for start, end in merged:
        if start > pos:
            segments.append(Segment(text[pos:start], False))
        segments.append(Segment(text[start:end], True))
        pos = end
    if pos < len(text):
        segments.append(Segment(text[pos:], False))
    return tuple(segments)


def _whole(text: str) -> tuple[Segment, ...]:
    return (Segment(text, True),) if text else ()


def _inline_diff(
    old: _Prepared, new: _Prepared, options: CompareOptions
) -> tuple[tuple[Segment, ...], tuple[Segment, ...], bool]:
    """Segments for both sides, plus whether highlighting had to be skipped."""
    if options.granularity is Granularity.PARAGRAPH:
        return _whole(old.unit.text), _whole(new.unit.text), False
    spans = _changed_spans(old, new, options)
    if spans is None:
        return _whole(old.unit.text), _whole(new.unit.text), True
    old_segments = _to_segments(old.unit.text, old.norm, spans[0])
    new_segments = _to_segments(new.unit.text, new.norm, spans[1])
    if not any(s.changed for s in old_segments) and not any(s.changed for s in new_segments):
        # The keys differ, so something changed; never show it as clean.
        return _whole(old.unit.text), _whole(new.unit.text), False
    return old_segments, new_segments, False


# --------------------------------------------------------------------------- #
# Shared line breaks
# --------------------------------------------------------------------------- #


def _break_points(item: _Prepared, ignore_whitespace: bool) -> list[tuple[int, int, int]]:
    """Line breaks of a unit as ``(position in key, original start, original end)``."""
    runs = line_break_runs(item.unit.text)
    starts = item.norm.starts
    if not runs or starts is None:
        return []
    index_map = whitespace_key_with_map(item.norm.text)[1] if ignore_whitespace else None
    points = []
    for start, end in runs:
        position = bisect_left(starts, start)
        if index_map is not None:
            position = bisect_left(index_map, position)
        points.append((position, start, end))
    return points


def _piece(unit: ComparisonUnit, start: int, end: int) -> ComparisonUnit:
    """The part ``text[start:end]`` of a unit, with its own source location."""
    anchors = tuple(
        (offset - start, location) for offset, location in unit.anchors if start < offset < end
    )
    return replace(
        unit, text=unit.text[start:end], location=unit.location_at(start), anchors=anchors
    )


def _split_at_shared_breaks(
    old: _Prepared, new: _Prepared, options: CompareOptions
) -> list[tuple[ComparisonUnit, ComparisonUnit]] | None:
    """Split two equal units wherever *both* have a line break at the same place.

    A heading followed by a sentence, or a list without full stops, is one
    unit as far as matching goes. If both documents break the line at the same
    points, showing those pieces on separate rows reads better and loses
    nothing. A break only one side has (a PDF line wrap) is left inside the row.
    """
    old_points = _break_points(old, options.ignore_whitespace)
    if not old_points:
        return None
    new_points = {
        position: (start, end)
        for position, start, end in _break_points(new, options.ignore_whitespace)
    }
    shared = [(point, new_points[point[0]]) for point in old_points if point[0] in new_points]
    if not shared:
        return None
    pieces: list[tuple[ComparisonUnit, ComparisonUnit]] = []
    old_text, new_text = old.unit.text, new.unit.text
    old_pos = new_pos = 0
    cuts = [((s, e), other) for (_position, s, e), other in shared]
    cuts.append(((len(old_text), len(old_text)), (len(new_text), len(new_text))))
    for (old_start, old_end), (new_start, new_end) in cuts:
        left_blank = is_blank(old_text[old_pos:old_start])
        right_blank = is_blank(new_text[new_pos:new_start])
        if left_blank != right_blank:
            return None  # cannot happen for equal keys; never drop text if it does
        if not left_blank:
            pieces.append(
                (_piece(old.unit, old_pos, old_start), _piece(new.unit, new_pos, new_start))
            )
        old_pos, new_pos = old_end, new_end
    return pieces if len(pieces) > 1 else None


# --------------------------------------------------------------------------- #
# Moves
# --------------------------------------------------------------------------- #


def _find_moves(pairs, old: Sequence[_Prepared], new: Sequence[_Prepared]) -> dict[int, int]:
    """Map pair position -> move id for units deleted in one place and added in another.

    Deliberately conservative: the keys must be identical, long enough to be
    meaningful, and unique on each side.
    """
    deleted: dict[str, list[int]] = {}
    added: dict[str, list[int]] = {}
    for position, pair in enumerate(pairs):
        if pair.new is None and pair.old is not None:
            deleted.setdefault(old[pair.old].key, []).append(position)
        elif pair.old is None and pair.new is not None:
            added.setdefault(new[pair.new].key, []).append(position)

    moves: dict[int, int] = {}
    next_id = 1
    for key, deleted_positions in deleted.items():
        added_positions = added.get(key)
        if added_positions is None or len(deleted_positions) != 1 or len(added_positions) != 1:
            continue
        if len(whitespace_key(key)) < MOVE_MIN_CHARS:
            continue
        moves[deleted_positions[0]] = next_id
        moves[added_positions[0]] = next_id
        next_id += 1
    return moves


# --------------------------------------------------------------------------- #
# Entry point
# --------------------------------------------------------------------------- #


def compare_documents(
    old: Document,
    new: Document,
    options: CompareOptions | None = None,
    *,
    cancel: CancelToken | None = None,
    progress: ProgressCallback | None = None,
) -> ComparisonResult:
    """Compare two parsed documents.

    ``progress`` receives ``(stage, fraction)`` with stage one of
    ``normalize``, ``align``, ``inline``, ``detect``. Raises
    :class:`~document_diff.core.cancellation.OperationCancelled` if ``cancel``
    is set while running.
    """
    options = options or CompareOptions()
    started = time.perf_counter()

    def report(stage: str, fraction: float) -> None:
        if progress is not None:
            progress(stage, fraction)

    report("normalize", 0.0)
    old_prepared = _prepare(build_units(old, options), options, cancel)
    new_prepared = _prepare(build_units(new, options), options, cancel)

    report("align", 0.0)
    pairs = align([p.key for p in old_prepared], [p.key for p in new_prepared], cancel)
    moves = _find_moves(pairs, old_prepared, new_prepared) if options.detect_moves else {}

    # A line break in a PDF is layout, not content. Only split rows at shared
    # breaks when at least one side stores its line breaks explicitly.
    split_shared = options.ignore_line_breaks and not (
        old.confidence is ExtractionConfidence.HEURISTIC
        and new.confidence is ExtractionConfidence.HEURISTIC
    )

    report("inline", 0.0)
    entries: list[DiffEntry] = []
    skipped_inline = 0
    total = max(len(pairs), 1)
    counts = dict.fromkeys(ChangeType, 0)
    for position, pair in enumerate(pairs):
        if position % 256 == 0:
            check(cancel)
            report("inline", position / total)
        old_item = old_prepared[pair.old] if pair.old is not None else None
        new_item = new_prepared[pair.new] if pair.new is not None else None
        move_id = moves.get(position)
        index = len(entries)
        if old_item is not None and new_item is not None:
            if old_item.key == new_item.key:
                pieces = (
                    _split_at_shared_breaks(old_item, new_item, options) if split_shared else None
                )
                for old_unit, new_unit in pieces or [(old_item.unit, new_item.unit)]:
                    entries.append(
                        DiffEntry(
                            len(entries), ChangeType.UNCHANGED, old_unit, new_unit, similarity=1.0
                        )
                    )
                    counts[ChangeType.UNCHANGED] += 1
                continue
            old_segments, new_segments, skipped = _inline_diff(old_item, new_item, options)
            skipped_inline += skipped
            entry = DiffEntry(
                index,
                ChangeType.MODIFIED,
                old_item.unit,
                new_item.unit,
                old_segments,
                new_segments,
                pair.similarity,
            )
        elif old_item is not None:
            entry = DiffEntry(index, ChangeType.DELETED, old_item.unit, None, move_id=move_id)
        else:
            assert new_item is not None
            entry = DiffEntry(index, ChangeType.ADDED, None, new_item.unit, move_id=move_id)
        if move_id is None:
            counts[entry.type] += 1
        entries.append(entry)

    report("detect", 0.0)
    check(cancel)
    significant = detect_significant_changes(entries, unicode_nfc=options.unicode_nfc)

    engine_notices: list[Notice] = []
    if options.ignore_line_breaks:
        engine_notices.append(Notice("flow_comparison", Severity.INFO))
    elif old.metadata.format is not new.metadata.format or DocumentFormat.PDF in (
        old.metadata.format,
        new.metadata.format,
    ):
        engine_notices.append(Notice("line_breaks_hint", Severity.INFO))
    kinds = {p.unit.kind for p in old_prepared} | {p.unit.kind for p in new_prepared}
    if any(isinstance(block, Table) for block in (*old.blocks, *new.blocks)):
        engine_notices.append(Notice("tables_compared_as_rows", Severity.INFO))
    if UnitKind.EQUATION in kinds:
        engine_notices.append(Notice("equations_compared_as_text", Severity.INFO))
    if skipped_inline:
        engine_notices.append(
            Notice("inline_diff_skipped", Severity.WARNING, {"count": skipped_inline})
        )

    summary = DiffSummary(
        added=counts[ChangeType.ADDED],
        deleted=counts[ChangeType.DELETED],
        modified=counts[ChangeType.MODIFIED],
        unchanged=counts[ChangeType.UNCHANGED],
        moved=len(moves) // 2,
        significant=len(significant),
    )
    report("detect", 1.0)
    return ComparisonResult(
        old_metadata=old.metadata,
        new_metadata=new.metadata,
        options=options,
        created_at=datetime.now().astimezone(),
        entries=entries,
        significant_changes=significant,
        summary=summary,
        old_notices=list(old.notices),
        new_notices=list(new.notices),
        engine_notices=engine_notices,
        old_confidence=old.confidence,
        new_confidence=new.confidence,
        duration_seconds=time.perf_counter() - started,
    )
