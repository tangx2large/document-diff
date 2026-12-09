"""Qt models over a ``ComparisonResult``: the diff table and the sidebar lists."""

from __future__ import annotations

from PySide6.QtCore import QAbstractListModel, QAbstractTableModel, QModelIndex, Qt
from PySide6.QtGui import QColor

from document_diff.core.models import ComparisonResult, DiffEntry, SignificantChange
from document_diff.exporters._common import SYMBOLS
from document_diff.i18n import Translator
from document_diff.ui.theme import Theme

COL_OLD_LOCATION, COL_OLD_TEXT, COL_STATUS, COL_NEW_LOCATION, COL_NEW_TEXT = range(5)
COLUMN_COUNT = 5
TEXT_COLUMNS = (COL_OLD_TEXT, COL_NEW_TEXT)
ALL_KINDS = frozenset({"added", "deleted", "modified", "moved", "unchanged"})

EntryRole = Qt.ItemDataRole.UserRole + 1
EntryIndexRole = Qt.ItemDataRole.UserRole + 2

_SNIPPET = 70
_LEAD = 12
_NO_INDEX = QModelIndex()


def kind_label(translator: Translator, kind: str) -> str:
    """Symbol plus word, so the type never depends on colour alone."""
    return f"{SYMBOLS[kind]} {translator.tr('change.' + kind)}"


def _snippet(entry: DiffEntry) -> str:
    """Short preview that starts near the first changed text."""
    segments = entry.new_segments or entry.old_segments
    text = ""
    if segments:
        before = ""
        for position, segment in enumerate(segments):
            if segment.changed:
                lead = ("…" if len(before) > _LEAD else "") + before[-_LEAD:]
                text = lead + "".join(part.text for part in segments[position:])[: _SNIPPET * 2]
                break
            before = segment.text
    if not text:
        unit = entry.new or entry.old
        text = unit.text if unit else ""
    text = " ".join(text.split())
    return text if len(text) <= _SNIPPET else text[: _SNIPPET - 1] + "…"


class DiffTableModel(QAbstractTableModel):
    """Rows are diff entries, filtered by change type and search text."""

    def __init__(self, translator: Translator, parent=None) -> None:
        super().__init__(parent)
        self._translator = translator
        self._result: ComparisonResult | None = None
        self._kinds: frozenset[str] = ALL_KINDS
        self._search = ""
        self._rows: list[int] = []
        self._row_of_entry: dict[int, int] = {}
        self._change_rows: list[int] = []

    # -- configuration ------------------------------------------------------ #

    def set_translator(self, translator: Translator) -> None:
        self.beginResetModel()
        self._translator = translator
        self.endResetModel()

    def set_result(self, result: ComparisonResult | None) -> None:
        self.beginResetModel()
        self._result = result
        self._rebuild()
        self.endResetModel()

    def set_filter(self, kinds: frozenset[str] | None = None, search: str | None = None) -> None:
        if kinds is not None:
            self._kinds = frozenset(kinds)
        if search is not None:
            self._search = search.strip().casefold()
        self.beginResetModel()
        self._rebuild()
        self.endResetModel()

    @property
    def search_text(self) -> str:
        return self._search

    def _rebuild(self) -> None:
        rows: list[int] = []
        if self._result is not None:
            kinds, search = self._kinds, self._search
            for entry in self._result.entries:
                if entry.display_kind not in kinds:
                    continue
                if search and not (
                    (entry.old is not None and search in entry.old.text.casefold())
                    or (entry.new is not None and search in entry.new.text.casefold())
                ):
                    continue
                rows.append(entry.index)
        self._rows = rows
        self._row_of_entry = {entry_index: row for row, entry_index in enumerate(rows)}
        # First row of each run of consecutive changed entries.
        change_rows: list[int] = []
        previous_changed_entry = -2
        if self._result is not None:
            entries = self._result.entries
            for row, entry_index in enumerate(rows):
                if entries[entry_index].display_kind == "unchanged":
                    continue
                if entry_index != previous_changed_entry + 1:
                    change_rows.append(row)
                previous_changed_entry = entry_index
        self._change_rows = change_rows

    # -- queries ------------------------------------------------------------ #

    @property
    def result(self) -> ComparisonResult | None:
        return self._result

    @property
    def total_entries(self) -> int:
        return len(self._result.entries) if self._result else 0

    @property
    def change_rows(self) -> list[int]:
        return self._change_rows

    def visible_entry_indices(self) -> list[int]:
        return self._rows

    def entry_at(self, row: int) -> DiffEntry | None:
        if self._result is None or not 0 <= row < len(self._rows):
            return None
        return self._result.entries[self._rows[row]]

    def row_of_entry(self, entry_index: int) -> int | None:
        return self._row_of_entry.get(entry_index)

    # -- Qt model API ------------------------------------------------------- #

    def rowCount(self, parent: QModelIndex = _NO_INDEX) -> int:
        return 0 if parent.isValid() else len(self._rows)

    def columnCount(self, parent: QModelIndex = _NO_INDEX) -> int:
        return 0 if parent.isValid() else COLUMN_COUNT

    def headerData(self, section: int, orientation, role=Qt.ItemDataRole.DisplayRole):
        if role != Qt.ItemDataRole.DisplayRole or orientation != Qt.Orientation.Horizontal:
            return None
        tr = self._translator.tr
        result = self._result
        if section == COL_OLD_TEXT:
            name = result.old_metadata.file_name if result else ""
            return f"{tr('ui.column.old')} — {name}" if name else tr("ui.column.old")
        if section == COL_NEW_TEXT:
            name = result.new_metadata.file_name if result else ""
            return f"{tr('ui.column.new')} — {name}" if name else tr("ui.column.new")
        if section == COL_STATUS:
            return tr("ui.column.status")
        return tr("ui.column.location")

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole):
        entry = self.entry_at(index.row()) if index.isValid() else None
        if entry is None:
            return None
        column = index.column()
        if role == EntryRole:
            return entry
        if role == EntryIndexRole:
            return entry.index
        translator = self._translator
        if role == Qt.ItemDataRole.DisplayRole:
            if column == COL_OLD_TEXT:
                return entry.old.text if entry.old else ""
            if column == COL_NEW_TEXT:
                return entry.new.text if entry.new else ""
            if column == COL_OLD_LOCATION:
                return translator.location(entry.old.location) if entry.old else ""
            if column == COL_NEW_LOCATION:
                return translator.location(entry.new.location) if entry.new else ""
            return kind_label(translator, entry.display_kind)
        if role == Qt.ItemDataRole.ToolTipRole and column == COL_STATUS:
            if entry.is_moved:
                key = "ui.moved.from" if entry.new is None else "ui.moved.to"
                return translator.tr(key)
            return kind_label(translator, entry.display_kind)
        if role == Qt.ItemDataRole.AccessibleTextRole:
            return translator.tr(
                "ui.a11y.row",
                kind=translator.tr("change." + entry.display_kind),
                old=entry.old.text if entry.old else "",
                new=entry.new.text if entry.new else "",
            )
        return None


class ChangeListModel(QAbstractListModel):
    """One line per changed entry that is currently visible in the table."""

    def __init__(self, translator: Translator, theme: Theme, parent=None) -> None:
        super().__init__(parent)
        self._translator = translator
        self._theme = theme
        self._result: ComparisonResult | None = None
        self._entries: list[int] = []

    def configure(self, translator: Translator, theme: Theme) -> None:
        self.beginResetModel()
        self._translator = translator
        self._theme = theme
        self.endResetModel()

    def set_entries(self, result: ComparisonResult | None, visible: list[int]) -> None:
        self.beginResetModel()
        self._result = result
        if result is None:
            self._entries = []
        else:
            entries = result.entries
            self._entries = [i for i in visible if entries[i].display_kind != "unchanged"]
        self.endResetModel()

    def rowCount(self, parent: QModelIndex = _NO_INDEX) -> int:
        return 0 if parent.isValid() else len(self._entries)

    def row_of_entry(self, entry_index: int) -> int | None:
        try:
            return self._entries.index(entry_index)
        except ValueError:
            return None

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole):
        if not index.isValid() or self._result is None:
            return None
        entry = self._result.entries[self._entries[index.row()]]
        if role == EntryIndexRole:
            return entry.index
        kind = entry.display_kind
        if role == Qt.ItemDataRole.DisplayRole:
            unit = entry.new or entry.old
            location = self._translator.location(unit.location) if unit else ""
            head = kind_label(self._translator, kind)
            if location:
                head += f" · {location}"
            return f"{head}\n{_snippet(entry)}"
        if role == Qt.ItemDataRole.DecorationRole:
            return QColor(self._theme.kind_foreground(kind))
        return None


class SignificantListModel(QAbstractListModel):
    """Significant changes (amounts, dates, operators ...)."""

    def __init__(self, translator: Translator, theme: Theme, parent=None) -> None:
        super().__init__(parent)
        self._translator = translator
        self._theme = theme
        self._result: ComparisonResult | None = None
        self._changes: list[SignificantChange] = []

    def configure(self, translator: Translator, theme: Theme) -> None:
        self.beginResetModel()
        self._translator = translator
        self._theme = theme
        self.endResetModel()

    def set_result(self, result: ComparisonResult | None) -> None:
        self.beginResetModel()
        self._result = result
        self._changes = list(result.significant_changes) if result else []
        self.endResetModel()

    def rowCount(self, parent: QModelIndex = _NO_INDEX) -> int:
        return 0 if parent.isValid() else len(self._changes)

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole):
        if not index.isValid() or self._result is None:
            return None
        change = self._changes[index.row()]
        if role == EntryIndexRole:
            return change.entry_index
        if role == Qt.ItemDataRole.DisplayRole:
            tr = self._translator.tr
            entry = self._result.entries[change.entry_index]
            unit = entry.new or entry.old
            location = self._translator.location(unit.location) if unit else ""
            head = f"{SYMBOLS[change.type.value]} {tr('category.' + change.category.value)}"
            if location:
                head += f" · {location}"
            old = " ".join((change.old_value or "∅").split())
            new = " ".join((change.new_value or "∅").split())
            body = f"{old} → {new}"
            return f"{head}\n{body if len(body) <= 90 else body[:89] + '…'}"
        if role == Qt.ItemDataRole.DecorationRole:
            return QColor(self._theme.kind_foreground(change.type.value))
        return None
