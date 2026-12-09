"""PDF text parser (pypdf).

PDF stores positioned glyphs, not paragraphs, so everything here is a
reconstruction: lines come from pypdf's text extraction, and paragraph breaks
are inferred from vertical gaps between lines. Every PDF therefore carries a
"heuristic extraction" notice, and tables are not recognised as tables.

Scanned PDFs (pages that are only images) have no text layer. They are
rejected with a specific error instead of being compared as empty documents.
"""

from __future__ import annotations

import itertools
import unicodedata
from pathlib import Path
from typing import Any

from document_diff.core.cancellation import CancelToken, OperationCancelled, check
from document_diff.core.models import (
    Block,
    Document,
    DocumentFormat,
    DocumentMetadata,
    ExtractionConfidence,
    Notice,
    Paragraph,
    Severity,
    SourceLocation,
)
from document_diff.parsers.base import DEFAULT_LIMITS, DocumentError, DocumentParser, Limits

#: A gap this many times the smallest line pitch on the page ends a paragraph.
PARAGRAPH_GAP_FACTOR = 1.3
#: A line at least this share of the widest line is treated as wrapped.
WRAPPED_LINE_SHARE = 0.8
#: The widest line must span this share of the page for wrapping to be assumed.
MIN_WRAP_PAGE_SHARE = 0.5
#: Fallback when font sizes are unknown: the widest line must be this many ems.
MIN_WRAP_EMS = 30.0
#: Font sizes at or below this are treated as "unknown" (scaled elsewhere).
MIN_FONT_SIZE = 2.0
_MAX_LISTED_PAGES = 20


def _page_lines(page: Any) -> list[tuple[str, float | None, float | None]]:
    """Extract ``(line_text, baseline_y, font_size)`` for one page.

    pypdf calls the visitor once per emitted fragment; fragments concatenate to
    exactly the extracted text, so splitting on newlines while remembering the
    first seen baseline gives each line its vertical position.
    """
    lines: list[tuple[str, float | None, float | None]] = []
    current: list[str] = []
    state: list[float | None] = [None, None]  # baseline y, font size

    def visitor(text: str, cm: Any, tm: Any, _font: Any, size: Any) -> None:
        if not text:
            return
        y: float | None = None
        scaled: float | None = None
        try:
            y = float(cm[1]) * float(tm[4]) + float(cm[3]) * float(tm[5]) + float(cm[5])
            # Effective size: the Tf size times the vertical scale of both matrices.
            scaled = abs(float(size) * float(tm[3]) * float(cm[3]))
        except (TypeError, ValueError, IndexError):
            y = scaled = None
        pieces = text.split("\n")
        for index, piece in enumerate(pieces):
            if index > 0:
                lines.append(("".join(current), state[0], state[1]))
                current.clear()
                state[0] = state[1] = None
            if piece:
                if state[0] is None and piece.strip():
                    state[0], state[1] = y, scaled
                current.append(piece)

    page.extract_text(visitor_text=visitor)
    if current:
        lines.append(("".join(current), state[0], state[1]))
    return [(text.rstrip(), y, size) for text, y, size in lines]


def _em_length(text: str) -> float:
    """Rough rendered width of ``text`` in em units (no font metrics needed)."""
    width = 0.0
    for char in text:
        if char == " ":
            width += 0.3
        elif unicodedata.east_asian_width(char) in "WF":
            width += 1.0
        else:
            width += 0.55
    return width


def _group_paragraphs(
    lines: list[tuple[str, float | None, float | None]], page_width: float | None
) -> list[str]:
    """Join lines into paragraphs.

    A line continues into the next one only if it looks *wrapped*: it is about
    as wide as the widest lines on the page, those lines span a good part of
    the page, and the next line follows at the normal line pitch. Short lines
    (headings, list items, the last line of a paragraph) and larger vertical
    gaps end the paragraph. When in doubt lines stay separate, which keeps the
    comparison line-accurate rather than merging unrelated text.
    """
    content = [(text, y, size) for text, y, size in lines if text.strip()]
    if not content:
        return []

    widths: list[float] = []
    for text, _y, size in content:
        scale = size if size and size > MIN_FONT_SIZE else None
        widths.append(_em_length(text) * (scale or 1.0))
    sizes_known = all(size and size > MIN_FONT_SIZE for _t, _y, size in content)
    reference = max(widths)
    if sizes_known and page_width:
        wraps_possible = reference >= page_width * MIN_WRAP_PAGE_SHARE
    else:
        wraps_possible = reference >= MIN_WRAP_EMS

    gaps = [
        upper[1] - lower[1]
        for upper, lower in itertools.pairwise(content)
        if upper[1] is not None and lower[1] is not None and upper[1] > lower[1]
    ]
    pitch = min(gaps) if gaps else None

    paragraphs: list[str] = []
    current = [content[0][0]]
    for index in range(1, len(content)):
        text, y, _size = content[index]
        previous_y = content[index - 1][1]
        wrapped = wraps_possible and widths[index - 1] >= reference * WRAPPED_LINE_SHARE
        if wrapped and pitch and y is not None and previous_y is not None:
            gap = previous_y - y
            # A jump back up the page (new column) or a wide gap ends the paragraph.
            wrapped = 0 < gap <= pitch * PARAGRAPH_GAP_FACTOR
        if wrapped:
            current.append(text)
        else:
            paragraphs.append("\n".join(current))
            current = [text]
    paragraphs.append("\n".join(current))
    return paragraphs


def _page_width(page: Any) -> float | None:
    try:
        box = page.mediabox
        width, height = float(box.width), float(box.height)
        rotation = int(page.get("/Rotate") or 0) % 180
    except Exception:
        return None
    return (height if rotation else width) or None


def _page_has_images(page: Any) -> bool:
    try:
        resources = page.get("/Resources")
        if resources is None:
            return False
        xobjects = resources.get_object().get("/XObject")
        if xobjects is None:
            return False
        for reference in xobjects.get_object().values():
            if reference.get_object().get("/Subtype") == "/Image":
                return True
    except Exception:
        return False
    return False


class PdfParser(DocumentParser):
    format = DocumentFormat.PDF
    extensions = (".pdf",)

    def parse(
        self,
        path: Path,
        limits: Limits = DEFAULT_LIMITS,
        cancel: CancelToken | None = None,
    ) -> Document:
        from pypdf import PdfReader  # imported lazily: only needed for this format
        from pypdf.errors import DependencyError, FileNotDecryptedError, PyPdfError

        try:
            size = path.stat().st_size
            reader = PdfReader(str(path), strict=False)
            if reader.is_encrypted:
                try:
                    opened = reader.decrypt("")
                except (DependencyError, NotImplementedError) as error:
                    raise DocumentError("encrypted") from error
                if not opened:
                    raise DocumentError("encrypted")
            page_count = len(reader.pages)
        except DocumentError:
            raise
        except FileNotDecryptedError as error:
            raise DocumentError("encrypted") from error
        except OSError as error:
            raise DocumentError("read_error", reason=type(error).__name__) from error
        except (PyPdfError, ValueError, KeyError, TypeError, RecursionError) as error:
            raise DocumentError("corrupted", reason=type(error).__name__) from error

        if page_count == 0:
            raise DocumentError("corrupted", reason="no_pages")
        if page_count > limits.max_pdf_pages:
            raise DocumentError("too_many_pages", pages=page_count, limit=limits.max_pdf_pages)

        blocks: list[Block] = []
        empty_pages: list[int] = []
        image_only_pages: list[int] = []
        failed_pages: list[int] = []
        total_chars = 0
        for number in range(1, page_count + 1):
            check(cancel)
            try:
                page = reader.pages[number - 1]
                lines = _page_lines(page)
            except OperationCancelled:
                raise
            except FileNotDecryptedError as error:
                raise DocumentError("encrypted") from error
            except Exception:
                failed_pages.append(number)
                continue
            paragraphs = _group_paragraphs(lines, _page_width(page))
            if not paragraphs:
                if _page_has_images(page):
                    image_only_pages.append(number)
                else:
                    empty_pages.append(number)
                continue
            for text in paragraphs:
                total_chars += len(text)
                blocks.append(
                    Paragraph(text, SourceLocation(page=number, paragraph=len(blocks) + 1))
                )
            if total_chars > limits.max_extracted_chars:
                raise DocumentError("too_much_text", limit=limits.max_extracted_chars)

        if not blocks:
            if failed_pages and len(failed_pages) == page_count:
                raise DocumentError("corrupted", reason="no_page_readable")
            # No text layer anywhere: a scan, or a document made only of drawings.
            raise DocumentError("scanned_pdf", pages=page_count)

        notices: list[Notice] = [Notice("pdf_heuristic_extraction", Severity.INFO)]
        if image_only_pages:
            notices.append(
                Notice(
                    "pdf_pages_without_text",
                    Severity.WARNING,
                    {"pages": _format_pages(image_only_pages), "count": len(image_only_pages)},
                )
            )
        if failed_pages:
            notices.append(
                Notice(
                    "pdf_pages_failed",
                    Severity.WARNING,
                    {"pages": _format_pages(failed_pages), "count": len(failed_pages)},
                )
            )

        title = author = None
        try:
            info = reader.metadata
            if info is not None:
                title = str(info.title) if info.title else None
                author = str(info.author) if info.author else None
        except Exception:  # noqa: S110 - metadata is optional
            pass

        return Document(
            metadata=DocumentMetadata(
                file_name=path.name,
                format=self.format,
                size_bytes=size,
                title=title,
                author=author,
                page_count=page_count,
            ),
            blocks=blocks,
            notices=notices,
            confidence=ExtractionConfidence.HEURISTIC,
        )


def _format_pages(pages: list[int]) -> str:
    shown = ", ".join(str(page) for page in pages[:_MAX_LISTED_PAGES])
    return shown + (", …" if len(pages) > _MAX_LISTED_PAGES else "")
