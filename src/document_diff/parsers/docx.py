"""DOCX parser.

python-docx opens the package and resolves parts; the body XML is walked here
directly because ``Paragraph.text`` in python-docx skips content that matters
for a comparison tool: tracked insertions, content controls, text boxes and
equations. Tracked changes are read as if all were accepted (insertions kept,
deletions dropped) and a notice says so.
"""

from __future__ import annotations

import io
import re
import zipfile
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from document_diff.core.cancellation import CancelToken, OperationCancelled, check
from document_diff.core.models import (
    Block,
    Document,
    DocumentFormat,
    DocumentMetadata,
    Equation,
    ExtractionConfidence,
    Notice,
    Paragraph,
    Role,
    Severity,
    SourceLocation,
    Table,
    TableCell,
    table_row_text,
)
from document_diff.parsers._xmlsafe import check_xml, local_name, parse_xml
from document_diff.parsers._zipsafe import OLE_MAGIC, ZIP_MAGIC, inspect_zip
from document_diff.parsers.base import DEFAULT_LIMITS, DocumentError, DocumentParser, Limits

_BLOCK_WRAPPERS = {"customXml", "smartTag"}
_INLINE_WRAPPERS = {"hyperlink", "smartTag", "customXml", "fldSimple", "bdo", "dir"}
_INSERTED = {"ins", "moveTo"}
_DELETED = {"del", "moveFrom"}
_GRAPHIC = {"drawing", "pict", "object"}
_HEADER_PART = re.compile(r"/word/header\d*\.xml$")
_FOOTER_PART = re.compile(r"/word/footer\d*\.xml$")
_NOTE_SEPARATORS = {"separator", "continuationSeparator", "continuationNotice"}


def _child(element: Any, name: str) -> Any | None:
    for child in element:
        if local_name(child.tag) == name:
            return child
    return None


def _attr(element: Any, name: str) -> str | None:
    """Attribute by local name, whatever its namespace."""
    for key, value in element.attrib.items():
        if local_name(key) == name:
            return value
    return None


def _math_text(element: Any) -> str:
    """Linearise Office Math (OMML) so that structure survives as text."""
    name = local_name(element.tag)
    if name == "t":
        return element.text or ""
    if name.endswith("Pr"):
        return ""

    def part(child_name: str) -> str:
        child = _child(element, child_name)
        return "" if child is None else "".join(_math_text(c) for c in child)

    if name == "f":
        return f"({part('num')})/({part('den')})"
    if name == "sSup":
        return f"{part('e')}^({part('sup')})"
    if name == "sSub":
        return f"{part('e')}_({part('sub')})"
    if name == "sSubSup":
        return f"{part('e')}_({part('sub')})^({part('sup')})"
    if name == "rad":
        degree = part("deg")
        return f"root({degree})({part('e')})" if degree else f"√({part('e')})"
    if name == "nary":
        properties = _child(element, "naryPr")
        symbol = "∫"
        if properties is not None:
            char = _child(properties, "chr")
            if char is not None:
                symbol = _attr(char, "val") or symbol
        return f"{symbol}_({part('sub')})^({part('sup')})({part('e')})"
    if name == "d":
        begin, end, separator = "(", ")", "|"
        properties = _child(element, "dPr")
        if properties is not None:
            for child_name, default in (("begChr", "("), ("endChr", ")"), ("sepChr", "|")):
                child = _child(properties, child_name)
                value = default if child is None else (_attr(child, "val") or "")
                if child_name == "begChr":
                    begin = value
                elif child_name == "endChr":
                    end = value
                else:
                    separator = value
        items = [
            "".join(_math_text(c) for c in child)
            for child in element
            if local_name(child.tag) == "e"
        ]
        return begin + separator.join(items) + end
    return "".join(_math_text(child) for child in element)


def _find_textboxes(element: Any) -> Iterator[Any]:
    """Yield ``txbxContent`` elements, taking one branch of AlternateContent."""
    for child in element:
        name = local_name(child.tag)
        if name == "txbxContent":
            yield child
        elif name == "AlternateContent":
            branch = _child(child, "Choice")
            if branch is None:
                branch = _child(child, "Fallback")
            if branch is not None:
                yield from _find_textboxes(branch)
        else:
            yield from _find_textboxes(child)


class _Walker:
    def __init__(self, cancel: CancelToken | None) -> None:
        self.cancel = cancel
        self.blocks: list[Block] = []
        self.table_count = 0
        self.tracked_changes = False
        self.comments = False
        self.graphics = 0
        self.textboxes = 0
        self.nested_tables = 0
        self.symbols = 0
        self.auto_numbering = False
        self._emitted = 0

    # -- block level -------------------------------------------------------- #

    def walk(self, container: Any, role: Role) -> None:
        for child in container:
            name = local_name(child.tag)
            if name == "p":
                self._paragraph(child, role)
            elif name == "tbl":
                self._table(child, role)
            elif name == "sdt":
                content = _child(child, "sdtContent")
                if content is not None:
                    self.walk(content, role)
            elif name in _BLOCK_WRAPPERS:
                self.walk(child, role)
            elif name in _INSERTED:
                self.tracked_changes = True
                self.walk(child, role)
            elif name in _DELETED:
                self.tracked_changes = True

    def _location(self) -> SourceLocation:
        return SourceLocation(paragraph=len(self.blocks) + 1)

    def _paragraph(self, element: Any, role: Role) -> None:
        self._emitted += 1
        if self._emitted % 512 == 0:
            check(self.cancel)
        text: list[str] = []
        textboxes: list[Any] = []
        equations: list[str] = []
        style = None
        properties = _child(element, "pPr")
        if properties is not None:
            style_element = _child(properties, "pStyle")
            if style_element is not None:
                style = _attr(style_element, "val")
            if _child(properties, "numPr") is not None:
                self.auto_numbering = True
        self._inline(element, text, textboxes, equations)
        body = "".join(text)
        if equations and not body.strip():
            for equation in equations:
                self.blocks.append(Equation(equation, "omml-linear", self._location(), role))
        else:
            # Display equations that share a paragraph with text stay inline.
            body += "".join(equations) if equations else ""
            self.blocks.append(Paragraph(body, self._location(), role, style))
        for textbox in textboxes:
            self.textboxes += 1
            self.walk(textbox, Role.TEXTBOX)

    # -- inline level ------------------------------------------------------- #

    def _inline(
        self, element: Any, text: list[str], textboxes: list[Any], equations: list[str]
    ) -> None:
        for child in element:
            name = local_name(child.tag)
            if name == "r":
                self._run(child, text, textboxes)
            elif name in _INLINE_WRAPPERS:
                self._inline(child, text, textboxes, equations)
            elif name == "sdt":
                content = _child(child, "sdtContent")
                if content is not None:
                    self._inline(content, text, textboxes, equations)
            elif name in _INSERTED:
                self.tracked_changes = True
                self._inline(child, text, textboxes, equations)
            elif name in _DELETED:
                self.tracked_changes = True
            elif name == "oMath":
                text.append(_math_text(child))
            elif name == "oMathPara":
                equations.extend(
                    _math_text(math) for math in child if local_name(math.tag) == "oMath"
                )
            elif name in ("commentRangeStart", "commentRangeEnd"):
                self.comments = True

    def _run(self, element: Any, text: list[str], textboxes: list[Any]) -> None:
        for child in element:
            name = local_name(child.tag)
            if name == "t":
                text.append(child.text or "")
            elif name in ("tab", "ptab"):
                text.append("\t")
            elif name in ("br", "cr"):
                text.append("\n")
            elif name == "noBreakHyphen":
                text.append("-")
            elif name == "sym":
                # Symbol-font glyph: the code point is font specific.
                self.symbols += 1
                text.append("�")
            elif name in _GRAPHIC:
                found = list(_find_textboxes(child))
                if found:
                    textboxes.extend(found)
                else:
                    self.graphics += 1
            elif name == "AlternateContent":
                branch = _child(child, "Choice")
                if branch is None:
                    branch = _child(child, "Fallback")
                if branch is not None:
                    self._run(branch, text, textboxes)
            elif name == "commentReference":
                self.comments = True

    # -- tables ------------------------------------------------------------- #

    def _table(self, element: Any, role: Role) -> None:
        self.table_count += 1
        table_number = self.table_count
        location = SourceLocation(paragraph=len(self.blocks) + 1, table=table_number)
        rows: list[list[TableCell]] = []
        for row in self._rows(element):
            cells: list[TableCell] = []
            for cell in self._cells(row):
                cells.append(self._cell(cell, role))
            rows.append(cells)
        self.blocks.append(Table(rows, location, role))

    def _rows(self, element: Any) -> Iterator[Any]:
        for child in element:
            name = local_name(child.tag)
            if name == "tr":
                yield child
            elif name == "sdt":
                content = _child(child, "sdtContent")
                if content is not None:
                    yield from self._rows(content)
            elif name in _BLOCK_WRAPPERS or name in _INSERTED:
                yield from self._rows(child)

    def _cells(self, element: Any) -> Iterator[Any]:
        for child in element:
            name = local_name(child.tag)
            if name == "tc":
                yield child
            elif name == "sdt":
                content = _child(child, "sdtContent")
                if content is not None:
                    yield from self._cells(content)
            elif name in _BLOCK_WRAPPERS or name in _INSERTED:
                yield from self._cells(child)

    def _cell(self, element: Any, role: Role) -> TableCell:
        outer_blocks = self.blocks
        self.blocks = []
        try:
            self.walk(element, role)
            inner = self.blocks
        finally:
            self.blocks = outer_blocks
        parts: list[str] = []
        for block in inner:
            if isinstance(block, Table):
                self.nested_tables += 1
                parts.extend(table_row_text(row) for row in block.rows)
            else:
                parts.append(block.text)
        col_span = 1
        properties = _child(element, "tcPr")
        if properties is not None:
            span = _child(properties, "gridSpan")
            if span is not None:
                value = _attr(span, "val") or "1"
                col_span = int(value) if value.isdigit() else 1
        return TableCell("\n".join(parts).strip("\n"), col_span=col_span)


class DocxParser(DocumentParser):
    format = DocumentFormat.DOCX
    extensions = (".docx",)

    def parse(
        self,
        path: Path,
        limits: Limits = DEFAULT_LIMITS,
        cancel: CancelToken | None = None,
    ) -> Document:
        try:
            data = path.read_bytes()
        except OSError as error:
            raise DocumentError("read_error", reason=type(error).__name__) from error
        if data.startswith(OLE_MAGIC):
            # Password-protected OOXML and legacy .doc are both OLE containers.
            raise DocumentError("encrypted_or_legacy_office")
        if not data.startswith(ZIP_MAGIC):
            raise DocumentError("corrupted")

        # Inspect the container and every XML part before python-docx sees it.
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                inspect_zip(archive, limits)
                for info in archive.infolist():
                    if info.filename.lower().endswith((".xml", ".rels")):
                        check(cancel)
                        with archive.open(info) as handle:
                            check_xml(handle.read(limits.max_zip_member_bytes + 1))
        except (zipfile.BadZipFile, EOFError, OSError, RuntimeError, NotImplementedError) as error:
            raise DocumentError("corrupted") from error

        try:
            import docx  # imported lazily: only needed for this format

            package_document = docx.Document(io.BytesIO(data))
            root = package_document.element
            body = _child(root, "body")
            if body is None:
                raise DocumentError("corrupted", reason="no_body")

            walker = _Walker(cancel)
            walker.walk(body, Role.BODY)

            headers: list[Any] = []
            footers: list[Any] = []
            footnotes = endnotes = None
            for part in package_document.part.package.iter_parts():
                name = str(part.partname)
                if _HEADER_PART.search(name):
                    headers.append((name, part))
                elif _FOOTER_PART.search(name):
                    footers.append((name, part))
                elif name.endswith("/word/footnotes.xml"):
                    footnotes = part
                elif name.endswith("/word/endnotes.xml"):
                    endnotes = part
                elif name.endswith("/word/comments.xml"):
                    walker.comments = True
            for _name, part in sorted(headers, key=lambda item: item[0]):
                walker.walk(parse_xml(part.blob), Role.HEADER)
            for _name, part in sorted(footers, key=lambda item: item[0]):
                walker.walk(parse_xml(part.blob), Role.FOOTER)
            for part, tag, role in (
                (footnotes, "footnote", Role.FOOTNOTE),
                (endnotes, "endnote", Role.ENDNOTE),
            ):
                if part is None:
                    continue
                for note in parse_xml(part.blob):
                    if local_name(note.tag) != tag:
                        continue
                    if (_attr(note, "type") or "") in _NOTE_SEPARATORS:
                        continue
                    walker.walk(note, role)

            title = author = None
            try:
                properties = package_document.core_properties
                title = properties.title or None
                author = properties.author or None
            except Exception:  # noqa: S110 - metadata is optional
                pass
        except (DocumentError, OperationCancelled):
            raise
        except Exception as error:
            raise DocumentError("corrupted", reason=type(error).__name__) from error

        notices: list[Notice] = []
        if walker.tracked_changes:
            notices.append(Notice("tracked_changes_accepted", Severity.WARNING))
        if walker.comments:
            notices.append(Notice("comments_not_compared", Severity.INFO))
        if walker.graphics:
            notices.append(
                Notice("graphics_not_compared", Severity.WARNING, {"count": walker.graphics})
            )
        if walker.textboxes:
            notices.append(
                Notice("textboxes_out_of_flow", Severity.INFO, {"count": walker.textboxes})
            )
        if walker.nested_tables:
            notices.append(
                Notice("nested_tables_flattened", Severity.INFO, {"count": walker.nested_tables})
            )
        if walker.symbols:
            notices.append(
                Notice("symbol_font_characters", Severity.WARNING, {"count": walker.symbols})
            )
        if walker.auto_numbering:
            notices.append(Notice("auto_numbering_not_included", Severity.INFO))
        if not any(_has_text(block) for block in walker.blocks):
            notices.append(Notice("empty_document", Severity.INFO))

        return Document(
            metadata=DocumentMetadata(
                file_name=path.name,
                format=self.format,
                size_bytes=len(data),
                title=title,
                author=author,
            ),
            blocks=walker.blocks,
            notices=notices,
            confidence=ExtractionConfidence.STRUCTURED,
        )


def _has_text(block: Block) -> bool:
    if isinstance(block, Table):
        return any(cell.text.strip() for row in block.rows for cell in row)
    return bool(block.text.strip())
