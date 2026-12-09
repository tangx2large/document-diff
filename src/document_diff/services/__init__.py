"""Application services: the single entry point shared by the GUI and the CLI."""

from document_diff.services.comparison import compare_files
from document_diff.services.loader import load_document

__all__ = ["compare_files", "load_document"]
