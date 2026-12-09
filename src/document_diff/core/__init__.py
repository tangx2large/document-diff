"""GUI-independent comparison engine.

Nothing in this package imports Qt, touches the file system, or knows about
file formats. Input is :class:`~document_diff.core.models.Document`, output is
:class:`~document_diff.core.models.ComparisonResult`.
"""

from document_diff.core.cancellation import CancelToken, OperationCancelled
from document_diff.core.diff_engine import compare_documents
from document_diff.core.models import (
    ChangeType,
    CompareOptions,
    ComparisonResult,
    Document,
    Granularity,
)

__all__ = [
    "CancelToken",
    "ChangeType",
    "CompareOptions",
    "ComparisonResult",
    "Document",
    "Granularity",
    "OperationCancelled",
    "compare_documents",
]
