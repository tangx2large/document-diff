"""Command-line interface: compare two documents without the GUI.

Exit status follows ``diff``: 0 when the documents are the same under the
chosen options, 1 when they differ, 2 when something went wrong.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from document_diff import __version__
from document_diff.core.models import CompareOptions, Granularity
from document_diff.exporters import export_html, export_json
from document_diff.exporters._common import SYMBOLS
from document_diff.i18n import DEFAULT_LANGUAGE, LANGUAGES, Translator
from document_diff.parsers.base import DocumentError
from document_diff.services.comparison import compare_files


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="document-diff-cli",
        description="Compare two documents (PDF, DOCX, HWPX, TXT) locally.",
    )
    parser.add_argument("old", help="original document")
    parser.add_argument("new", help="revised document")
    parser.add_argument("--html", metavar="FILE", help="write an HTML report")
    parser.add_argument("--json", metavar="FILE", help="write a JSON report")
    parser.add_argument("-w", "--ignore-whitespace", action="store_true")
    parser.add_argument("-b", "--ignore-line-breaks", action="store_true")
    parser.add_argument("-i", "--ignore-case", action="store_true")
    parser.add_argument(
        "--no-nfc", action="store_true", help="do not apply Unicode NFC normalisation"
    )
    parser.add_argument(
        "-g",
        "--granularity",
        choices=[g.value for g in Granularity],
        default=Granularity.WORD.value,
    )
    parser.add_argument("--lang", choices=sorted(LANGUAGES), default=DEFAULT_LANGUAGE)
    parser.add_argument("-q", "--quiet", action="store_true", help="print nothing; use exit status")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            reconfigure(encoding="utf-8", errors="replace")

    arguments = build_parser().parse_args(argv)
    translator = Translator(arguments.lang)
    tr = translator.tr
    options = CompareOptions(
        ignore_whitespace=arguments.ignore_whitespace,
        ignore_line_breaks=arguments.ignore_line_breaks,
        ignore_case=arguments.ignore_case,
        unicode_nfc=not arguments.no_nfc,
        granularity=Granularity(arguments.granularity),
    )
    protected = (arguments.old, arguments.new)
    try:
        result = compare_files(arguments.old, arguments.new, options)
        if arguments.html:
            export_html(result, arguments.html, language=translator.language, protected=protected)
        if arguments.json:
            export_json(result, arguments.json, language=translator.language, protected=protected)
    except DocumentError as error:
        path = {"old": arguments.old, "new": arguments.new}.get(error.side or "")
        prefix = f"{tr('common.error')}: " + (f"{Path(path).name}: " if path else "")
        print(prefix + translator.error(error.code, error.params), file=sys.stderr)
        return 2

    summary = result.summary
    if not arguments.quiet:
        for kind, count in (
            ("added", summary.added),
            ("deleted", summary.deleted),
            ("modified", summary.modified),
            ("moved", summary.moved),
            ("unchanged", summary.unchanged),
        ):
            print(f"{SYMBOLS[kind]} {tr('change.' + kind)}: {count}")
        print(f"! {tr('report.significant')}: {summary.significant}")
        for change in result.significant_changes:
            category = tr("category." + change.category.value)
            print(f"  [{category}] {change.old_value or '∅'} → {change.new_value or '∅'}")
        notices = [*result.old_notices, *result.new_notices, *result.engine_notices]
        for notice in notices:
            severity = tr("severity." + notice.severity.value)
            print(f"({severity}) {translator.notice(notice)}", file=sys.stderr)
    return 1 if summary.has_changes else 0


if __name__ == "__main__":
    raise SystemExit(main())
