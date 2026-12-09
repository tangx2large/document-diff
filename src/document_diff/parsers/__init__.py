"""Format parsers. Each one is independent and yields the common ``Document``.

Parsers are created on demand so that, for example, comparing two text files
never imports the PDF or DOCX libraries.
"""

from __future__ import annotations

from document_diff.core.models import DocumentFormat
from document_diff.parsers.base import DEFAULT_LIMITS, DocumentError, DocumentParser, Limits

SUPPORTED_EXTENSIONS: dict[str, DocumentFormat] = {
    ".txt": DocumentFormat.TXT,
    ".docx": DocumentFormat.DOCX,
    ".hwpx": DocumentFormat.HWPX,
    ".pdf": DocumentFormat.PDF,
}


def get_parser(document_format: DocumentFormat) -> DocumentParser:
    if document_format is DocumentFormat.TXT:
        from document_diff.parsers.txt import TxtParser

        return TxtParser()
    if document_format is DocumentFormat.DOCX:
        from document_diff.parsers.docx import DocxParser

        return DocxParser()
    if document_format is DocumentFormat.HWPX:
        from document_diff.parsers.hwpx import HwpxParser

        return HwpxParser()
    if document_format is DocumentFormat.PDF:
        from document_diff.parsers.pdf import PdfParser

        return PdfParser()
    raise DocumentError("unsupported_format", extension=str(document_format))


__all__ = [
    "DEFAULT_LIMITS",
    "SUPPORTED_EXTENSIONS",
    "DocumentError",
    "DocumentParser",
    "Limits",
    "get_parser",
]
