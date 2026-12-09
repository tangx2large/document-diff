"""Common data model shared by parsers, the diff engine, exporters and the UI.

Two families of types live here:

* the *document* model that every parser produces (``Document`` and its blocks);
* the *comparison* model that the engine produces (``ComparisonResult``).

User-facing wording is never stored here. Anything a person will read is a
``Notice`` or error *code* plus parameters; ``document_diff.i18n`` turns it into
Korean or English text.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from datetime import datetime
from enum import StrEnum

# --------------------------------------------------------------------------- #
# Document model
# --------------------------------------------------------------------------- #


class DocumentFormat(StrEnum):
    TXT = "txt"
    DOCX = "docx"
    HWPX = "hwpx"
    PDF = "pdf"


class Role(StrEnum):
    """Where in the document a block lives."""

    BODY = "body"
    HEADER = "header"
    FOOTER = "footer"
    FOOTNOTE = "footnote"
    ENDNOTE = "endnote"
    TEXTBOX = "textbox"


class Severity(StrEnum):
    INFO = "info"
    WARNING = "warning"


class ExtractionConfidence(StrEnum):
    """How literally the extracted text reflects the source file."""

    EXACT = "exact"  # plain text: what you see is what was stored
    STRUCTURED = "structured"  # read from explicit document structure (DOCX, HWPX)
    HEURISTIC = "heuristic"  # reconstructed from layout (PDF)


@dataclass(frozen=True, slots=True)
class SourceLocation:
    """Best-effort position of a block in its source. All indices are 1-based."""

    page: int | None = None
    section: int | None = None
    paragraph: int | None = None
    line: int | None = None
    table: int | None = None
    row: int | None = None
    part: str | None = None


@dataclass(frozen=True, slots=True)
class Notice:
    """Something the user should know about how a document was read or compared.

    ``code`` selects a translated message; ``params`` fill its placeholders.
    Parsers must emit a notice instead of silently dropping content.
    """

    code: str
    severity: Severity = Severity.WARNING
    params: Mapping[str, object] = field(default_factory=dict)
    location: SourceLocation | None = None


@dataclass(slots=True)
class Paragraph:
    """A paragraph. ``text`` may contain ``\\n`` for line breaks inside it."""

    text: str
    location: SourceLocation = field(default_factory=SourceLocation)
    role: Role = Role.BODY
    style: str | None = None


@dataclass(slots=True)
class TableCell:
    text: str
    row_span: int = 1
    col_span: int = 1


@dataclass(slots=True)
class Table:
    rows: list[list[TableCell]]
    location: SourceLocation = field(default_factory=SourceLocation)
    role: Role = Role.BODY


@dataclass(slots=True)
class Equation:
    """An equation as linear text. ``notation`` names the source syntax."""

    text: str
    notation: str = "unknown"
    location: SourceLocation = field(default_factory=SourceLocation)
    role: Role = Role.BODY


Block = Paragraph | Table | Equation


@dataclass(slots=True)
class DocumentMetadata:
    """File-level facts. Only the file *name* is kept, never the full path."""

    file_name: str
    format: DocumentFormat
    size_bytes: int = 0
    title: str | None = None
    author: str | None = None
    page_count: int | None = None
    section_count: int | None = None
    encoding: str | None = None


@dataclass(slots=True)
class Document:
    metadata: DocumentMetadata
    blocks: list[Block] = field(default_factory=list)
    notices: list[Notice] = field(default_factory=list)
    confidence: ExtractionConfidence = ExtractionConfidence.STRUCTURED

    def plain_text(self) -> str:
        """All extracted text, one block per line group. Handy for tests."""
        parts: list[str] = []
        for block in self.blocks:
            if isinstance(block, Table):
                parts.extend(table_row_text(row) for row in block.rows)
            else:
                parts.append(block.text)
        return "\n".join(parts)


def table_row_text(row: list[TableCell]) -> str:
    """Flatten a table row into one comparable line, cells separated by a tab.

    A tab adds no visible character of its own, so a table row equals the same
    row in a plain-text file, and equals a PDF's space-separated row once
    whitespace is ignored.
    """
    return "\t".join(" ".join(cell.text.split()) for cell in row)


# --------------------------------------------------------------------------- #
# Comparison model
# --------------------------------------------------------------------------- #


class ChangeType(StrEnum):
    UNCHANGED = "unchanged"
    ADDED = "added"
    DELETED = "deleted"
    MODIFIED = "modified"


class Granularity(StrEnum):
    """Finest unit highlighted inside a modified paragraph."""

    PARAGRAPH = "paragraph"
    SENTENCE = "sentence"
    WORD = "word"
    CHARACTER = "character"


class UnitKind(StrEnum):
    PARAGRAPH = "paragraph"
    TABLE_ROW = "table_row"
    EQUATION = "equation"


class SignificanceCategory(StrEnum):
    MONEY = "money"
    PERCENT = "percent"
    DATE = "date"
    QUANTITY = "quantity"
    NUMBER = "number"
    COMPARISON = "comparison"
    MATH_SYMBOL = "math_symbol"
    PHONE = "phone"
    IDENTIFIER = "identifier"
    EQUATION = "equation"


@dataclass(frozen=True, slots=True)
class CompareOptions:
    """What counts as a difference.

    The defaults compare text as written, apart from Unicode canonical
    normalisation (NFC), which only merges different encodings of the *same*
    characters. Use :meth:`exact` to turn that off as well.
    """

    ignore_whitespace: bool = False
    ignore_line_breaks: bool = False
    ignore_case: bool = False
    unicode_nfc: bool = True
    granularity: Granularity = Granularity.WORD
    detect_moves: bool = True

    @classmethod
    def exact(cls, granularity: Granularity = Granularity.WORD) -> CompareOptions:
        """Compare code point by code point with no normalisation at all."""
        return cls(unicode_nfc=False, granularity=granularity)


@dataclass(frozen=True, slots=True)
class ComparisonUnit:
    """One comparable piece of a document: a line/paragraph, table row or equation."""

    index: int
    kind: UnitKind
    text: str
    location: SourceLocation
    role: Role = Role.BODY
    #: When the unit joins several source paragraphs (line breaks ignored):
    #: ``(offset in text, location)`` of each one, in order. Empty otherwise.
    anchors: tuple[tuple[int, SourceLocation], ...] = ()

    def location_at(self, offset: int) -> SourceLocation:
        """Source location of the character at ``offset`` in :attr:`text`."""
        base_offset, base = 0, self.location
        for anchor_offset, anchor in self.anchors:
            if anchor_offset > offset:
                break
            base_offset, base = anchor_offset, anchor
        if base.line is None:
            return base
        breaks = self.text.count("\n", base_offset, offset)
        return replace(base, line=base.line + breaks) if breaks else base


@dataclass(frozen=True, slots=True)
class Segment:
    """A run of original text inside a unit; ``changed`` marks a difference."""

    text: str
    changed: bool


@dataclass(frozen=True, slots=True)
class DiffEntry:
    """One row of the comparison: a unit on one or both sides."""

    index: int
    type: ChangeType
    old: ComparisonUnit | None
    new: ComparisonUnit | None
    old_segments: tuple[Segment, ...] = ()
    new_segments: tuple[Segment, ...] = ()
    similarity: float | None = None
    move_id: int | None = None

    @property
    def is_moved(self) -> bool:
        return self.move_id is not None

    @property
    def display_kind(self) -> str:
        """``moved`` for relocated units, otherwise the change type value."""
        return "moved" if self.move_id is not None else self.type.value


@dataclass(frozen=True, slots=True)
class SignificantChange:
    """A change to a number, amount, date, operator or similar high-impact token."""

    entry_index: int
    category: SignificanceCategory
    type: ChangeType
    old_value: str | None
    new_value: str | None


@dataclass(frozen=True, slots=True)
class DiffSummary:
    added: int = 0
    deleted: int = 0
    modified: int = 0
    unchanged: int = 0
    moved: int = 0
    significant: int = 0

    @property
    def has_changes(self) -> bool:
        return bool(self.added or self.deleted or self.modified or self.moved)


@dataclass(slots=True)
class ComparisonResult:
    old_metadata: DocumentMetadata
    new_metadata: DocumentMetadata
    options: CompareOptions
    created_at: datetime
    entries: list[DiffEntry]
    significant_changes: list[SignificantChange]
    summary: DiffSummary
    old_notices: list[Notice] = field(default_factory=list)
    new_notices: list[Notice] = field(default_factory=list)
    engine_notices: list[Notice] = field(default_factory=list)
    old_confidence: ExtractionConfidence = ExtractionConfidence.STRUCTURED
    new_confidence: ExtractionConfidence = ExtractionConfidence.STRUCTURED
    duration_seconds: float = 0.0
