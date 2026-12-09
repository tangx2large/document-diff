"""Background comparison so the window never freezes."""

from __future__ import annotations

import logging
import time

from PySide6.QtCore import QObject, Signal, Slot

from document_diff.core.cancellation import CancelToken, OperationCancelled
from document_diff.core.models import CompareOptions
from document_diff.parsers.base import DocumentError
from document_diff.services.comparison import compare_files

logger = logging.getLogger(__name__)

_PROGRESS_INTERVAL = 0.05


class CompareWorker(QObject):
    """Runs one comparison on a worker thread and reports through signals."""

    progress = Signal(str, float)
    finished = Signal(object)  # ComparisonResult
    failed = Signal(str, dict, str)  # error code, params, side ("old"/"new"/"")
    cancelled = Signal()
    crashed = Signal(str)  # exception type name only

    def __init__(self, old_path: str, new_path: str, options: CompareOptions) -> None:
        super().__init__()
        self._old_path = old_path
        self._new_path = new_path
        self._options = options
        self._token = CancelToken()
        self._last_emit = 0.0
        self._last_stage = ""

    def cancel(self) -> None:
        """Thread-safe: may be called from the GUI thread."""
        self._token.cancel()

    def _on_progress(self, stage: str, fraction: float) -> None:
        now = time.monotonic()
        if stage != self._last_stage or now - self._last_emit >= _PROGRESS_INTERVAL:
            self._last_stage = stage
            self._last_emit = now
            self.progress.emit(stage, fraction)

    @Slot()
    def run(self) -> None:
        try:
            result = compare_files(
                self._old_path,
                self._new_path,
                self._options,
                cancel=self._token,
                progress=self._on_progress,
            )
        except OperationCancelled:
            self.cancelled.emit()
        except DocumentError as error:
            self.failed.emit(error.code, dict(error.params), error.side or "")
        except Exception as error:
            # Type name only: an exception message could quote document text.
            logger.error("comparison crashed: %s", type(error).__name__)
            self.crashed.emit(type(error).__name__)
        else:
            self.finished.emit(result)
