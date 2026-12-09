"""Main window: file selection, options, side-by-side view, sidebar, status bar."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, QThread
from PySide6.QtGui import QAction, QActionGroup, QKeySequence
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSplitter,
    QStackedWidget,
    QToolBar,
    QVBoxLayout,
    QWidget,
)

from document_diff import __version__
from document_diff.core.models import CompareOptions, ComparisonResult, Granularity
from document_diff.exporters import export_html, export_json
from document_diff.i18n import LANGUAGES, Translator
from document_diff.parsers.base import DocumentError
from document_diff.ui.diff_model import DiffTableModel
from document_diff.ui.diff_view import DiffView
from document_diff.ui.file_picker import FilePicker, dialog_filter, local_files_from_mime
from document_diff.ui.settings import AppSettings
from document_diff.ui.sidebar import Sidebar
from document_diff.ui.theme import THEMES, apply_theme
from document_diff.ui.worker import CompareWorker

_GRANULARITIES = (
    Granularity.WORD,
    Granularity.CHARACTER,
    Granularity.SENTENCE,
    Granularity.PARAGRAPH,
)


class MainWindow(QMainWindow):
    def __init__(self, settings: AppSettings | None = None) -> None:
        super().__init__()
        self._settings = settings or AppSettings()
        self._translator = Translator(self._settings.language)
        self._theme = THEMES[self._settings.theme]
        self._result: ComparisonResult | None = None
        self._thread: QThread | None = None
        self._worker: CompareWorker | None = None
        self._status_key: tuple[str, dict] = ("ui.status.ready", {})

        self.setAcceptDrops(True)
        self.resize(1280, 800)
        self._build_actions()
        self._build_widgets()
        self._build_menus()
        self._apply_options(self._settings.options)
        self.retranslate()
        geometry = self._settings.geometry
        if geometry is not None:
            self.restoreGeometry(geometry)
        self._update_state()

    # ------------------------------------------------------------------ #
    # Construction
    # ------------------------------------------------------------------ #

    def _build_actions(self) -> None:
        def action(slot, shortcut=None) -> QAction:
            item = QAction(self)
            item.triggered.connect(slot)
            if shortcut is not None:
                item.setShortcut(shortcut)
            return item

        self.act_open_old = action(lambda: self._browse("old"), QKeySequence("Ctrl+O"))
        self.act_open_new = action(lambda: self._browse("new"), QKeySequence("Ctrl+Shift+O"))
        self.act_swap = action(self._swap)
        self.act_compare = action(self.start_comparison, QKeySequence("F5"))
        self.act_cancel = action(self.cancel_comparison, QKeySequence("Esc"))
        self.act_export_html = action(lambda: self._export("html"), QKeySequence("Ctrl+E"))
        self.act_export_json = action(lambda: self._export("json"), QKeySequence("Ctrl+Shift+E"))
        self.act_exit = action(self.close, QKeySequence("Ctrl+Q"))
        self.act_prev = action(lambda: self._go_to_change(-1), QKeySequence("F7"))
        self.act_next = action(lambda: self._go_to_change(1), QKeySequence("F8"))
        self.act_find = action(lambda: self.sidebar.focus_search(), QKeySequence.StandardKey.Find)
        self.act_exact = action(self._set_exact)
        self.act_copy = action(self._copy_rows)
        self.act_about = action(self._about)

        self._language_group = QActionGroup(self)
        self._language_actions: dict[str, QAction] = {}
        for code, name in LANGUAGES.items():
            item = QAction(name, self, checkable=True)
            item.setChecked(code == self._translator.language)
            item.triggered.connect(lambda _checked=False, c=code: self._set_language(c))
            self._language_group.addAction(item)
            self._language_actions[code] = item

        self._theme_group = QActionGroup(self)
        self._theme_actions: dict[str, QAction] = {}
        for name in THEMES:
            item = QAction(self, checkable=True)
            item.setChecked(name == self._theme.name)
            item.triggered.connect(lambda _checked=False, n=name: self._set_theme(n))
            self._theme_group.addAction(item)
            self._theme_actions[name] = item

    def _build_widgets(self) -> None:
        translator, theme = self._translator, self._theme

        self.toolbar = QToolBar()
        self.toolbar.setMovable(False)
        self.toolbar.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
        self.toolbar.setContextMenuPolicy(Qt.ContextMenuPolicy.PreventContextMenu)
        for item in (self.act_open_old, self.act_open_new):
            self.toolbar.addAction(item)
        self.toolbar.addSeparator()
        for item in (self.act_prev, self.act_next):
            self.toolbar.addAction(item)
        self.toolbar.addSeparator()
        for item in (self.act_export_html, self.act_export_json):
            self.toolbar.addAction(item)
        self.addToolBar(self.toolbar)

        self.picker_old = FilePicker("ui.picker.old", translator)
        self.picker_new = FilePicker("ui.picker.new", translator)
        self.picker_old.browse_requested.connect(lambda: self._browse("old"))
        self.picker_new.browse_requested.connect(lambda: self._browse("new"))
        self.picker_old.file_dropped.connect(lambda path: self.set_document("old", path))
        self.picker_new.file_dropped.connect(lambda path: self.set_document("new", path))
        self.swap_button = QPushButton("⇄")
        self.swap_button.setFixedWidth(40)
        self.swap_button.clicked.connect(self._swap)

        pickers = QHBoxLayout()
        pickers.setSpacing(8)
        pickers.addWidget(self.picker_old, 1)
        pickers.addWidget(self.swap_button)
        pickers.addWidget(self.picker_new, 1)

        self.check_whitespace = QCheckBox()
        self.check_line_breaks = QCheckBox()
        self.check_case = QCheckBox()
        self.check_nfc = QCheckBox()
        self.granularity_label = QLabel()
        self.granularity = QComboBox()
        for value in _GRANULARITIES:
            # Qt stores item data as a plain string, so keep and read it as one.
            self.granularity.addItem("", value.value)
        self.granularity_label.setBuddy(self.granularity)
        self.compare_button = QPushButton()
        self.compare_button.setObjectName("primary")
        self.compare_button.setDefault(True)
        self.compare_button.clicked.connect(self.start_comparison)
        self.cancel_button = QPushButton()
        self.cancel_button.clicked.connect(self.cancel_comparison)

        options = QHBoxLayout()
        options.setSpacing(16)
        for check in (
            self.check_whitespace,
            self.check_line_breaks,
            self.check_case,
            self.check_nfc,
        ):
            options.addWidget(check)
        options.addSpacing(8)
        options.addWidget(self.granularity_label)
        options.addWidget(self.granularity)
        options.addStretch(1)
        options.addWidget(self.cancel_button)
        options.addWidget(self.compare_button)

        self.model = DiffTableModel(translator, self)
        self.view = DiffView(theme, translator)
        self.view.setModel(self.model)
        self.view.selectionModel().currentRowChanged.connect(self._on_current_row)

        self.empty_title = QLabel()
        self.empty_title.setObjectName("emptyTitle")
        self.empty_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty_hint = QLabel()
        self.empty_hint.setObjectName("muted")
        self.empty_hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty_hint.setWordWrap(True)
        empty = QWidget()
        empty_layout = QVBoxLayout(empty)
        empty_layout.addStretch(1)
        empty_layout.addWidget(self.empty_title)
        empty_layout.addWidget(self.empty_hint)
        empty_layout.addStretch(1)

        self.stack = QStackedWidget()
        self.stack.addWidget(empty)
        self.stack.addWidget(self.view)

        self.sidebar = Sidebar(translator, theme)
        self.sidebar.filter_changed.connect(self._on_filter)
        self.sidebar.search_changed.connect(self._on_search)
        self.sidebar.entry_activated.connect(self._show_entry)

        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        self.splitter.addWidget(self.sidebar)
        self.splitter.addWidget(self.stack)
        self.splitter.setStretchFactor(0, 0)
        self.splitter.setStretchFactor(1, 1)
        self.splitter.setSizes([320, 960])
        self.splitter.setChildrenCollapsible(False)
        self.sidebar.setMinimumWidth(260)

        top = QVBoxLayout()
        top.setContentsMargins(10, 10, 10, 6)
        top.setSpacing(8)
        top.addLayout(pickers)
        top.addLayout(options)
        central = QWidget()
        layout = QVBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addLayout(top)
        layout.addWidget(self.splitter, 1)
        self.setCentralWidget(central)

        self.status_message = QLabel()
        self.status_position = QLabel()
        self.status_rows = QLabel()
        self.progress = QProgressBar()
        self.progress.setRange(0, 1000)
        self.progress.setFixedWidth(200)
        self.progress.setTextVisible(False)
        bar = self.statusBar()
        bar.addWidget(self.status_message, 1)
        bar.addPermanentWidget(self.progress)
        bar.addPermanentWidget(self.status_position)
        bar.addPermanentWidget(self.status_rows)

    def _build_menus(self) -> None:
        bar = self.menuBar()
        self.menu_file = bar.addMenu("")
        for item in (self.act_open_old, self.act_open_new, self.act_swap):
            self.menu_file.addAction(item)
        self.menu_file.addSeparator()
        self.menu_file.addAction(self.act_compare)
        self.menu_file.addAction(self.act_cancel)
        self.menu_file.addAction(self.act_exact)
        self.menu_file.addSeparator()
        self.menu_file.addAction(self.act_export_html)
        self.menu_file.addAction(self.act_export_json)
        self.menu_file.addSeparator()
        self.menu_file.addAction(self.act_exit)

        self.menu_view = bar.addMenu("")
        self.menu_language = self.menu_view.addMenu("")
        for item in self._language_actions.values():
            self.menu_language.addAction(item)
        self.menu_theme = self.menu_view.addMenu("")
        for item in self._theme_actions.values():
            self.menu_theme.addAction(item)

        self.menu_navigate = bar.addMenu("")
        for item in (self.act_prev, self.act_next, self.act_find, self.act_copy):
            self.menu_navigate.addAction(item)

        self.menu_help = bar.addMenu("")
        self.menu_help.addAction(self.act_about)

    # ------------------------------------------------------------------ #
    # Text
    # ------------------------------------------------------------------ #

    def retranslate(self) -> None:
        translator = self._translator
        tr = translator.tr
        self.setWindowTitle(tr("ui.app_title"))
        self.menu_file.setTitle(tr("ui.menu.file"))
        self.menu_view.setTitle(tr("ui.menu.view"))
        self.menu_navigate.setTitle(tr("ui.menu.navigate"))
        self.menu_help.setTitle(tr("ui.menu.help"))
        self.menu_language.setTitle(tr("ui.menu.language"))
        self.menu_theme.setTitle(tr("ui.menu.theme"))
        for item, key in (
            (self.act_open_old, "ui.action.open_old"),
            (self.act_open_new, "ui.action.open_new"),
            (self.act_swap, "ui.action.swap"),
            (self.act_compare, "ui.action.compare"),
            (self.act_cancel, "ui.action.cancel"),
            (self.act_export_html, "ui.action.export_html"),
            (self.act_export_json, "ui.action.export_json"),
            (self.act_exit, "ui.action.exit"),
            (self.act_prev, "ui.action.prev_change"),
            (self.act_next, "ui.action.next_change"),
            (self.act_find, "ui.action.find"),
            (self.act_exact, "ui.action.exact"),
            (self.act_copy, "ui.action.copy"),
            (self.act_about, "ui.action.about"),
        ):
            item.setText(tr(key))
        for name, item in self._theme_actions.items():
            item.setText(tr("ui.theme." + name))
        for check, key in (
            (self.check_whitespace, "option.ignore_whitespace"),
            (self.check_line_breaks, "option.ignore_line_breaks"),
            (self.check_case, "option.ignore_case"),
            (self.check_nfc, "option.unicode_nfc"),
        ):
            check.setText(tr(key))
            check.setToolTip(tr(key + ".tip"))
        self.granularity_label.setText(tr("option.granularity"))
        for index, value in enumerate(_GRANULARITIES):
            self.granularity.setItemText(index, tr("granularity." + value.value))
        self.compare_button.setText(tr("ui.action.compare"))
        self.cancel_button.setText(tr("ui.action.cancel"))
        self.swap_button.setToolTip(tr("ui.action.swap"))
        self.swap_button.setAccessibleName(tr("ui.action.swap"))
        self.picker_old.retranslate(translator)
        self.picker_new.retranslate(translator)
        self.sidebar.retranslate(translator, self._theme)
        self.view.configure(self._theme, translator)
        self.model.set_translator(translator)
        self._refresh_empty_state()
        self._refresh_status()

    def _set_status(self, key: str, **params: object) -> None:
        self._status_key = (key, params)
        self._refresh_status()

    def _refresh_status(self) -> None:
        key, params = self._status_key
        self.status_message.setText(self._translator.tr(key, **params))
        total = self.model.total_entries
        if self._result is not None:
            self.status_rows.setText(
                self._translator.tr("ui.status.showing", shown=self.model.rowCount(), total=total)
            )
        else:
            self.status_rows.setText("")
        self._refresh_position()

    def _refresh_position(self) -> None:
        changes = self.model.change_rows
        if not changes:
            self.status_position.setText("")
            return
        row = self.view.current_row()
        current = sum(1 for start in changes if start <= row) if row >= 0 else 0
        self.status_position.setText(
            self._translator.tr("ui.status.position", current=current, total=len(changes))
        )

    def _refresh_empty_state(self) -> None:
        tr = self._translator.tr
        if self._result is None:
            self.empty_title.setText(tr("ui.empty.title"))
            self.empty_hint.setText(tr("ui.empty.hint"))
            self.stack.setCurrentIndex(0)
        elif self.model.rowCount() == 0:
            identical = not self._result.summary.has_changes and not self._result.entries
            self.empty_title.setText(
                tr("ui.empty.identical") if identical else tr("ui.empty.filtered")
            )
            self.empty_hint.setText("")
            self.stack.setCurrentIndex(0)
        else:
            self.stack.setCurrentIndex(1)

    # ------------------------------------------------------------------ #
    # Options and documents
    # ------------------------------------------------------------------ #

    @property
    def is_busy(self) -> bool:
        """True while a comparison is running on the worker thread."""
        return self._thread is not None

    @property
    def has_result(self) -> bool:
        return self._result is not None

    def _selected_granularity(self) -> Granularity:
        index = max(self.granularity.currentIndex(), 0)
        return _GRANULARITIES[index]

    def current_options(self) -> CompareOptions:
        return CompareOptions(
            ignore_whitespace=self.check_whitespace.isChecked(),
            ignore_line_breaks=self.check_line_breaks.isChecked(),
            ignore_case=self.check_case.isChecked(),
            unicode_nfc=self.check_nfc.isChecked(),
            granularity=self._selected_granularity(),
        )

    def _apply_options(self, options: CompareOptions) -> None:
        self.check_whitespace.setChecked(options.ignore_whitespace)
        self.check_line_breaks.setChecked(options.ignore_line_breaks)
        self.check_case.setChecked(options.ignore_case)
        self.check_nfc.setChecked(options.unicode_nfc)
        self.granularity.setCurrentIndex(_GRANULARITIES.index(options.granularity))

    def _set_exact(self) -> None:
        self._apply_options(CompareOptions.exact(self._selected_granularity()))
        if self.picker_old.path and self.picker_new.path:
            self.start_comparison()

    def set_document(self, side: str, path: str) -> None:
        if self._thread is not None:
            return
        picker = self.picker_old if side == "old" else self.picker_new
        picker.set_path(path)
        self._settings.last_directory = str(Path(path).parent)
        self._update_state()

    def _browse(self, side: str) -> None:
        if self._thread is not None:
            return
        path, _selected = QFileDialog.getOpenFileName(
            self,
            self._translator.tr("ui.dialog.open_title"),
            self._settings.last_directory,
            dialog_filter(self._translator),
        )
        if path:
            self.set_document(side, path)

    def _swap(self) -> None:
        if self._thread is not None:
            return
        old, new = self.picker_old.path, self.picker_new.path
        self.picker_old.set_path(new)
        self.picker_new.set_path(old)
        self._update_state()

    def dragEnterEvent(self, event) -> None:
        if self._thread is None and local_files_from_mime(event.mimeData()):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event) -> None:
        paths = local_files_from_mime(event.mimeData())
        if not paths or self._thread is not None:
            event.ignore()
            return
        event.acceptProposedAction()
        if len(paths) >= 2:
            self.set_document("old", paths[0])
            self.set_document("new", paths[1])
        elif not self.picker_old.path:
            self.set_document("old", paths[0])
        else:
            self.set_document("new", paths[0])

    # ------------------------------------------------------------------ #
    # Comparison lifecycle
    # ------------------------------------------------------------------ #

    def _update_state(self) -> None:
        running = self._thread is not None
        ready = bool(self.picker_old.path and self.picker_new.path)
        has_result = self._result is not None
        self.compare_button.setEnabled(ready and not running)
        self.act_compare.setEnabled(ready and not running)
        self.cancel_button.setVisible(running)
        self.act_cancel.setEnabled(running)
        self.progress.setVisible(running)
        for widget in (self.picker_old, self.picker_new):
            widget.set_enabled_for_input(not running)
        for item in (self.act_open_old, self.act_open_new, self.act_swap, self.act_exact):
            item.setEnabled(not running)
        self.swap_button.setEnabled(not running)
        for item in (self.act_export_html, self.act_export_json):
            item.setEnabled(has_result and not running)
        has_changes = bool(self.model.change_rows)
        self.act_prev.setEnabled(has_changes)
        self.act_next.setEnabled(has_changes)
        self.act_copy.setEnabled(has_result)

    def start_comparison(self) -> None:
        if self._thread is not None:
            return
        if not (self.picker_old.path and self.picker_new.path):
            self._set_status("ui.status.select_both")
            return
        options = self.current_options()
        self._settings.options = options
        thread = QThread(self)
        worker = CompareWorker(self.picker_old.path, self.picker_new.path, options)
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        worker.progress.connect(self._on_progress)
        worker.finished.connect(self._on_finished)
        worker.failed.connect(self._on_failed)
        worker.cancelled.connect(self._on_cancelled)
        worker.crashed.connect(self._on_crashed)
        for signal in (worker.finished, worker.failed, worker.cancelled, worker.crashed):
            signal.connect(thread.quit)
        thread.finished.connect(self._on_thread_finished)
        self._thread, self._worker = thread, worker
        self.progress.setValue(0)
        self._set_status("ui.stage.load_old")
        self._update_state()
        thread.start()

    def cancel_comparison(self) -> None:
        if self._worker is not None:
            self._worker.cancel()
            self._set_status("ui.status.cancelling")

    def _on_progress(self, stage: str, fraction: float) -> None:
        self.progress.setValue(int(fraction * 1000))
        if self._status_key[0] != "ui.status.cancelling":
            self._set_status("ui.stage." + stage)

    def _on_thread_finished(self) -> None:
        if self._worker is not None:
            self._worker.deleteLater()
        if self._thread is not None:
            self._thread.deleteLater()
        self._thread = None
        self._worker = None
        self._update_state()

    def _on_finished(self, result: ComparisonResult) -> None:
        self.set_result(result)
        summary = result.summary
        changes = summary.added + summary.deleted + summary.modified + summary.moved
        self._set_status(
            "ui.status.done",
            changes=changes,
            significant=summary.significant,
            seconds=f"{result.duration_seconds:.1f}",
        )

    def set_result(self, result: ComparisonResult | None) -> None:
        """Show a comparison result (also used by tests and screenshots)."""
        self._result = result
        self.sidebar.reset_filter()
        self.sidebar.set_result(result)
        self.view.set_search("")
        self.model.set_filter(kinds=self.sidebar.selected_kinds(), search="")
        self.model.set_result(result)
        self.sidebar.set_visible_entries(self.model.visible_entry_indices())
        self.sidebar.show_notices_if_any()
        self._refresh_empty_state()
        self._refresh_status()
        self._update_state()
        if self.model.change_rows:
            self.view.show_row(self.model.change_rows[0])

    def _on_failed(self, code: str, params: dict, side: str) -> None:
        self._set_status("ui.status.failed")
        message = self._translator.error(code, params)
        path = {"old": self.picker_old.path, "new": self.picker_new.path}.get(side, "")
        if path:
            label = self._translator.tr("ui.dialog.file_label", name=Path(path).name)
            message = f"{label}\n\n{message}"
        QMessageBox.warning(self, self._translator.tr("ui.dialog.error_title"), message)

    def _on_cancelled(self) -> None:
        self._set_status("ui.status.cancelled")

    def _on_crashed(self, kind: str) -> None:
        self._set_status("ui.status.failed")
        QMessageBox.critical(
            self,
            self._translator.tr("ui.dialog.error_title"),
            self._translator.tr("ui.dialog.unexpected", kind=kind),
        )

    # ------------------------------------------------------------------ #
    # Filter, search, navigation
    # ------------------------------------------------------------------ #

    def _after_filter(self) -> None:
        self.sidebar.set_visible_entries(self.model.visible_entry_indices())
        self._refresh_empty_state()
        self._refresh_status()
        self._update_state()

    def _on_filter(self, kinds: frozenset) -> None:
        self.model.set_filter(kinds=kinds)
        self._after_filter()

    def _on_search(self, text: str) -> None:
        self.model.set_filter(search=text)
        self.view.set_search(self.model.search_text)
        self._after_filter()

    def _show_entry(self, entry_index: int) -> None:
        row = self.model.row_of_entry(entry_index)
        if row is not None:
            self.view.show_row(row)
            self.view.setFocus()

    def _go_to_change(self, direction: int) -> None:
        changes = self.model.change_rows
        if not changes:
            return
        row = self.view.current_row()
        if direction > 0:
            target = next((start for start in changes if start > row), changes[0])
        else:
            target = next((start for start in reversed(changes) if start < row), changes[-1])
        self.view.show_row(target)

    def _on_current_row(self, current, _previous) -> None:
        self._refresh_position()
        entry = self.model.entry_at(current.row()) if current.isValid() else None
        if entry is not None and entry.display_kind != "unchanged":
            self.sidebar.select_entry(entry.index)

    def _copy_rows(self) -> None:
        count = self.view.copy_selection()
        if count:
            self._set_status("ui.status.copied", count=count)

    # ------------------------------------------------------------------ #
    # Export, appearance, about
    # ------------------------------------------------------------------ #

    def _export(self, kind: str) -> None:
        if self._result is None:
            return
        tr = self._translator.tr
        result = self._result
        old_stem = Path(result.old_metadata.file_name).stem
        new_stem = Path(result.new_metadata.file_name).stem
        stem = f"{old_stem}_vs_{new_stem}"
        directory = self._settings.last_directory
        suggested = str(Path(directory) / f"{stem}.{kind}") if directory else f"{stem}.{kind}"
        if kind == "html":
            title, pattern, writer = tr("ui.dialog.save_html"), "HTML (*.html)", export_html
        else:
            title, pattern, writer = tr("ui.dialog.save_json"), "JSON (*.json)", export_json
        path, _selected = QFileDialog.getSaveFileName(self, title, suggested, pattern)
        if not path:
            return
        if not path.lower().endswith("." + kind):
            path += "." + kind
        try:
            writer(
                result,
                path,
                language=self._translator.language,
                protected=[p for p in (self.picker_old.path, self.picker_new.path) if p],
            )
        except DocumentError as error:
            QMessageBox.warning(
                self,
                tr("ui.dialog.export_error_title"),
                self._translator.error(error.code, error.params),
            )
            return
        self._set_status("ui.status.exported", name=Path(path).name)

    def _set_language(self, code: str) -> None:
        self._translator = Translator(code)
        self._settings.language = code
        self.retranslate()

    def _set_theme(self, name: str) -> None:
        self._theme = THEMES[name]
        self._settings.theme = name
        app = QApplication.instance()
        if isinstance(app, QApplication):
            apply_theme(app, self._theme)
        self.sidebar.retranslate(self._translator, self._theme)
        self.view.configure(self._theme, self._translator)

    def _about(self) -> None:
        QMessageBox.about(
            self,
            self._translator.tr("ui.about.title"),
            self._translator.tr("ui.about.body", version=__version__),
        )

    def closeEvent(self, event) -> None:
        if self._worker is not None:
            self._worker.cancel()
        if self._thread is not None:
            self._thread.quit()
            self._thread.wait(5000)
        self._settings.geometry = self.saveGeometry()
        self._settings.options = self.current_options()
        self._settings.sync()
        super().closeEvent(event)
