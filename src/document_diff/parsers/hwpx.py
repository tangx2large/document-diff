"""HWPX (OWPML) parser.

An HWPX file is a ZIP package::

    mimetype                     "application/hwp+zip"
    META-INF/manifest.xml        lists encrypted parts, if any
    Contents/content.hpf         OPF manifest + spine (section order)
    Contents/header.xml          styles
    Contents/section0.xml ...    body: <hs:sec><hp:p><hp:run><hp:t>text

Elements are matched by *local name*, so the parser keeps working across the
namespace revisions Hancom has shipped (``hwpml/2011``, ``hwpml/2016``,
``owpml/2024`` ...). An unrecognised paragraph namespace is still reported.

Anything that is not extracted (pictures, OLE objects, form controls, unknown
elements that contain text) produces a notice. Legacy binary ``.hwp`` is out
of scope and rejected by the loader.
"""

from __future__ import annotations

import re
import zipfile
from pathlib import Path
from typing import Any

from document_diff.core.cancellation import CancelToken, check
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
from document_diff.parsers._xmlsafe import local_name, namespace_of, parse_xml
from document_diff.parsers._zipsafe import OLE_MAGIC, ZIP_MAGIC, open_zip, read_magic, read_member
from document_diff.parsers.base import DEFAULT_LIMITS, DocumentError, DocumentParser, Limits

HWPX_MIMETYPE = "application/hwp+zip"
KNOWN_PARAGRAPH_NAMESPACES = frozenset(
    {
        "http://www.hancom.co.kr/hwpml/2011/paragraph",
        "http://www.hancom.co.kr/hwpml/2016/paragraph",
        "http://www.owpml.org/owpml/2024/paragraph",
    }
)

_SECTION_NAME = re.compile(r"^Contents/section(\d+)\.xml$", re.IGNORECASE)

# Children of <hp:t> that stand for a character.
_INLINE_CHARS = {
    "tab": "\t",
    "lineBreak": "\n",
    "nbSpace": "\xa0",
    "fwSpace": "\u3000",
    "hyphen": "-",
}
# Children of <hp:t> that only mark a range.
_INLINE_MARKS = {"markpenBegin", "markpenEnd", "titleMark"}
_TRACK_MARKS = {"insertBegin", "insertEnd", "deleteBegin", "deleteEnd"}

# Run children with nothing to compare.
_IGNORED_RUN_CHILDREN = {"secPr", "charPr", "linesegarray"}
# <hp:ctrl> children with nothing to compare.
_IGNORED_CONTROLS = {
    "colPr",
    "pageNum",
    "pageNumCtrl",
    "pageHiding",
    "autoNum",
    "newNum",
    "bookmark",
    "fieldBegin",
    "fieldEnd",
    "indexmark",
}
_NOTE_ROLES = {
    "header": Role.HEADER,
    "footer": Role.FOOTER,
    "footNote": Role.FOOTNOTE,
    "endNote": Role.ENDNOTE,
}
# Drawing objects: may carry text in <hp:drawText>.
_SHAPES = {
    "rect",
    "ellipse",
    "arc",
    "polygon",
    "curve",
    "line",
    "connectLine",
    "container",
    "textart",
}
# Objects whose content cannot be compared as text.
_OPAQUE_OBJECTS = {
    "pic": "picture",
    "ole": "ole",
    "chart": "chart",
    "video": "video",
    "btn": "form",
    "radioBtn": "form",
    "checkBtn": "form",
    "comboBox": "form",
    "listBox": "form",
    "edit": "form",
    "scrollBar": "form",
}


def _has_text(element: Any) -> bool:
    return any(local_name(node.tag) == "t" and (node.text or len(node)) for node in element.iter())


class _SectionWalker:
    def __init__(self, cancel: CancelToken | None) -> None:
        self.cancel = cancel
        self.blocks: list[Block] = []
        self.section = 0
        self.part = ""
        self.table_count = 0
        self.tracked_changes = False
        self.hidden_comments = 0
        self.opaque: dict[str, int] = {}
        self.unknown: dict[str, int] = {}
        self.unknown_with_text = 0
        self.shapes_with_text = 0
        self.nested_tables = 0
        self.namespaces: set[str] = set()
        self._paragraphs = 0

    def _location(self, **extra: Any) -> SourceLocation:
        return SourceLocation(
            section=self.section, paragraph=len(self.blocks) + 1, part=self.part, **extra
        )

    def walk_section(self, root: Any, section: int, part: str) -> None:
        self.section = section
        self.part = part
        self.walk_paragraphs(root, Role.BODY)

    def walk_paragraphs(self, container: Any, role: Role) -> None:
        for child in container:
            if local_name(child.tag) == "p":
                self.namespaces.add(namespace_of(child.tag))
                self._paragraph(child, role)

    def _paragraph(self, element: Any, role: Role) -> None:
        self._paragraphs += 1
        if self._paragraphs % 512 == 0:
            check(self.cancel)
        text: list[str] = []
        trailing: list[tuple[str, Any, Role]] = []
        for run in element:
            name = local_name(run.tag)
            if name == "run":
                self._run(run, text, trailing, role)
            elif name not in _IGNORED_RUN_CHILDREN:
                self._unknown(run)
        body = "".join(text)
        # A paragraph that only hosts objects is a container, not a blank line.
        if body or not trailing:
            style = element.get("styleIDRef")
            self.blocks.append(Paragraph(body, self._location(), role, style))
        for kind, node, node_role in trailing:
            if kind == "table":
                self._table(node, node_role)
            elif kind == "equation":
                script = next((c for c in node if local_name(c.tag) == "script"), None)
                value = "".join(script.itertext()) if script is not None else ""
                self.blocks.append(Equation(value, "hwp-script", self._location(), node_role))
            elif kind == "textart":
                self.blocks.append(Paragraph(node.get("text") or "", self._location(), node_role))
            else:
                self.walk_sublists(node, node_role)

    def walk_sublists(self, element: Any, role: Role) -> None:
        """Walk every <hp:subList> below ``element`` (notes, headers, text boxes)."""
        for child in element:
            name = local_name(child.tag)
            if name == "subList":
                self.walk_paragraphs(child, role)
            elif name in ("drawText", "caption"):
                self.walk_sublists(child, role)
            elif name in _SHAPES:
                # Grouped shapes (container) nest further shapes.
                self.walk_sublists(child, role)

    def _run(
        self, run: Any, text: list[str], trailing: list[tuple[str, Any, Role]], role: Role
    ) -> None:
        for child in run:
            name = local_name(child.tag)
            if name == "t":
                self._text(child, text)
            elif name == "tbl":
                trailing.append(("table", child, role))
            elif name == "equation":
                trailing.append(("equation", child, role))
            elif name == "ctrl":
                self._control(child, trailing)
            elif name in _SHAPES:
                if name == "textart" and child.get("text"):
                    # WordArt keeps its string in an attribute.
                    self.shapes_with_text += 1
                    trailing.append(("textart", child, Role.TEXTBOX))
                elif _has_text(child):
                    self.shapes_with_text += 1
                    trailing.append(("sublist", child, Role.TEXTBOX))
                else:
                    self.opaque["shape"] = self.opaque.get("shape", 0) + 1
            elif name in _OPAQUE_OBJECTS:
                kind = _OPAQUE_OBJECTS[name]
                self.opaque[kind] = self.opaque.get(kind, 0) + 1
                # Captions are real text even when the object itself is opaque.
                if _has_text(child):
                    trailing.append(("sublist", child, Role.TEXTBOX))
            elif name == "compose":
                # Overlaid characters: compared as their plain sequence.
                text.append(child.get("composeText") or "")
            elif name == "dutmal":
                main = next((c for c in child if local_name(c.tag) == "mainText"), None)
                sub = next((c for c in child if local_name(c.tag) == "subText"), None)
                if main is not None:
                    text.append("".join(main.itertext()))
                if sub is not None and "".join(sub.itertext()):
                    text.append("(" + "".join(sub.itertext()) + ")")
            elif name not in _IGNORED_RUN_CHILDREN:
                self._unknown(child)

    def _text(self, element: Any, text: list[str]) -> None:
        if element.text:
            text.append(element.text)
        for child in element:
            name = local_name(child.tag)
            if name in _INLINE_CHARS:
                text.append(_INLINE_CHARS[name])
            elif name in _TRACK_MARKS:
                self.tracked_changes = True
            elif name not in _INLINE_MARKS:
                self._unknown(child)
            if child.tail:
                text.append(child.tail)

    def _control(self, element: Any, trailing: list[tuple[str, Any, Role]]) -> None:
        for child in element:
            name = local_name(child.tag)
            if name in _NOTE_ROLES:
                trailing.append(("sublist", child, _NOTE_ROLES[name]))
            elif name == "hiddenComment":
                self.hidden_comments += 1
            elif name not in _IGNORED_CONTROLS:
                self._unknown(child)

    def _unknown(self, element: Any) -> None:
        name = local_name(element.tag)
        if not name:
            return
        self.unknown[name] = self.unknown.get(name, 0) + 1
        if _has_text(element):
            self.unknown_with_text += 1

    def _table(self, element: Any, role: Role) -> None:
        self.table_count += 1
        location = self._location(table=self.table_count)
        rows: list[list[TableCell]] = []
        for row in element:
            if local_name(row.tag) != "tr":
                continue
            cells: list[TableCell] = []
            for cell in row:
                if local_name(cell.tag) != "tc":
                    continue
                cells.append(self._cell(cell, role))
            rows.append(cells)
        self.blocks.append(Table(rows, location, role))
        # A table caption lives beside the rows.
        for child in element:
            if local_name(child.tag) == "caption":
                self.walk_sublists(child, role)

    def _cell(self, element: Any, role: Role) -> TableCell:
        outer = self.blocks
        self.blocks = []
        try:
            self.walk_sublists(element, role)
            inner = self.blocks
        finally:
            self.blocks = outer
        parts: list[str] = []
        for block in inner:
            if isinstance(block, Table):
                self.nested_tables += 1
                parts.extend(table_row_text(row) for row in block.rows)
            else:
                parts.append(block.text)
        row_span = col_span = 1
        for child in element:
            if local_name(child.tag) == "cellSpan":
                col_span = _positive_int(child.get("colSpan"))
                row_span = _positive_int(child.get("rowSpan"))
        return TableCell("\n".join(parts).strip("\n"), row_span=row_span, col_span=col_span)


def _positive_int(value: str | None) -> int:
    return int(value) if value and value.isdigit() and int(value) > 0 else 1


def _section_names(archive: zipfile.ZipFile, limits: Limits) -> list[str]:
    """Section parts in reading order: the OPF spine if usable, else by number."""
    names = set(archive.namelist())
    ordered: list[str] = []
    if "Contents/content.hpf" in names:
        try:
            root = parse_xml(read_member(archive, "Contents/content.hpf", limits))
        except DocumentError as error:
            if error.code == "unsafe_xml":
                raise
            root = None
        if root is not None:
            items: dict[str, str] = {}
            spine: list[str] = []
            for node in root.iter():
                name = local_name(node.tag)
                if name == "item" and node.get("id") and node.get("href"):
                    items[node.get("id")] = node.get("href")
                elif name == "itemref" and node.get("idref"):
                    spine.append(node.get("idref"))
            for reference in spine:
                href = items.get(reference, "")
                if href in names and _SECTION_NAME.match(href) and href not in ordered:
                    ordered.append(href)
    numbered = sorted(
        (name for name in names if _SECTION_NAME.match(name)),
        key=lambda name: int(_SECTION_NAME.match(name).group(1)),  # type: ignore[union-attr]
    )
    # Never lose a section just because the spine did not mention it.
    ordered.extend(name for name in numbered if name not in ordered)
    return ordered


def _metadata(archive: zipfile.ZipFile, limits: Limits) -> tuple[str | None, str | None]:
    if "Contents/content.hpf" not in archive.namelist():
        return None, None
    try:
        root = parse_xml(read_member(archive, "Contents/content.hpf", limits))
    except DocumentError:
        return None, None
    title = author = None
    for node in root.iter():
        name = local_name(node.tag)
        if name == "title" and node.text:
            title = node.text.strip() or None
        elif name == "meta" and node.get("name") == "creator" and node.text:
            author = node.text.strip() or None
    return title, author


def _is_encrypted(archive: zipfile.ZipFile, limits: Limits) -> bool:
    if "META-INF/manifest.xml" not in archive.namelist():
        return False
    root = parse_xml(read_member(archive, "META-INF/manifest.xml", limits))
    return any(local_name(node.tag) == "encryption-data" for node in root.iter())


class HwpxParser(DocumentParser):
    format = DocumentFormat.HWPX
    extensions = (".hwpx",)

    def parse(
        self,
        path: Path,
        limits: Limits = DEFAULT_LIMITS,
        cancel: CancelToken | None = None,
    ) -> Document:
        magic = read_magic(path)
        if magic.startswith(OLE_MAGIC):
            # A binary .hwp renamed to .hwpx.
            raise DocumentError("legacy_hwp")
        if not magic.startswith(ZIP_MAGIC):
            raise DocumentError("corrupted")

        archive = open_zip(path, limits)
        try:
            names = set(archive.namelist())
            if "mimetype" in names:
                mimetype = read_member(archive, "mimetype", limits).decode("ascii", "replace")
                if mimetype.strip() != HWPX_MIMETYPE:
                    raise DocumentError("not_hwpx")
            if _is_encrypted(archive, limits):
                raise DocumentError("encrypted")
            sections = _section_names(archive, limits)
            if not sections:
                raise DocumentError("not_hwpx" if "mimetype" not in names else "corrupted")

            walker = _SectionWalker(cancel)
            total_chars = 0
            for number, name in enumerate(sections, start=1):
                check(cancel)
                root = parse_xml(read_member(archive, name, limits))
                before = len(walker.blocks)
                walker.walk_section(root, number, name)
                for block in walker.blocks[before:]:
                    if not isinstance(block, Table):
                        total_chars += len(block.text)
                if total_chars > limits.max_extracted_chars:
                    raise DocumentError("too_much_text", limit=limits.max_extracted_chars)
            title, author = _metadata(archive, limits)
            size = path.stat().st_size
        except OSError as error:
            raise DocumentError("read_error", reason=type(error).__name__) from error
        finally:
            archive.close()

        notices: list[Notice] = []
        unknown_namespaces = sorted(walker.namespaces - KNOWN_PARAGRAPH_NAMESPACES - {""})
        if unknown_namespaces:
            notices.append(
                Notice(
                    "hwpx_unknown_namespace",
                    Severity.WARNING,
                    {"namespaces": ", ".join(unknown_namespaces)},
                )
            )
        if walker.tracked_changes:
            notices.append(Notice("hwpx_tracked_changes_included", Severity.WARNING))
        for kind, count in sorted(walker.opaque.items()):
            notices.append(
                Notice("object_not_compared", Severity.WARNING, {"kind": kind, "count": count})
            )
        if walker.shapes_with_text:
            notices.append(
                Notice("textboxes_out_of_flow", Severity.INFO, {"count": walker.shapes_with_text})
            )
        if walker.nested_tables:
            notices.append(
                Notice("nested_tables_flattened", Severity.INFO, {"count": walker.nested_tables})
            )
        if walker.hidden_comments:
            notices.append(Notice("comments_not_compared", Severity.INFO))
        if walker.unknown:
            names_text = ", ".join(sorted(walker.unknown)[:12])
            notices.append(
                Notice(
                    "unknown_elements",
                    Severity.WARNING if walker.unknown_with_text else Severity.INFO,
                    {
                        "names": names_text,
                        "count": sum(walker.unknown.values()),
                        "with_text": walker.unknown_with_text,
                    },
                )
            )
        if not any(_block_has_text(block) for block in walker.blocks):
            notices.append(Notice("empty_document", Severity.INFO))

        return Document(
            metadata=DocumentMetadata(
                file_name=path.name,
                format=self.format,
                size_bytes=size,
                title=title,
                author=author,
                section_count=len(sections),
            ),
            blocks=walker.blocks,
            notices=notices,
            confidence=ExtractionConfidence.STRUCTURED,
        )


def _block_has_text(block: Block) -> bool:
    if isinstance(block, Table):
        return any(cell.text.strip() for row in block.rows for cell in row)
    return bool(block.text.strip())
