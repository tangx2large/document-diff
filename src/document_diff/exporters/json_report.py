"""Machine-readable JSON report."""

from __future__ import annotations

import json
from collections.abc import Iterable
from dataclasses import asdict
from pathlib import Path
from typing import Any

from document_diff import __version__
from document_diff.core.models import (
    ChangeType,
    ComparisonResult,
    ComparisonUnit,
    DocumentMetadata,
    Notice,
    Segment,
)
from document_diff.exporters._common import write_text_atomic
from document_diff.i18n import DEFAULT_LANGUAGE, Translator

SCHEMA_VERSION = 1


def _metadata(metadata: DocumentMetadata, confidence: str) -> dict[str, Any]:
    # Title/author are left out: reports identify documents by file name only.
    return {
        "file_name": metadata.file_name,
        "format": metadata.format.value,
        "size_bytes": metadata.size_bytes,
        "page_count": metadata.page_count,
        "section_count": metadata.section_count,
        "encoding": metadata.encoding,
        "extraction_confidence": confidence,
    }


def _unit(unit: ComparisonUnit | None, segments: tuple[Segment, ...]) -> dict[str, Any] | None:
    if unit is None:
        return None
    location = {key: value for key, value in asdict(unit.location).items() if value is not None}
    data: dict[str, Any] = {
        "text": unit.text,
        "kind": unit.kind.value,
        "role": unit.role.value,
        "location": location,
    }
    if segments:
        data["segments"] = [{"text": s.text, "changed": s.changed} for s in segments]
    return data


def _notices(notices: Iterable[Notice], translator: Translator) -> list[dict[str, Any]]:
    return [
        {
            "code": notice.code,
            "severity": notice.severity.value,
            "params": dict(notice.params),
            "message": translator.notice(notice),
        }
        for notice in notices
    ]


def result_to_dict(
    result: ComparisonResult,
    *,
    language: str = DEFAULT_LANGUAGE,
    include_unchanged: bool = False,
) -> dict[str, Any]:
    """Convert a comparison result into plain JSON-serialisable data."""
    translator = Translator(language)
    changes = [
        {
            "index": entry.index,
            "type": entry.type.value,
            "moved": entry.is_moved,
            "move_id": entry.move_id,
            "similarity": None if entry.similarity is None else round(entry.similarity, 4),
            "old": _unit(entry.old, entry.old_segments),
            "new": _unit(entry.new, entry.new_segments),
        }
        for entry in result.entries
        if include_unchanged or entry.type is not ChangeType.UNCHANGED
    ]
    options = result.options
    return {
        "schema_version": SCHEMA_VERSION,
        "generator": {"name": "Document Diff", "version": __version__},
        "created_at": result.created_at.isoformat(timespec="seconds"),
        "language": translator.language,
        "documents": {
            "old": _metadata(result.old_metadata, result.old_confidence.value),
            "new": _metadata(result.new_metadata, result.new_confidence.value),
        },
        "options": {
            "ignore_whitespace": options.ignore_whitespace,
            "ignore_line_breaks": options.ignore_line_breaks,
            "ignore_case": options.ignore_case,
            "unicode_nfc": options.unicode_nfc,
            "granularity": options.granularity.value,
            "detect_moves": options.detect_moves,
        },
        "summary": {
            "added": result.summary.added,
            "deleted": result.summary.deleted,
            "modified": result.summary.modified,
            "unchanged": result.summary.unchanged,
            "moved": result.summary.moved,
            "significant": result.summary.significant,
            "identical": not result.summary.has_changes,
        },
        "significant_changes": [
            {
                "entry_index": change.entry_index,
                "category": change.category.value,
                "type": change.type.value,
                "old_value": change.old_value,
                "new_value": change.new_value,
            }
            for change in result.significant_changes
        ],
        "changes": changes,
        "notices": {
            "old": _notices(result.old_notices, translator),
            "new": _notices(result.new_notices, translator),
            "comparison": _notices(result.engine_notices, translator),
        },
    }


def render_json(result: ComparisonResult, *, language: str = DEFAULT_LANGUAGE) -> str:
    return json.dumps(result_to_dict(result, language=language), ensure_ascii=False, indent=2)


def export_json(
    result: ComparisonResult,
    path: str | Path,
    *,
    language: str = DEFAULT_LANGUAGE,
    protected: Iterable[str | Path] = (),
) -> Path:
    """Write the JSON report; ``protected`` are source files never to overwrite."""
    return write_text_atomic(path, render_json(result, language=language) + "\n", protected)
