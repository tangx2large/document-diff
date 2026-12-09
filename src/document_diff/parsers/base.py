"""Parser contract, resource limits and the error type shared by all parsers."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path

from document_diff.core.cancellation import CancelToken
from document_diff.core.models import Document, DocumentFormat

MIB = 1024 * 1024


@dataclass(frozen=True, slots=True)
class Limits:
    """Upper bounds that keep a hostile or broken file from exhausting memory."""

    max_file_bytes: int = 200 * MIB
    max_text_file_bytes: int = 50 * MIB
    max_zip_entries: int = 10_000
    max_zip_total_bytes: int = 512 * MIB
    max_zip_member_bytes: int = 128 * MIB
    #: Only enforced for members larger than ``zip_ratio_floor_bytes``.
    max_zip_ratio: int = 200
    zip_ratio_floor_bytes: int = 4 * MIB
    max_pdf_pages: int = 5_000
    max_extracted_chars: int = 30_000_000


DEFAULT_LIMITS = Limits()


class DocumentError(Exception):
    """A document could not be read. ``code`` selects the translated message.

    The exception text contains only the code and parameters such as sizes or
    counts, never document content, so it is safe to log.
    """

    def __init__(self, code: str, **params: object) -> None:
        self.code = code
        self.params = params
        #: "old" or "new" when raised while loading one side of a comparison.
        self.side: str | None = None
        detail = ", ".join(f"{key}={value}" for key, value in params.items())
        super().__init__(f"{code}({detail})" if detail else code)


class DocumentParser(ABC):
    """Turns one file format into the common :class:`Document` model.

    Implementations must not modify the source file, must respect ``limits``,
    and must report anything they could not extract as a ``Notice`` rather than
    dropping it silently.
    """

    format: DocumentFormat
    extensions: tuple[str, ...]

    @abstractmethod
    def parse(
        self,
        path: Path,
        limits: Limits = DEFAULT_LIMITS,
        cancel: CancelToken | None = None,
    ) -> Document:
        """Read ``path``. Raises :class:`DocumentError` on any failure."""
