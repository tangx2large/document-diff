"""Capture README screenshots from a real run of the application.

Usage::

    python scripts/capture_screenshots.py [OUTPUT_DIR]   # default: docs/screenshots

This starts the actual window on the desktop, opens the synthetic sample
documents, runs the comparison on the worker thread exactly as a user would,
and saves what the window drew. Nothing is mocked or painted by hand, so the
images always show what the current code really does. Preferences are kept in
a temporary file; the user's own settings are not touched.
"""

from __future__ import annotations

import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).absolute().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

import generate_fixtures  # noqa: E402
from PySide6.QtCore import QSettings  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from document_diff.ui.main_window import MainWindow  # noqa: E402
from document_diff.ui.settings import AppSettings  # noqa: E402
from document_diff.ui.theme import THEMES, apply_theme  # noqa: E402


def _settle(app: QApplication, seconds: float = 0.3) -> None:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.01)


def _compare(app: QApplication, window: MainWindow, old: Path, new: Path) -> None:
    window.set_document("old", str(old))
    window.set_document("new", str(new))
    window.start_comparison()
    deadline = time.monotonic() + 60
    while window._thread is not None:
        app.processEvents()
        if time.monotonic() > deadline:
            raise SystemExit("comparison did not finish")
        time.sleep(0.01)
    _settle(app)


def _save(app: QApplication, window: MainWindow, path: Path) -> None:
    _settle(app)
    if not window.grab().save(str(path), "PNG"):
        raise SystemExit(f"could not write {path}")
    print(path)


def main(argv: list[str]) -> int:
    output = Path(argv[1]) if len(argv) > 1 else ROOT / "docs" / "screenshots"
    output.mkdir(parents=True, exist_ok=True)
    app = QApplication(argv[:1])
    if app.platformName() in ("offscreen", "minimal"):
        raise SystemExit("run this on a real desktop, not the offscreen platform")

    with tempfile.TemporaryDirectory(prefix="document-diff-shots-") as temporary:
        work = Path(temporary)
        generate_fixtures.write_set(work, "contract_v1", generate_fixtures.ORIGINAL)
        generate_fixtures.write_set(work, "contract_v2", generate_fixtures.REVISED)
        settings = AppSettings(QSettings(str(work / "settings.ini"), QSettings.Format.IniFormat))

        apply_theme(app, THEMES["light"])
        window = MainWindow(settings)
        window.resize(1360, 820)
        window.show()
        _settle(app)
        _save(app, window, output / "01-start-ko.png")

        _compare(app, window, work / "contract_v1.docx", work / "contract_v2.hwpx")
        _save(app, window, output / "02-compare-docx-hwpx-ko.png")

        window.sidebar.show_tab(1)
        _save(app, window, output / "03-significant-changes-ko.png")

        window.sidebar.show_tab(2)
        window.check_line_breaks.setChecked(True)
        _compare(app, window, work / "contract_v1.pdf", work / "contract_v2.txt")
        window.sidebar.show_tab(2)
        _save(app, window, output / "04-pdf-txt-notices-ko.png")

        window._set_language("en")
        window._set_theme("dark")
        window.sidebar.show_tab(0)
        window.check_line_breaks.setChecked(False)
        _compare(app, window, work / "contract_v1.docx", work / "contract_v2.docx")
        _save(app, window, output / "05-compare-en-dark.png")

        window.close()
        _settle(app, 0.1)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
