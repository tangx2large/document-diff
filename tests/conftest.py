"""Shared test helpers. All documents are synthetic (see fixtures/builders.py)."""

from __future__ import annotations

import os

import pytest

# GUI tests must not need a display or touch the real user profile.
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from document_diff.core.diff_engine import compare_documents
from document_diff.core.models import (
    CompareOptions,
    ComparisonResult,
    Document,
    DocumentFormat,
    DocumentMetadata,
    Paragraph,
    SourceLocation,
)


def make_document(paragraphs: list[str], name: str = "doc.txt") -> Document:
    """A document whose blocks are exactly ``paragraphs``."""
    return Document(
        metadata=DocumentMetadata(file_name=name, format=DocumentFormat.TXT),
        blocks=[
            Paragraph(text, SourceLocation(paragraph=i, line=i))
            for i, text in enumerate(paragraphs, start=1)
        ],
    )


def diff(old: list[str], new: list[str], **options: object) -> ComparisonResult:
    return compare_documents(
        make_document(old, "old.txt"), make_document(new, "new.txt"), CompareOptions(**options)
    )


def kinds(result: ComparisonResult) -> list[str]:
    """Change kinds in order, e.g. ``["unchanged", "modified", "added"]``."""
    return [entry.display_kind for entry in result.entries]


def changed(segments) -> list[str]:
    return [segment.text for segment in segments if segment.changed]


@pytest.fixture(scope="session")
def qapp():
    QtWidgets = pytest.importorskip("PySide6.QtWidgets")
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    yield app
