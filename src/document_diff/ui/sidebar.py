"""Navigation sidebar: summary/filter chips, search, change lists, warnings."""

from __future__ import annotations

from PySide6.QtCore import QModelIndex, QSize, Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListView,
    QListWidget,
    QListWidgetItem,
    QTabWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from document_diff.core.models import ComparisonResult, Notice, Severity
from document_diff.exporters._common import SYMBOLS
from document_diff.i18n import Translator
from document_diff.ui.diff_model import (
    ALL_KINDS,
    ChangeListModel,
    EntryIndexRole,
    SignificantListModel,
)
from document_diff.ui.theme import Theme

_KIND_ORDER = ("added", "deleted", "modified", "moved", "unchanged")
_SEARCH_DELAY_MS = 250


class _FlowRow(QWidget):
    """Lays chips out left to right, wrapping onto a second row when narrow."""

    def __init__(self, widgets: list[QWidget], per_row: int, parent=None) -> None:
        super().__init__(parent)
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(4)
        for start in range(0, len(widgets), per_row):
            row = QHBoxLayout()
            row.setSpacing(4)
            for widget in widgets[start : start + per_row]:
                row.addWidget(widget)
            row.addStretch(1)
            column.addLayout(row)


class Sidebar(QWidget):
    filter_changed = Signal(object)  # frozenset[str]
    search_changed = Signal(str)
    entry_activated = Signal(int)

    def __init__(self, translator: Translator, theme: Theme, parent=None) -> None:
        super().__init__(parent)
        self._translator = translator
        self._theme = theme
        self._result: ComparisonResult | None = None

        self._summary_title = QLabel()
        self._summary_title.setObjectName("pickerTitle")
        self._chips: dict[str, QToolButton] = {}
        for kind in _KIND_ORDER:
            chip = QToolButton()
            chip.setObjectName("chip")
            chip.setCheckable(True)
            chip.setChecked(True)
            chip.setCursor(Qt.CursorShape.PointingHandCursor)
            chip.toggled.connect(self._emit_filter)
            self._chips[kind] = chip
        self._significant_chip = QLabel()
        self._significant_chip.setObjectName("muted")

        self.search = QLineEdit()
        self.search.setClearButtonEnabled(True)
        self._search_timer = QTimer(self)
        self._search_timer.setSingleShot(True)
        self._search_timer.setInterval(_SEARCH_DELAY_MS)
        self._search_timer.timeout.connect(lambda: self.search_changed.emit(self.search.text()))
        self.search.textChanged.connect(lambda _text: self._search_timer.start())
        self.search.returnPressed.connect(self._search_now)

        self.change_model = ChangeListModel(translator, theme, self)
        self.significant_model = SignificantListModel(translator, theme, self)
        self._change_list = self._make_list(self.change_model)
        self._significant_list = self._make_list(self.significant_model)
        self._notice_list = QListWidget()
        self._notice_list.setWordWrap(True)
        self._notice_list.setSelectionMode(QListWidget.SelectionMode.NoSelection)
        self._notice_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        self._tabs = QTabWidget()
        self._tabs.setDocumentMode(False)
        self._tabs.addTab(self._change_list, "")
        self._tabs.addTab(self._significant_list, "")
        self._tabs.addTab(self._notice_list, "")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 4, 8)
        layout.setSpacing(8)
        layout.addWidget(self._summary_title)
        layout.addWidget(_FlowRow(list(self._chips.values()), 3))
        layout.addWidget(self._significant_chip)
        layout.addWidget(self.search)
        layout.addWidget(self._tabs, 1)
        self.retranslate(translator, theme)

    def _make_list(self, model) -> QListView:
        view = QListView()
        view.setModel(model)
        view.setUniformItemSizes(True)
        view.setIconSize(QSize(10, 10))
        view.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        view.setTextElideMode(Qt.TextElideMode.ElideRight)
        view.clicked.connect(self._on_item)
        view.activated.connect(self._on_item)
        return view

    # -- state -------------------------------------------------------------- #

    def set_result(self, result: ComparisonResult | None) -> None:
        self._result = result
        self.significant_model.set_result(result)
        self._refresh_texts()
        self._refresh_notices()

    def set_visible_entries(self, visible: list[int]) -> None:
        self.change_model.set_entries(self._result, visible)
        self._refresh_tab_titles()

    def chip(self, kind: str) -> QToolButton:
        """The filter toggle for one change kind (``added``, ``deleted``, ...)."""
        return self._chips[kind]

    def notice_texts(self) -> list[str]:
        return [self._notice_list.item(row).text() for row in range(self._notice_list.count())]

    def show_tab(self, index: int) -> None:
        """0 = changes, 1 = significant changes, 2 = notices."""
        self._tabs.setCurrentIndex(index)

    def tab_titles(self) -> list[str]:
        return [self._tabs.tabText(index) for index in range(self._tabs.count())]

    def selected_kinds(self) -> frozenset[str]:
        return frozenset(kind for kind, chip in self._chips.items() if chip.isChecked())

    def reset_filter(self) -> None:
        for chip in self._chips.values():
            chip.blockSignals(True)
            chip.setChecked(True)
            chip.blockSignals(False)
        self.search.blockSignals(True)
        self.search.clear()
        self.search.blockSignals(False)

    def select_entry(self, entry_index: int) -> None:
        row = self.change_model.row_of_entry(entry_index)
        if row is not None:
            index = self.change_model.index(row, 0)
            self._change_list.setCurrentIndex(index)
            self._change_list.scrollTo(index)

    def focus_search(self) -> None:
        self.search.setFocus(Qt.FocusReason.ShortcutFocusReason)
        self.search.selectAll()

    def show_notices_if_any(self) -> None:
        if self._result is None:
            return
        if any(
            notice.severity is Severity.WARNING
            for notice in (
                *self._result.old_notices,
                *self._result.new_notices,
                *self._result.engine_notices,
            )
        ):
            self._tabs.tabBar().setTabTextColor(2, self.palette().link().color())

    # -- signals ------------------------------------------------------------ #

    def _emit_filter(self, *_args) -> None:
        self.filter_changed.emit(self.selected_kinds())

    def _search_now(self) -> None:
        self._search_timer.stop()
        self.search_changed.emit(self.search.text())

    def _on_item(self, index: QModelIndex) -> None:
        entry_index = index.data(EntryIndexRole)
        if entry_index is not None:
            self.entry_activated.emit(int(entry_index))

    # -- text --------------------------------------------------------------- #

    def retranslate(self, translator: Translator, theme: Theme) -> None:
        self._translator = translator
        self._theme = theme
        self.change_model.configure(translator, theme)
        self.significant_model.configure(translator, theme)
        self.search.setPlaceholderText(translator.tr("ui.search.placeholder"))
        self.search.setAccessibleName(translator.tr("ui.search.placeholder"))
        self._refresh_texts()
        self._refresh_notices()

    def _counts(self) -> dict[str, int]:
        if self._result is None:
            return dict.fromkeys(_KIND_ORDER, 0)
        summary = self._result.summary
        return {
            "added": summary.added,
            "deleted": summary.deleted,
            "modified": summary.modified,
            "moved": summary.moved,
            "unchanged": summary.unchanged,
        }

    def _refresh_texts(self) -> None:
        tr = self._translator.tr
        self._summary_title.setText(tr("ui.sidebar.summary"))
        counts = self._counts()
        for kind, chip in self._chips.items():
            label = tr("change." + kind)
            chip.setText(f"{SYMBOLS[kind]} {label} {counts[kind]}")
            chip.setToolTip(f"{tr('ui.sidebar.filter')}: {label}")
            chip.setAccessibleName(f"{label} {counts[kind]}")
        significant = self._result.summary.significant if self._result else 0
        self._significant_chip.setText(f"! {tr('report.significant')} {significant}")
        self._refresh_tab_titles()

    def _refresh_tab_titles(self) -> None:
        tr = self._translator.tr
        notices = self._notice_count()
        self._tabs.setTabText(0, f"{tr('ui.sidebar.changes')} ({self.change_model.rowCount()})")
        self._tabs.setTabText(
            1, f"{tr('ui.sidebar.significant')} ({self.significant_model.rowCount()})"
        )
        self._tabs.setTabText(2, f"{tr('ui.sidebar.notices')} ({notices})")

    def _notice_count(self) -> int:
        if self._result is None:
            return 0
        return (
            len(self._result.old_notices)
            + len(self._result.new_notices)
            + len(self._result.engine_notices)
        )

    def _refresh_notices(self) -> None:
        self._notice_list.clear()
        if self._result is None:
            return
        tr = self._translator.tr
        groups: tuple[tuple[str, list[Notice]], ...] = (
            ("ui.sidebar.notice_old", self._result.old_notices),
            ("ui.sidebar.notice_new", self._result.new_notices),
            ("ui.sidebar.notice_engine", self._result.engine_notices),
        )
        for key, notices in groups:
            for notice in notices:
                severity = tr("severity." + notice.severity.value)
                marker = "⚠" if notice.severity is Severity.WARNING else "ⓘ"
                text = f"{marker} [{tr(key)} · {severity}]\n{self._translator.notice(notice)}"
                self._notice_list.addItem(QListWidgetItem(text))
        if self._notice_list.count() == 0:
            item = QListWidgetItem(tr("ui.sidebar.empty_notices"))
            item.setFlags(Qt.ItemFlag.NoItemFlags)
            self._notice_list.addItem(item)


__all__ = ["ALL_KINDS", "Sidebar"]
