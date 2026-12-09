"""GUI entry point."""

from __future__ import annotations

import logging
import sys
import time


def _log_unhandled(kind, _error, traceback) -> None:
    """Report an unexpected error by type and code location only.

    The default hook prints the exception message, which can quote text from
    the document being compared. That must not reach a log.
    """
    where = "?"
    while traceback is not None:
        code = traceback.tb_frame.f_code
        where = f"{code.co_filename}:{traceback.tb_lineno}"
        traceback = traceback.tb_next
    logging.getLogger("document_diff").error("unhandled %s at %s", kind.__name__, where)


def main(argv: list[str] | None = None) -> int:
    from PySide6.QtCore import QSettings, QTemporaryDir
    from PySide6.QtWidgets import QApplication

    from document_diff import __version__
    from document_diff.ui.main_window import MainWindow
    from document_diff.ui.settings import APPLICATION, ORGANIZATION, AppSettings
    from document_diff.ui.theme import THEMES, apply_theme

    # Warnings and errors only, to stderr. Log records never contain document text.
    # A windowed build has no stderr at all, so there is nothing to write to.
    handlers = None if sys.stderr is not None else [logging.NullHandler()]
    logging.basicConfig(
        level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s", handlers=handlers
    )
    sys.excepthook = _log_unhandled

    arguments = list(sys.argv if argv is None else argv)
    self_test = "--self-test" in arguments
    existing = QApplication.instance()
    app = existing if isinstance(existing, QApplication) else QApplication(arguments)
    app.setOrganizationName(ORGANIZATION)
    app.setApplicationName(APPLICATION)
    app.setApplicationDisplayName("Document Diff")
    app.setApplicationVersion(__version__)

    if self_test:
        # Never read or write the user's preferences while checking a build.
        scratch = QTemporaryDir()
        store = QSettings(scratch.filePath("settings.ini"), QSettings.Format.IniFormat)
        settings = AppSettings(store)
    else:
        settings = AppSettings()
    apply_theme(app, THEMES[settings.theme])
    window = MainWindow(settings)

    # Optional: document-diff OLD NEW opens both files and compares at once.
    paths = [argument for argument in arguments[1:] if not argument.startswith("-")]
    if len(paths) >= 1:
        window.set_document("old", paths[0])
    if len(paths) >= 2:
        window.set_document("new", paths[1])
        window.start_comparison()

    window.show()
    if self_test:
        _run_self_test(app, window, expect_result=len(paths) >= 2)
    return app.exec()


def _run_self_test(app, window, *, expect_result: bool) -> None:
    """Close the window by itself: exit 0 if it worked, 1 if it did not.

    Used by the build script to prove that a packaged program starts, loads
    its parsers and finishes a comparison (``DocumentDiff.exe --self-test OLD NEW``).
    """
    from PySide6.QtCore import QTimer

    started = time.monotonic()

    def check() -> None:
        if window.is_busy and time.monotonic() - started < 60:
            return
        timer.stop()
        ok = not window.is_busy and (window.has_result or not expect_result)
        window.close()
        app.exit(0 if ok else 1)

    timer = QTimer(window)
    timer.timeout.connect(check)
    timer.start(100)


if __name__ == "__main__":
    raise SystemExit(main())
