"""Cooperative cancellation shared by parsers and the diff engine."""

from __future__ import annotations

import threading


class OperationCancelled(Exception):
    """Raised inside a long-running operation after the user asked to stop."""


class CancelToken:
    """Thread-safe flag that long loops poll via :meth:`raise_if_cancelled`."""

    def __init__(self) -> None:
        self._event = threading.Event()

    def cancel(self) -> None:
        self._event.set()

    @property
    def cancelled(self) -> bool:
        return self._event.is_set()

    def raise_if_cancelled(self) -> None:
        if self._event.is_set():
            raise OperationCancelled


def check(cancel: CancelToken | None) -> None:
    """Poll ``cancel`` if one was supplied."""
    if cancel is not None:
        cancel.raise_if_cancelled()
