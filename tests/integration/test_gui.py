"""The window, driven without a display (``QT_QPA_PLATFORM=offscreen``).

These tests exercise the real widgets, models, painting code and worker
thread. They cannot judge how the window *looks*; see docs/screenshots for
captures taken from a real run.
"""

import json
import sys
import time

import pytest

from fixtures import builders

pytest.importorskip("PySide6.QtWidgets")

from PySide6.QtCore import QMimeData, QSettings, QUrl
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QFileDialog, QMessageBox

from document_diff.core.models import CompareOptions, Granularity
from document_diff.services import compare_files
from document_diff.ui.file_picker import local_files_from_mime
from document_diff.ui.main_window import MainWindow
from document_diff.ui.settings import AppSettings
from document_diff.ui.theme import LIGHT, apply_theme

pytestmark = pytest.mark.gui


def _settings(tmp_path, name: str = "settings.ini") -> AppSettings:
    return AppSettings(QSettings(str(tmp_path / name), QSettings.Format.IniFormat))


def _wait(qapp, condition, timeout: float = 20.0) -> None:
    deadline = time.monotonic() + timeout
    while not condition():
        qapp.processEvents()
        if time.monotonic() > deadline:
            raise AssertionError("timed out waiting for the window")
        time.sleep(0.005)
    qapp.processEvents()


@pytest.fixture
def window(qapp, tmp_path):
    win = MainWindow(_settings(tmp_path))
    win.resize(1200, 760)
    win.show()
    qapp.processEvents()
    yield win
    win.close()
    qapp.processEvents()


@pytest.fixture
def contract(tmp_path):
    old = builders.write_docx(tmp_path / "old.docx", builders.CONTRACT_OLD)
    new = builders.write_hwpx(tmp_path / "new.hwpx", [builders.CONTRACT_NEW])
    return old, new


def test_starts_empty_with_comparison_disabled(window):
    assert window.stack.currentIndex() == 0
    assert not window.compare_button.isEnabled()
    assert not window.act_export_html.isEnabled()
    assert not window.act_next.isEnabled()
    assert window.windowTitle() == "Document Diff"
    assert window.empty_title.text()


def test_shows_a_result_and_paints_it(qapp, window, contract):
    window.set_result(compare_files(*contract))
    qapp.processEvents()
    assert window.stack.currentIndex() == 1
    assert window.model.rowCount() == 9
    assert len(window.model.change_rows) == 2  # 제2조~제5조, then 제7조~제8조
    assert window.view.current_row() == window.model.change_rows[0]
    assert window.act_export_html.isEnabled() and window.act_next.isEnabled()
    assert "(6)" in window.sidebar.tab_titles()[0]
    assert "(5)" in window.sidebar.tab_titles()[1]
    assert window.sidebar.chip("modified").text().endswith("5")
    # Painting runs the delegate for every visible cell.
    image = window.grab().toImage()
    assert image.width() >= 1000 and not image.isNull()
    colours = {
        image.pixelColor(x, y).name()
        for x in range(0, image.width(), 7)
        for y in range(0, image.height(), 7)
    }
    assert len(colours) > 8


def test_filter_search_and_navigation(qapp, window, contract):
    window.set_result(compare_files(*contract))
    window.sidebar.chip("unchanged").setChecked(False)
    qapp.processEvents()
    assert window.model.rowCount() == 6
    assert "6" in window.status_rows.text() and "9" in window.status_rows.text()

    window.sidebar.chip("unchanged").setChecked(True)
    window.sidebar.search.setText("연락처")
    window.sidebar.search.returnPressed.emit()
    qapp.processEvents()
    assert window.model.rowCount() == 1
    assert window.model.entry_at(0).display_kind == "modified"

    window.sidebar.search.setText("이 문서에 없는 말")
    window.sidebar.search.returnPressed.emit()
    qapp.processEvents()
    assert window.model.rowCount() == 0 and window.stack.currentIndex() == 0

    window.sidebar.search.setText("")
    window.sidebar.search.returnPressed.emit()
    qapp.processEvents()
    first, second = window.model.change_rows
    window.view.show_row(first)
    window.act_next.trigger()
    assert window.view.current_row() == second
    window.act_next.trigger()
    assert window.view.current_row() == first  # wraps around
    window.act_prev.trigger()
    assert window.view.current_row() == second
    assert "2" in window.status_position.text()


def test_sidebar_entry_jumps_to_its_row(qapp, window, contract):
    window.set_result(compare_files(*contract))
    last_change = window.sidebar.change_model.rowCount() - 1
    index = window.sidebar.change_model.index(last_change, 0)
    window.sidebar._on_item(index)
    entry = window.model.entry_at(window.view.current_row())
    assert entry is not None and entry.display_kind == "added"


def test_language_and_theme_switch_at_runtime(qapp, window, contract):
    window.set_result(compare_files(*contract))
    window._set_language("en")
    assert window.compare_button.text() == "Compare"
    assert window.menu_file.title().replace("&", "") == "File"
    assert window.sidebar.chip("added").text().startswith("+ Added")
    assert "Original" in window.model.headerData(1, window.view.horizontalHeader().orientation())
    window._set_language("ko")
    assert window.compare_button.text() == "비교"
    assert window.sidebar.chip("added").text().startswith("+ 추가")

    light = window.grab().toImage().pixelColor(600, 500).lightness()
    window._set_theme("dark")
    qapp.processEvents()
    dark = window.grab().toImage().pixelColor(600, 500).lightness()
    assert dark < light
    window._set_theme("light")


def test_compares_two_files_on_the_worker_thread(qapp, window, contract):
    old, new = contract
    window.set_document("old", str(old))
    assert not window.compare_button.isEnabled()
    window.set_document("new", str(new))
    assert window.compare_button.isEnabled()
    window.compare_button.click()
    assert window._thread is not None and not window.compare_button.isEnabled()
    _wait(qapp, lambda: window._thread is None)
    assert window._result is not None
    assert window._result.summary.modified == 5 and window._result.summary.added == 1
    assert window.progress.isHidden() and window.compare_button.isEnabled()
    assert "6" in window.status_message.text()


def test_a_bad_file_is_reported_and_the_window_stays_usable(qapp, window, contract, monkeypatch):
    old, _new = contract
    bad = old.with_name("broken.pdf")
    bad.write_bytes(b"this is not a pdf")
    shown: list[str] = []
    monkeypatch.setattr(QMessageBox, "warning", lambda _p, _title, text: shown.append(text))
    window.set_document("old", str(old))
    window.set_document("new", str(bad))
    window.start_comparison()
    _wait(qapp, lambda: window._thread is None)
    assert len(shown) == 1 and "broken.pdf" in shown[0]
    assert window._result is None and window.compare_button.isEnabled()


def test_cancel_stops_a_running_comparison(qapp, window, tmp_path):
    lines = [f"문단 {i} 은 길이가 충분한 합성 문장이다." for i in range(60_000)]
    old = builders.write_txt(tmp_path / "big_old.txt", "\n".join(lines))
    new = builders.write_txt(tmp_path / "big_new.txt", "\n".join(reversed(lines)))
    window.set_document("old", str(old))
    window.set_document("new", str(new))
    window.start_comparison()
    window.cancel_comparison()
    _wait(qapp, lambda: window._thread is None, timeout=60)
    assert window._result is None
    assert window.compare_button.isEnabled()


def test_exports_reports_and_refuses_to_overwrite_a_source(
    qapp, window, contract, tmp_path, monkeypatch
):
    old, new = contract
    window.set_document("old", str(old))
    window.set_document("new", str(new))
    window.set_result(compare_files(old, new))
    target = tmp_path / "out" / "report"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *_a, **_k: (str(target), ""))
    window._export("html")
    window._export("json")
    assert (tmp_path / "out" / "report.html").read_text(encoding="utf-8").startswith("<!DOCTYPE")
    assert json.loads((tmp_path / "out" / "report.json").read_text(encoding="utf-8"))["summary"]

    warnings: list[str] = []
    monkeypatch.setattr(QMessageBox, "warning", lambda _p, _title, text: warnings.append(text))
    hwpx_as_json = new.with_suffix(".json")
    hwpx_as_json.write_bytes(new.read_bytes())
    window.set_document("new", str(hwpx_as_json))
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *_a, **_k: (str(hwpx_as_json), ""))
    before = hwpx_as_json.read_bytes()
    window._export("json")
    assert len(warnings) == 1 and hwpx_as_json.read_bytes() == before


def test_copy_puts_selected_rows_on_the_clipboard(qapp, window, contract):
    window.set_result(compare_files(*contract))
    window.view.show_row(window.model.change_rows[0])
    window._copy_rows()
    text = QGuiApplication.clipboard().text()
    assert "100만 원" in text and "150만 원" in text and text.startswith("~")


def test_dropping_two_files_fills_both_sides(window, contract):
    old, new = contract
    data = QMimeData()
    data.setUrls([QUrl.fromLocalFile(str(old)), QUrl.fromLocalFile(str(new))])
    assert local_files_from_mime(data) == [str(old), str(new)]
    remote = QMimeData()
    remote.setUrls([QUrl("https://example.invalid/file.pdf")])
    assert local_files_from_mime(remote) == []


def test_self_test_mode_reports_success_and_failure_by_exit_code(
    qapp, contract, tmp_path, monkeypatch
):
    from document_diff import main as entry

    monkeypatch.setattr(sys, "excepthook", sys.excepthook)  # main() installs its own
    monkeypatch.setattr(QMessageBox, "warning", lambda *_a: None)
    old, new = contract
    assert entry.main(["document-diff", "--self-test"]) == 0
    assert entry.main(["document-diff", "--self-test", str(old), str(new)]) == 0
    broken = tmp_path / "broken.docx"
    broken.write_bytes(b"not a document")
    assert entry.main(["document-diff", "--self-test", str(old), str(broken)]) == 1
    apply_theme(qapp, LIGHT)


def test_preferences_survive_a_restart_and_hold_no_document_names(qapp, tmp_path, contract):
    old, new = contract
    first = MainWindow(_settings(tmp_path, "prefs.ini"))
    first.check_whitespace.setChecked(True)
    first.granularity.setCurrentIndex(first.granularity.findData("character"))
    first._set_language("en")
    first._set_theme("dark")
    first.set_document("old", str(old))
    first.set_document("new", str(new))
    first.close()

    stored = (tmp_path / "prefs.ini").read_text(encoding="utf-8", errors="replace")
    assert "old.docx" not in stored and "new.hwpx" not in stored

    second = MainWindow(_settings(tmp_path, "prefs.ini"))
    assert second.current_options() == CompareOptions(
        ignore_whitespace=True, granularity=Granularity.CHARACTER
    )
    assert second.compare_button.text() == "Compare"
    assert second._theme.name == "dark"
    second.close()
    apply_theme(qapp, LIGHT)
