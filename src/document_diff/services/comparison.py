"""Load two files and compare them."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from document_diff.core.cancellation import CancelToken, check
from document_diff.core.diff_engine import compare_documents
from document_diff.core.models import CompareOptions, ComparisonResult
from document_diff.parsers.base import DEFAULT_LIMITS, DocumentError, Limits
from document_diff.services.loader import load_document

ProgressCallback = Callable[[str, float], None]

#: Stage name -> (start, end) share of the overall progress bar.
_STAGES = {
    "load_old": (0.0, 0.2),
    "load_new": (0.2, 0.4),
    "normalize": (0.4, 0.5),
    "align": (0.5, 0.7),
    "inline": (0.7, 0.95),
    "detect": (0.95, 1.0),
}


def compare_files(
    old_path: str | Path,
    new_path: str | Path,
    options: CompareOptions | None = None,
    *,
    limits: Limits = DEFAULT_LIMITS,
    cancel: CancelToken | None = None,
    progress: ProgressCallback | None = None,
) -> ComparisonResult:
    """Compare two files of any supported (possibly different) formats.

    ``progress`` receives ``(stage, overall_fraction)``; stages are the keys of
    the internal stage table (``load_old``, ``load_new``, ``normalize``,
    ``align``, ``inline``, ``detect``).
    """

    def report(stage: str, fraction: float) -> None:
        if progress is None:
            return
        start, end = _STAGES.get(stage, (0.0, 1.0))
        progress(stage, start + (end - start) * min(max(fraction, 0.0), 1.0))

    documents = []
    for side, path in (("old", old_path), ("new", new_path)):
        report(f"load_{side}", 0.0)
        try:
            documents.append(load_document(path, limits, cancel))
        except DocumentError as error:
            error.side = side  # lets the caller say which file failed
            raise
        check(cancel)
    old_document, new_document = documents
    return compare_documents(old_document, new_document, options, cancel=cancel, progress=report)
