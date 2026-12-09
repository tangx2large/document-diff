"""English messages. Keys must match ``ko.py`` exactly (checked by a test)."""

MESSAGES: dict[str, str] = {
    # -- common ------------------------------------------------------------- #
    "common.on": "on",
    "common.off": "off",
    "common.error": "Error",
    "common.ok": "OK",
    "common.cancel": "Cancel",
    "severity.warning": "Warning",
    "severity.info": "Note",
    # -- change types ------------------------------------------------------- #
    "change.added": "Added",
    "change.deleted": "Deleted",
    "change.modified": "Modified",
    "change.unchanged": "Unchanged",
    "change.moved": "Moved",
    # -- significant change categories -------------------------------------- #
    "category.money": "Amount",
    "category.percent": "Percentage",
    "category.date": "Date",
    "category.quantity": "Quantity / unit",
    "category.number": "Number",
    "category.comparison": "Comparison operator",
    "category.math_symbol": "Math symbol",
    "category.phone": "Phone number",
    "category.identifier": "Identifier",
    "category.equation": "Equation",
    # -- options ------------------------------------------------------------ #
    "option.ignore_whitespace": "Ignore whitespace",
    "option.ignore_line_breaks": "Ignore line breaks",
    "option.ignore_case": "Ignore letter case",
    "option.unicode_nfc": "Unicode normalisation (NFC)",
    "option.granularity": "Compare by",
    "option.ignore_whitespace.tip": (
        "Ignores the presence and amount of whitespace, including Korean word spacing. "
        "A space between letters or digits is kept (3 4 ≠ 34)."
    ),
    "option.ignore_line_breaks.tip": (
        "Ignores where lines and paragraphs break and compares sentence by sentence, using "
        "punctuation. Turn this on for hard-wrapped text such as PDF, or when the two files "
        "are in different formats. A change in paragraph breaks alone is not reported."
    ),
    "option.ignore_case.tip": "Treats A and a as the same letter.",
    "option.unicode_nfc.tip": (
        "Treats different Unicode encodings of the same character (for example decomposed and "
        "precomposed Hangul) as equal. Turn off to compare code point by code point."
    ),
    "granularity.paragraph": "Paragraph",
    "granularity.sentence": "Sentence",
    "granularity.word": "Word",
    "granularity.character": "Character",
    # -- extraction --------------------------------------------------------- #
    "confidence.exact": "As stored",
    "confidence.structured": "From document structure",
    "confidence.heuristic": "Estimated from layout",
    "role.body": "Body",
    "role.header": "Header",
    "role.footer": "Footer",
    "role.footnote": "Footnote",
    "role.endnote": "Endnote",
    "role.textbox": "Text box",
    "kind.paragraph": "Paragraph",
    "kind.table_row": "Table row",
    "kind.equation": "Equation",
    "object.picture": "Picture(s)",
    "object.ole": "OLE object(s)",
    "object.chart": "Chart(s)",
    "object.video": "Video(s)",
    "object.form": "Form control(s)",
    "object.shape": "Shape(s)",
    # -- locations ---------------------------------------------------------- #
    "loc.page": "p.{n}",
    "loc.section": "sec.{n}",
    "loc.paragraph": "¶{n}",
    "loc.line": "L{n}",
    "loc.table": "table {n}",
    "loc.row": "row {n}",
    # -- errors ------------------------------------------------------------- #
    "error.file_not_found": "The file could not be found.",
    "error.not_a_file": "Please choose a file, not a folder.",
    "error.read_error": "The file could not be read. It may be open in another program or you may lack permission. ({reason})",
    "error.write_error": "The file could not be saved. Check permissions and free space at the destination. ({reason})",
    "error.output_is_input": "A report cannot be saved over one of the documents being compared. Choose another name.",
    "error.unsupported_format": "Unsupported format ({extension}). Choose a PDF, DOCX, HWPX or TXT file.",
    "error.legacy_hwp": (
        "Legacy binary HWP files are not supported. In Hancom Office use "
        "'Save As' → HWPX and try again."
    ),
    "error.legacy_doc": "Legacy DOC files are not supported. Save as DOCX in Word and try again.",
    "error.file_too_large": "The file is too large ({size_mb} MB). The limit is {limit_mb} MB.",
    "error.too_many_pages": "Too many pages ({pages}). The limit is {limit} pages.",
    "error.too_much_text": "The document contains too much text to process (limit {limit} characters).",
    "error.corrupted": "The file is damaged or not in the expected format and cannot be opened.",
    "error.encrypted": "Password-protected documents cannot be opened. Try again with an unprotected copy.",
    "error.encrypted_or_legacy_office": (
        "This file is either password-protected or a legacy DOC file. "
        "Remove the password or save it as DOCX and try again."
    ),
    "error.scanned_pdf": (
        "This PDF contains no text. It appears to consist of scanned images only. "
        "Text recognition (OCR) is not supported yet."
    ),
    "error.unsafe_archive": "An unsafe archive structure was detected, so the file was not opened ({reason}).",
    "error.unsafe_xml": "The file contains an unsafe XML declaration (DTD/entities), so it was not opened.",
    "error.binary_file": "This is not a text file. Check the file type and extension.",
    "error.not_hwpx": "This is not an HWPX document. Check the file type and extension.",
    "error.unknown": "An unknown error occurred ({code}).",
    # -- notices ------------------------------------------------------------ #
    "notice.empty_document": "The document contains no text.",
    "notice.encoding_guessed": "Not UTF-8; read as {encoding}. If characters look wrong, save the file as UTF-8.",
    "notice.encoding_replaced": "The encoding could not be determined; some characters were replaced with '�'.",
    "notice.tracked_changes_accepted": (
        "Tracked changes are present. The document is compared as if all were accepted "
        "(insertions kept, deletions dropped)."
    ),
    "notice.hwpx_tracked_changes_included": (
        "Change-tracking marks are present. Text marked as deleted may still be included in the comparison."
    ),
    "notice.comments_not_compared": "Comments are not compared.",
    "notice.graphics_not_compared": "{count} picture(s)/drawing object(s) are not compared.",
    "notice.object_not_compared": "{kind}: {count} not compared.",
    "notice.textboxes_out_of_flow": (
        "Text was extracted from {count} text box(es)/shape(s). Its position and order may differ from what you see on the page."
    ),
    "notice.nested_tables_flattened": "{count} nested table(s) were merged into the text of the enclosing cell.",
    "notice.symbol_font_characters": (
        "{count} symbol-font character(s) could not be identified and are shown as '�'."
    ),
    "notice.auto_numbering_not_included": (
        "Automatic numbers and bullets are not stored as text in the file and are not compared."
    ),
    "notice.hwpx_unknown_namespace": (
        "Unrecognised HWPX version ({namespaces}). Some content may be missing."
    ),
    "notice.unknown_elements": (
        "{count} element(s) were not understood ({names}). {with_text} of them contain text that was left out of the comparison."
    ),
    "notice.pdf_heuristic_extraction": (
        "For PDF, paragraphs and reading order are estimated from glyph positions. Multi-column layouts, "
        "tables and headers/footers can change the order. Turning on 'Ignore line breaks' is recommended."
    ),
    "notice.pdf_pages_without_text": (
        "{count} page(s) contain images but no text (pages {pages}). Scanned pages are not compared."
    ),
    "notice.pdf_pages_failed": "Text could not be extracted from {count} page(s) (pages {pages}).",
    "notice.flow_comparison": (
        "Ignore line breaks: compared sentence by sentence, regardless of where lines and "
        "paragraphs break. A change in paragraph breaks alone is not shown."
    ),
    "notice.line_breaks_hint": (
        "PDF files and files in different formats break lines in different places, which can "
        "show more changes than there are. Turn on 'Ignore line breaks' to compare sentence "
        "by sentence."
    ),
    "notice.tables_compared_as_rows": "Tables are compared as text, one row per line with a tab between cells. Table structure such as merged cells is not compared.",
    "notice.equations_compared_as_text": "Equations are compared as linear text, not by structure.",
    "notice.inline_diff_skipped": (
        "{count} very large paragraph(s) are marked as changed as a whole, without fine-grained highlighting."
    ),
    # -- report ------------------------------------------------------------- #
    "report.title": "Document comparison report",
    "report.created_at": "Compared at",
    "report.documents": "Documents",
    "report.old_document": "Original",
    "report.new_document": "Revised",
    "report.comparison": "Comparison",
    "report.file_name": "File name",
    "report.format": "Format",
    "report.size": "Size",
    "report.pages": "Pages",
    "report.extraction": "Extraction",
    "report.options": "Options",
    "report.summary": "Summary",
    "report.significant": "Significant",
    "report.significant_changes": "Significant changes",
    "report.no_significant": "No significant changes to numbers, amounts, dates or symbols.",
    "report.changes": "Detailed changes",
    "report.identical": "The two documents have the same content under the selected options.",
    "report.unchanged_gap": "… {count} unchanged item(s) …",
    "report.notices": "Warnings and limitations",
    "report.no_notices": "None",
    "report.category": "Category",
    "report.type": "Type",
    "report.before": "Before",
    "report.after": "After",
    "report.location": "Location",
    "report.local_only": "This report was generated on the user's computer only; nothing was sent anywhere.",
    # -- ui ----------------------------------------------------------------- #
    "ui.app_title": "Document Diff",
    "ui.menu.file": "&File",
    "ui.menu.view": "&View",
    "ui.menu.navigate": "&Navigate",
    "ui.menu.help": "&Help",
    "ui.menu.language": "Language",
    "ui.menu.theme": "Theme",
    "ui.action.open_old": "Open original…",
    "ui.action.open_new": "Open revised…",
    "ui.action.swap": "Swap original and revised",
    "ui.action.compare": "Compare",
    "ui.action.cancel": "Cancel",
    "ui.action.export_html": "Save HTML report…",
    "ui.action.export_json": "Save JSON report…",
    "ui.action.exit": "Exit",
    "ui.action.prev_change": "Previous change",
    "ui.action.next_change": "Next change",
    "ui.action.find": "Find",
    "ui.action.exact": "Compare exactly as written",
    "ui.action.copy": "Copy selected rows",
    "ui.action.about": "About Document Diff",
    "ui.theme.light": "Light",
    "ui.theme.dark": "Dark",
    "ui.picker.old": "Original",
    "ui.picker.new": "Revised",
    "ui.picker.placeholder": "Drop a file here or choose one",
    "ui.picker.browse": "Choose file…",
    "ui.picker.formats": "PDF · DOCX · HWPX · TXT",
    "ui.dialog.open_title": "Choose a document",
    "ui.dialog.filter_supported": "Supported documents",
    "ui.dialog.filter_all": "All files",
    "ui.dialog.save_html": "Save HTML report",
    "ui.dialog.save_json": "Save JSON report",
    "ui.dialog.error_title": "The document could not be opened",
    "ui.dialog.export_error_title": "The report could not be saved",
    "ui.dialog.unexpected": "An unexpected error occurred ({kind}). Your documents were not changed.",
    "ui.dialog.file_label": "File: {name}",
    "ui.column.old": "Original",
    "ui.column.new": "Revised",
    "ui.column.status": "Type",
    "ui.column.location": "Location",
    "ui.sidebar.changes": "Changes",
    "ui.sidebar.significant": "Significant",
    "ui.sidebar.notices": "Warnings",
    "ui.sidebar.summary": "Summary",
    "ui.sidebar.filter": "Show types",
    "ui.sidebar.empty_changes": "No changes to show.",
    "ui.sidebar.empty_significant": "No significant changes.",
    "ui.sidebar.empty_notices": "No warnings.",
    "ui.sidebar.notice_old": "Original",
    "ui.sidebar.notice_new": "Revised",
    "ui.sidebar.notice_engine": "Comparison",
    "ui.search.placeholder": "Search document text",
    "ui.search.clear": "Clear search",
    "ui.empty.title": "Choose two documents and press Compare",
    "ui.empty.hint": "Everything is processed on this computer. Your documents are never sent anywhere.",
    "ui.empty.identical": "The two documents have the same content under the selected options.",
    "ui.empty.filtered": "Nothing matches the current filter and search.",
    "ui.blank_line": "(blank line)",
    "ui.status.ready": "Ready",
    "ui.status.select_both": "Choose both an original and a revised document.",
    "ui.status.cancelled": "Comparison cancelled.",
    "ui.status.cancelling": "Cancelling…",
    "ui.status.failed": "The comparison failed.",
    "ui.status.done": "Done · {changes} change(s) · {significant} significant · {seconds}s",
    "ui.status.exported": "Report saved: {name}",
    "ui.status.showing": "Showing {shown} of {total} rows",
    "ui.status.position": "Change {current} of {total}",
    "ui.status.copied": "Copied {count} row(s).",
    "ui.stage.load_old": "Reading the original…",
    "ui.stage.load_new": "Reading the revised document…",
    "ui.stage.normalize": "Normalising text…",
    "ui.stage.align": "Aligning paragraphs…",
    "ui.stage.inline": "Comparing changes…",
    "ui.stage.detect": "Finding significant changes…",
    "ui.about.title": "About Document Diff",
    "ui.about.body": (
        "Document Diff {version}\n\n"
        "A free, open-source program that finds the changes between two documents and shows "
        "them side by side.\n\n"
        "• All documents are processed on this computer only.\n"
        "• Nothing is sent over the network and no usage statistics are collected.\n"
        "• The original documents are never modified or deleted.\n\n"
        "License: MIT\n"
        "Libraries: Qt for Python (PySide6, LGPL-3.0), pypdf (BSD-3-Clause), "
        "python-docx (MIT), lxml (BSD-3-Clause)"
    ),
    "ui.a11y.diff_table": "Document comparison table",
    "ui.a11y.row": "{kind}. Original: {old}. Revised: {new}.",
    "ui.moved.from": "Moved from here",
    "ui.moved.to": "Moved to here",
}
