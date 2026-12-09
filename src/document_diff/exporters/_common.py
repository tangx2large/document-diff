"""Shared helpers for report writers."""

from __future__ import annotations

import contextlib
import os
import tempfile
from collections.abc import Iterable
from pathlib import Path

from document_diff.parsers.base import DocumentError

#: Markers that distinguish change types without relying on colour.
SYMBOLS = {
    "added": "+",
    "deleted": "−",
    "modified": "~",
    "moved": "↔",
    "unchanged": "=",
}


def _same_file(left: Path, right: Path) -> bool:
    try:
        if left.exists() and right.exists():
            return os.path.samefile(left, right)
        return left.resolve() == right.resolve()
    except OSError:
        return False


def write_text_atomic(path: str | Path, text: str, protected: Iterable[str | Path] = ()) -> Path:
    """Write ``text`` to ``path`` without ever leaving a half-written file.

    The data goes to a temporary file in the destination folder and is then
    renamed over the target. ``protected`` lists files that must never be
    overwritten (the documents being compared).
    """
    target = Path(path)
    for item in protected:
        if _same_file(target, Path(item)):
            raise DocumentError("output_is_input")
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        handle = tempfile.NamedTemporaryFile(  # noqa: SIM115 - closed explicitly below
            "w",
            encoding="utf-8",
            newline="\n",
            dir=target.parent,
            prefix=f".{target.name}.",
            suffix=".tmp",
            delete=False,
        )
        temporary = Path(handle.name)
        try:
            with handle:
                handle.write(text)
            os.replace(temporary, target)
        except BaseException:
            with contextlib.suppress(OSError):
                temporary.unlink()
            raise
    except OSError as error:
        raise DocumentError("write_error", reason=type(error).__name__) from error
    return target
