"""Report writers. They depend only on ``ComparisonResult`` and ``i18n``."""

from document_diff.exporters.html_report import export_html, render_html
from document_diff.exporters.json_report import export_json, render_json, result_to_dict

__all__ = ["export_html", "export_json", "render_html", "render_json", "result_to_dict"]
