"""Self-contained HTML report.

The file has no scripts and loads nothing from the network; a Content Security
Policy enforces that even if it is opened from a hostile location. Every piece
of text that came from a document, a file name or a notice parameter passes
through :func:`html.escape` before it is placed in the page.
"""

from __future__ import annotations

from collections.abc import Iterable
from html import escape
from pathlib import Path

from document_diff import __version__
from document_diff.core.models import (
    ChangeType,
    ComparisonResult,
    ComparisonUnit,
    DiffEntry,
    DocumentMetadata,
    Notice,
    Segment,
    Severity,
)
from document_diff.exporters._common import SYMBOLS, write_text_atomic
from document_diff.i18n import DEFAULT_LANGUAGE, Translator

_CSS = """
:root{color-scheme:light dark;--bg:#fff;--fg:#1c2024;--muted:#5f6b76;--line:#d9dee3;
--panel:#f5f7f9;--add:#dff3e4;--add-strong:#a6e0b4;--del:#fde3e1;--del-strong:#f5b1ab;
--mod:#fff1cf;--move:#e4e8fb;--accent:#2f5bd0}
@media (prefers-color-scheme:dark){:root{--bg:#16191d;--fg:#e4e7ea;--muted:#9aa5b0;
--line:#333a42;--panel:#1e2328;--add:#163a22;--add-strong:#23693a;--del:#4a1c1a;
--del-strong:#8a2f2a;--mod:#4a3a10;--move:#232b55;--accent:#8fb0ff}}
*{box-sizing:border-box}
body{margin:0;padding:24px;background:var(--bg);color:var(--fg);
font:14px/1.55 "Malgun Gothic","Apple SD Gothic Neo","Noto Sans KR",system-ui,sans-serif}
main{max-width:1280px;margin:0 auto}
h1{font-size:22px;margin:0 0 4px}
h2{font-size:16px;margin:28px 0 8px;padding-bottom:4px;border-bottom:1px solid var(--line)}
.meta{color:var(--muted);margin:0 0 16px}
table{border-collapse:collapse;width:100%}
th,td{border:1px solid var(--line);padding:6px 8px;vertical-align:top;text-align:left}
th{background:var(--panel);font-weight:600}
.num{text-align:right;font-variant-numeric:tabular-nums}
.chips{display:flex;flex-wrap:wrap;gap:8px;padding:0;margin:0;list-style:none}
.chips li{border:1px solid var(--line);border-radius:6px;padding:4px 10px;background:var(--panel)}
.chips b{font-variant-numeric:tabular-nums}
.text{white-space:pre-wrap;overflow-wrap:anywhere;width:40%}
.loc{color:var(--muted);white-space:nowrap;font-size:12px}
.type{white-space:nowrap;font-weight:600}
tr.added .new{background:var(--add)}
tr.deleted .old{background:var(--del)}
tr.modified .old,tr.modified .new{background:var(--mod)}
tr.moved .old,tr.moved .new{background:var(--move)}
tr.gap td{text-align:center;color:var(--muted);background:var(--panel);font-size:12px}
ins{background:var(--add-strong);text-decoration:underline;text-decoration-thickness:2px}
del{background:var(--del-strong);text-decoration:line-through}
.empty{color:var(--muted);font-style:italic}
.warning{border-left:3px solid #d08a00;padding-left:8px}
.info{border-left:3px solid var(--accent);padding-left:8px}
ul.notices{padding-left:0;list-style:none}
ul.notices li{margin:4px 0}
footer{margin-top:32px;color:var(--muted);font-size:12px}
@media print{body{padding:0}h2{break-after:avoid}tr{break-inside:avoid}}
"""


def _size(size_bytes: int) -> str:
    if size_bytes >= 1024 * 1024:
        return f"{size_bytes / (1024 * 1024):.1f} MB"
    if size_bytes >= 1024:
        return f"{size_bytes / 1024:.1f} KB"
    return f"{size_bytes} B"


def _segments_html(unit: ComparisonUnit | None, segments: tuple[Segment, ...], tag: str) -> str:
    if unit is None:
        return ""
    if not segments:
        return escape(unit.text)
    return "".join(
        f"<{tag}>{escape(segment.text)}</{tag}>" if segment.changed else escape(segment.text)
        for segment in segments
    )


def _document_rows(translator: Translator, result: ComparisonResult) -> str:
    def row(label: str, metadata: DocumentMetadata, confidence: str) -> str:
        pages = "" if metadata.page_count is None else str(metadata.page_count)
        return (
            "<tr>"
            f'<th scope="row">{escape(label)}</th>'
            f"<td>{escape(metadata.file_name)}</td>"
            f"<td>{escape(metadata.format.value.upper())}</td>"
            f'<td class="num">{escape(_size(metadata.size_bytes))}</td>'
            f'<td class="num">{escape(pages)}</td>'
            f"<td>{escape(translator.tr('confidence.' + confidence))}</td>"
            "</tr>"
        )

    return row(
        translator.tr("report.old_document"), result.old_metadata, result.old_confidence.value
    ) + row(translator.tr("report.new_document"), result.new_metadata, result.new_confidence.value)


def _notice_list(translator: Translator, notices: Iterable[Notice]) -> str:
    items = []
    for notice in notices:
        css = "warning" if notice.severity is Severity.WARNING else "info"
        label = translator.tr(f"severity.{notice.severity.value}")
        items.append(
            f'<li class="{css}"><b>{escape(label)}</b> {escape(translator.notice(notice))}</li>'
        )
    if not items:
        return f'<p class="empty">{escape(translator.tr("report.no_notices"))}</p>'
    return '<ul class="notices">' + "".join(items) + "</ul>"


def _type_label(translator: Translator, kind: str) -> str:
    return f"{SYMBOLS[kind]} {translator.tr('change.' + kind)}"


def _change_row(translator: Translator, entry: DiffEntry) -> str:
    kind = entry.display_kind
    old_location = translator.location(entry.old.location) if entry.old else ""
    new_location = translator.location(entry.new.location) if entry.new else ""
    return (
        f'<tr class="{escape(kind)}" id="c{entry.index}">'
        f'<td class="num">{entry.index + 1}</td>'
        f'<td class="type">{escape(_type_label(translator, kind))}</td>'
        f'<td class="loc">{escape(old_location)}</td>'
        f'<td class="text old">{_segments_html(entry.old, entry.old_segments, "del")}</td>'
        f'<td class="loc">{escape(new_location)}</td>'
        f'<td class="text new">{_segments_html(entry.new, entry.new_segments, "ins")}</td>'
        "</tr>"
    )


def render_html(result: ComparisonResult, *, language: str = DEFAULT_LANGUAGE) -> str:
    """Render the report as one HTML document."""
    t = Translator(language)
    tr = t.tr
    summary = result.summary
    options = result.options

    option_items = [
        (tr("option.ignore_whitespace"), options.ignore_whitespace),
        (tr("option.ignore_line_breaks"), options.ignore_line_breaks),
        (tr("option.ignore_case"), options.ignore_case),
        (tr("option.unicode_nfc"), options.unicode_nfc),
    ]
    options_html = "".join(
        f"<li>{escape(label)}: <b>{escape(tr('common.on') if value else tr('common.off'))}</b></li>"
        for label, value in option_items
    )
    options_html += (
        f"<li>{escape(tr('option.granularity'))}: "
        f"<b>{escape(tr('granularity.' + options.granularity.value))}</b></li>"
    )

    chips = "".join(
        f"<li>{escape(_type_label(t, kind))} <b>{count}</b></li>"
        for kind, count in (
            ("added", summary.added),
            ("deleted", summary.deleted),
            ("modified", summary.modified),
            ("moved", summary.moved),
            ("unchanged", summary.unchanged),
        )
    )
    chips += f"<li>{escape(tr('report.significant'))} <b>{summary.significant}</b></li>"

    if result.significant_changes:
        rows = []
        for change in result.significant_changes:
            entry = result.entries[change.entry_index]
            unit = entry.new or entry.old
            location = t.location(unit.location) if unit else ""
            rows.append(
                "<tr>"
                f"<td>{escape(tr('category.' + change.category.value))}</td>"
                f'<td class="type">{escape(_type_label(t, change.type.value))}</td>'
                f'<td class="text">{escape(change.old_value or "")}</td>'
                f'<td class="text">{escape(change.new_value or "")}</td>'
                f'<td class="loc"><a href="#c{entry.index}">{escape(location or "#")}</a></td>'
                "</tr>"
            )
        significant_html = (
            "<table><thead><tr>"
            f"<th>{escape(tr('report.category'))}</th><th>{escape(tr('report.type'))}</th>"
            f"<th>{escape(tr('report.before'))}</th><th>{escape(tr('report.after'))}</th>"
            f"<th>{escape(tr('report.location'))}</th>"
            "</tr></thead><tbody>" + "".join(rows) + "</tbody></table>"
        )
    else:
        significant_html = f'<p class="empty">{escape(tr("report.no_significant"))}</p>'

    change_rows: list[str] = []
    unchanged_run = 0
    for entry in result.entries:
        if entry.type is ChangeType.UNCHANGED:
            unchanged_run += 1
            continue
        if unchanged_run:
            text = tr("report.unchanged_gap", count=unchanged_run)
            change_rows.append(f'<tr class="gap"><td colspan="6">{escape(text)}</td></tr>')
            unchanged_run = 0
        change_rows.append(_change_row(t, entry))
    if unchanged_run and change_rows:
        text = tr("report.unchanged_gap", count=unchanged_run)
        change_rows.append(f'<tr class="gap"><td colspan="6">{escape(text)}</td></tr>')
    if change_rows:
        changes_html = (
            "<table><thead><tr>"
            f"<th>#</th><th>{escape(tr('report.type'))}</th>"
            f"<th>{escape(tr('report.location'))}</th><th>{escape(tr('report.old_document'))}</th>"
            f"<th>{escape(tr('report.location'))}</th><th>{escape(tr('report.new_document'))}</th>"
            "</tr></thead><tbody>" + "".join(change_rows) + "</tbody></table>"
        )
    else:
        changes_html = f'<p class="empty">{escape(tr("report.identical"))}</p>'

    created = result.created_at.strftime("%Y-%m-%d %H:%M:%S %z").strip()
    title = tr("report.title")
    return (
        "<!DOCTYPE html>\n"
        f'<html lang="{escape(t.language)}">\n<head>\n<meta charset="utf-8">\n'
        '<meta http-equiv="Content-Security-Policy" '
        "content=\"default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; "
        "form-action 'none'\">\n"
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        '<meta name="referrer" content="no-referrer">\n'
        f"<title>{escape(title)}: {escape(result.old_metadata.file_name)} ↔ "
        f"{escape(result.new_metadata.file_name)}</title>\n"
        f"<style>{_CSS}</style>\n</head>\n<body>\n<main>\n"
        f"<h1>{escape(title)}</h1>\n"
        f'<p class="meta">{escape(tr("report.created_at"))}: {escape(created)}</p>\n'
        f"<h2>{escape(tr('report.documents'))}</h2>\n"
        "<table><thead><tr><th></th>"
        f"<th>{escape(tr('report.file_name'))}</th><th>{escape(tr('report.format'))}</th>"
        f"<th>{escape(tr('report.size'))}</th><th>{escape(tr('report.pages'))}</th>"
        f"<th>{escape(tr('report.extraction'))}</th></tr></thead><tbody>"
        f"{_document_rows(t, result)}</tbody></table>\n"
        f"<h2>{escape(tr('report.options'))}</h2>\n<ul>{options_html}</ul>\n"
        f'<h2>{escape(tr("report.summary"))}</h2>\n<ul class="chips">{chips}</ul>\n'
        f"<h2>{escape(tr('report.significant_changes'))}</h2>\n{significant_html}\n"
        f"<h2>{escape(tr('report.changes'))}</h2>\n{changes_html}\n"
        f"<h2>{escape(tr('report.notices'))}</h2>\n"
        f"<h3>{escape(tr('report.old_document'))}</h3>\n{_notice_list(t, result.old_notices)}\n"
        f"<h3>{escape(tr('report.new_document'))}</h3>\n{_notice_list(t, result.new_notices)}\n"
        f"<h3>{escape(tr('report.comparison'))}</h3>\n{_notice_list(t, result.engine_notices)}\n"
        f"<footer>Document Diff {escape(__version__)} · "
        f"{escape(tr('report.local_only'))}</footer>\n"
        "</main>\n</body>\n</html>\n"
    )


def export_html(
    result: ComparisonResult,
    path: str | Path,
    *,
    language: str = DEFAULT_LANGUAGE,
    protected: Iterable[str | Path] = (),
) -> Path:
    """Write the HTML report; ``protected`` are source files never to overwrite."""
    return write_text_atomic(path, render_html(result, language=language), protected)
