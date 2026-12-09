"""Plain-text parser.

Paragraph model: consecutive non-blank lines form one paragraph (joined with
``\\n``); every blank line becomes its own empty paragraph so that an exact
comparison can still see blank lines added or removed.
"""

from __future__ import annotations

import codecs
import re
from pathlib import Path

from document_diff.core.cancellation import CancelToken, check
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

_LINE_SPLIT = re.compile(r"\r\n|\r|\n")
_BOMS = (
    (codecs.BOM_UTF8, "utf-8-sig"),
    (codecs.BOM_UTF32_LE, "utf-32"),
    (codecs.BOM_UTF32_BE, "utf-32"),
    (codecs.BOM_UTF16_LE, "utf-16"),
    (codecs.BOM_UTF16_BE, "utf-16"),
)
#: Tried in order after UTF-8. CP949 is the usual legacy encoding of Korean text.
_FALLBACK_ENCODINGS = ("cp949",)


def decode_text(data: bytes) -> tuple[str, str, bool]:
    """Decode bytes as ``(text, encoding, is_certain)``.

    Raises ``DocumentError("binary_file")`` for data that is clearly not text.
    """
    for bom, encoding in _BOMS:
        if data.startswith(bom):
            try:
                return data.decode(encoding), encoding, True
            except UnicodeDecodeError as error:
                raise DocumentError("corrupted", reason="encoding") from error
    if b"\x00" in data:
        raise DocumentError("binary_file")
    try:
        return data.decode("utf-8"), "utf-8", True
    except UnicodeDecodeError:
        pass
    for encoding in _FALLBACK_ENCODINGS:
        try:
            return data.decode(encoding), encoding, False
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace"), "utf-8", False


class TxtParser(DocumentParser):
    format = DocumentFormat.TXT
    extensions = (".txt",)

    def parse(
        self,
        path: Path,
        limits: Limits = DEFAULT_LIMITS,
        cancel: CancelToken | None = None,
    ) -> Document:
        try:
            size = path.stat().st_size
            if size > limits.max_text_file_bytes:
                raise DocumentError("file_too_large", size=size, limit=limits.max_text_file_bytes)
            data = path.read_bytes()
        except OSError as error:
            raise DocumentError("read_error", reason=type(error).__name__) from error

        text, encoding, certain = decode_text(data)
        notices: list[Notice] = []
        if not certain:
            if "�" in text:
                notices.append(Notice("encoding_replaced", Severity.WARNING))
            else:
                notices.append(Notice("encoding_guessed", Severity.INFO, {"encoding": encoding}))

        blocks: list[Block] = []
        if text:
            lines = _LINE_SPLIT.split(text)
            if lines and lines[-1] == "":
                lines.pop()  # a trailing newline does not start another line
            group: list[str] = []
            group_start = 1

            def flush() -> None:
                if group:
                    blocks.append(
                        Paragraph(
                            "\n".join(group),
                            SourceLocation(paragraph=len(blocks) + 1, line=group_start),
                        )
                    )
                    group.clear()

            for number, line in enumerate(lines, start=1):
                if number % 4096 == 0:
                    check(cancel)
                if line.strip():
                    if not group:
                        group_start = number
                    group.append(line)
                else:
                    flush()
                    blocks.append(
                        Paragraph(line, SourceLocation(paragraph=len(blocks) + 1, line=number))
                    )
            flush()
        if not any(isinstance(b, Paragraph) and b.text.strip() for b in blocks):
            notices.append(Notice("empty_document", Severity.INFO))

        return Document(
            metadata=DocumentMetadata(
                file_name=path.name, format=self.format, size_bytes=size, encoding=encoding
            ),
            blocks=blocks,
            notices=notices,
            confidence=ExtractionConfidence.EXACT,
        )
