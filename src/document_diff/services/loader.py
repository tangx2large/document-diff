"""Validate a path, pick the parser, and return a ``Document``.

Files are opened read-only and never modified. All failures surface as
:class:`~document_diff.parsers.base.DocumentError` with a translatable code.
"""

from __future__ import annotations

import logging
from pathlib import Path

from document_diff.core.cancellation import CancelToken
from document_diff.core.models import Document
from document_diff.parsers import SUPPORTED_EXTENSIONS, get_parser
from document_diff.parsers.base import DEFAULT_LIMITS, DocumentError, Limits

logger = logging.getLogger(__name__)

#: Extensions people commonly try, mapped to a specific explanation.
_KNOWN_UNSUPPORTED = {
    ".hwp": "legacy_hwp",
    ".doc": "legacy_doc",
}


def load_document(
    path: str | Path,
    limits: Limits = DEFAULT_LIMITS,
    cancel: CancelToken | None = None,
) -> Document:
    """Parse ``path`` into the common document model."""
    path = Path(path)
    extension = path.suffix.lower()
    try:
        if not path.exists():
            raise DocumentError("file_not_found")
        if not path.is_file():
            raise DocumentError("not_a_file")
        size = path.stat().st_size
    except OSError as error:
        raise DocumentError("read_error", reason=type(error).__name__) from error

    if extension in _KNOWN_UNSUPPORTED:
        raise DocumentError(_KNOWN_UNSUPPORTED[extension])
    document_format = SUPPORTED_EXTENSIONS.get(extension)
    if document_format is None:
        raise DocumentError("unsupported_format", extension=extension or "(none)")
    if size > limits.max_file_bytes:
        raise DocumentError("file_too_large", size=size, limit=limits.max_file_bytes)

    try:
        return get_parser(document_format).parse(path, limits, cancel)
    except DocumentError as error:
        # Codes and sizes only: never document text, never the full path.
        logger.info("load failed: format=%s code=%s", document_format.value, error.code)
        raise
    except MemoryError as error:
        raise DocumentError("file_too_large", size=size, limit=limits.max_file_bytes) from error
