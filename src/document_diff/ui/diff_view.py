"""Side-by-side diff table.

Both documents share one table row per aligned unit, so the two sides stay
level however differently they wrap. Row heights are computed only for rows
that are on screen, which keeps very long documents responsive.
"""

from __future__ import annotations

from PySide6.QtCore import QModelIndex, QPointF, QRect, QSize, Qt, QTimer
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QFontMetrics,
    QGuiApplication,
    QKeySequence,
    QPainter,
    QPen,
    QTextCharFormat,
    QTextLayout,
    QTextOption,
)
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHeaderView,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QTableView,
)

from document_diff.core.models import DiffEntry, Segment
from document_diff.i18n import Translator
from document_diff.ui.diff_model import (
    COL_NEW_LOCATION,
    COL_NEW_TEXT,
    COL_OLD_LOCATION,
    COL_OLD_TEXT,
    COL_STATUS,
    TEXT_COLUMNS,
    DiffTableModel,
    EntryRole,
)
from document_diff.ui.theme import Theme

PADDING_X = 8
PADDING_Y = 5
LOCATION_WIDTH = 74
MAX_LOCATION_WIDTH = 190
_LOCATION_SAMPLE_ROWS = 5_000
STATUS_WIDTH = 92
#: Cells longer than this are truncated on screen (reports keep the full text).
MAX_CELL_CHARS = 20_000
_ROW_BUFFER = 12


def _utf16_length(text: str) -> int:
    """Length in UTF-16 code units, which is what Qt text positions count."""
    if text.isascii():
        return len(text)
    return len(text) + sum(1 for char in text if char > "\uffff")


def _display_text(text: str) -> str:
    # U+2028 makes QTextLayout break the line; it has the same length as "\n".
    return text.replace("\r\n", " \u2028").replace("\n", "\u2028").replace("\r", "\u2028")


class DiffDelegate(QStyledItemDelegate):
    def __init__(self, theme: Theme, translator: Translator, parent=None) -> None:
        super().__init__(parent)
        self._theme = theme
        self._translator = translator
        self._font = QFont()
        self._search = ""

    def configure(self, theme: Theme, translator: Translator) -> None:
        self._theme = theme
        self._translator = translator

    def set_font(self, font: QFont) -> None:
        self._font = QFont(font)

    @property
    def font(self) -> QFont:
        return self._font

    def set_search(self, text: str) -> None:
        self._search = text

    # -- layout ------------------------------------------------------------- #

    def _cell_content(
        self, entry: DiffEntry, column: int
    ) -> tuple[str, tuple[Segment, ...], bool] | None:
        """``(text, segments, is_old_side)`` or ``None`` if this side is absent."""
        if column == COL_OLD_TEXT:
            return None if entry.old is None else (entry.old.text, entry.old_segments, True)
        return None if entry.new is None else (entry.new.text, entry.new_segments, False)

    def _build_layout(self, entry: DiffEntry, column: int, width: int) -> QTextLayout | None:
        content = self._cell_content(entry, column)
        if content is None:
            return None
        text, segments, is_old = content
        theme = self._theme
        formats: list[QTextLayout.FormatRange] = []
        placeholder = False
        if not text:
            text = self._translator.tr("ui.blank_line")
            placeholder = True
        truncated = len(text) > MAX_CELL_CHARS
        if truncated:
            text = text[:MAX_CELL_CHARS] + " …"

        if placeholder:
            fmt = QTextCharFormat()
            fmt.setForeground(QBrush(QColor(theme.muted)))
            fmt.setFontItalic(True)
            item = QTextLayout.FormatRange()
            item.start, item.length, item.format = 0, _utf16_length(text), fmt
            formats.append(item)
        elif segments:
            fmt = QTextCharFormat()
            if is_old:
                fmt.setBackground(QBrush(QColor(theme.deleted_strong)))
                fmt.setFontStrikeOut(True)
            else:
                fmt.setBackground(QBrush(QColor(theme.added_strong)))
                fmt.setFontUnderline(True)
            position = 0
            consumed = 0
            for segment in segments:
                if consumed >= MAX_CELL_CHARS:
                    break
                piece = segment.text[: MAX_CELL_CHARS - consumed]
                length = _utf16_length(piece)
                if segment.changed and length:
                    item = QTextLayout.FormatRange()
                    item.start, item.length, item.format = position, length, fmt
                    formats.append(item)
                position += length
                consumed += len(piece)

        if self._search and not placeholder:
            needle = self._search
            haystack = text.casefold()
            if len(haystack) == len(text):  # casefold kept positions aligned
                fmt = QTextCharFormat()
                fmt.setBackground(QBrush(QColor(theme.search_bg)))
                fmt.setFontWeight(QFont.Weight.Bold)
                start = haystack.find(needle)
                while start != -1:
                    item = QTextLayout.FormatRange()
                    item.start = _utf16_length(text[:start])
                    item.length = _utf16_length(text[start : start + len(needle)])
                    item.format = fmt
                    formats.append(item)
                    start = haystack.find(needle, start + len(needle))

        layout = QTextLayout(_display_text(text), self._font)
        option = QTextOption()
        option.setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
        layout.setTextOption(option)
        layout.setFormats(formats)
        layout.beginLayout()
        height = 0.0
        line_width = max(width, 40)
        while True:
            line = layout.createLine()
            if not line.isValid():
                break
            line.setLineWidth(line_width)
            line.setPosition(QPointF(0, height))
            height += line.height()
        layout.endLayout()
        return layout

    def content_height(self, entry: DiffEntry, column: int, column_width: int) -> int:
        layout = self._build_layout(entry, column, column_width - 2 * PADDING_X)
        if layout is None:
            return 0
        return int(layout.boundingRect().height() + 0.999) + 2 * PADDING_Y

    # -- painting ----------------------------------------------------------- #

    def _background(self, entry: DiffEntry, column: int) -> QColor:
        theme = self._theme
        kind = entry.display_kind
        if column == COL_STATUS or kind == "unchanged":
            return QColor(theme.base)
        old_side = column in (COL_OLD_LOCATION, COL_OLD_TEXT)
        present = entry.old is not None if old_side else entry.new is not None
        if not present:
            return QColor(theme.missing_bg)
        return QColor(theme.kind_background(kind))

    def paint(self, painter: QPainter, option: QStyleOptionViewItem, index: QModelIndex) -> None:
        entry = index.data(EntryRole)
        if entry is None:
            return
        column = index.column()
        theme = self._theme
        rect: QRect = option.rect
        painter.save()
        painter.fillRect(rect, self._background(entry, column))

        if column in TEXT_COLUMNS:
            layout = self._build_layout(entry, column, rect.width() - 2 * PADDING_X)
            if layout is not None:
                painter.setClipRect(rect)
                painter.setPen(QColor(theme.text))
                layout.draw(painter, QPointF(rect.x() + PADDING_X, rect.y() + PADDING_Y))
        else:
            painter.setFont(self._font)
            text = index.data(Qt.ItemDataRole.DisplayRole) or ""
            if column == COL_STATUS:
                kind = entry.display_kind
                font = QFont(self._font)
                font.setBold(kind != "unchanged")
                painter.setFont(font)
                painter.setPen(QColor(theme.kind_foreground(kind)))
                flags = Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop
            else:
                painter.setPen(QColor(theme.muted))
                flags = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignTop
            painter.drawText(rect.adjusted(4, PADDING_Y, -6, 0), int(flags), text)

        # Hairline between rows; a frame (not colour fill) marks the selection.
        painter.setClipping(False)
        painter.setPen(QPen(QColor(theme.panel), 1))
        painter.drawLine(rect.bottomLeft(), rect.bottomRight())
        if option.state & QStyle.StateFlag.State_Selected:
            pen = QPen(QColor(theme.accent), 2)
            painter.setPen(pen)
            painter.drawLine(rect.topLeft(), rect.topRight())
            painter.drawLine(rect.bottomLeft(), rect.bottomRight())
        painter.restore()

    def sizeHint(self, option: QStyleOptionViewItem, index: QModelIndex) -> QSize:
        return QSize(60, option.fontMetrics.height() + 2 * PADDING_Y)


class DiffView(QTableView):
    def __init__(self, theme: Theme, translator: Translator, parent=None) -> None:
        super().__init__(parent)
        self._delegate = DiffDelegate(theme, translator, self)
        self._syncing = False
        self._location_width = LOCATION_WIDTH
        self._translator = translator
        self.setItemDelegate(self._delegate)
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setShowGrid(False)
        self.setWordWrap(False)
        self.setCornerButtonEnabled(False)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setTabKeyNavigation(False)
        self.verticalHeader().hide()
        self.verticalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
        header = self.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
        header.setHighlightSections(False)
        header.setSectionsClickable(False)
        header.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.setAccessibleName(translator.tr("ui.a11y.diff_table"))

        font = QFont(self.font())
        font.setPointSizeF(max(font.pointSizeF(), 9.0) + 1.0)
        self._delegate.set_font(font)
        self._apply_default_row_height()

        self._sync_timer = QTimer(self)
        self._sync_timer.setSingleShot(True)
        self._sync_timer.setInterval(0)
        self._sync_timer.timeout.connect(self._sync_row_heights)
        self.verticalScrollBar().valueChanged.connect(self._schedule_sync)

    # -- configuration ------------------------------------------------------ #

    def configure(self, theme: Theme, translator: Translator) -> None:
        self._translator = translator
        self._delegate.configure(theme, translator)
        self.setAccessibleName(translator.tr("ui.a11y.diff_table"))
        self.viewport().update()

    def set_search(self, text: str) -> None:
        self._delegate.set_search(text)
        self.viewport().update()

    def setModel(self, model) -> None:
        super().setModel(model)
        if model is not None:
            model.modelReset.connect(self._on_model_reset)
        self._layout_columns()

    def _apply_default_row_height(self) -> None:
        height = QFontMetrics(self._delegate.font).height() + 2 * PADDING_Y
        self.verticalHeader().setDefaultSectionSize(height)
        self.verticalHeader().setMinimumSectionSize(height)
        self._minimum_row_height = height

    # -- geometry ----------------------------------------------------------- #

    def _layout_columns(self) -> None:
        if self.model() is None:
            return
        available = self.viewport().width()
        location_width = self._location_width
        text_width = max((available - 2 * location_width - STATUS_WIDTH) // 2, 120)
        self.setColumnWidth(COL_OLD_LOCATION, location_width)
        self.setColumnWidth(COL_NEW_LOCATION, location_width)
        self.setColumnWidth(COL_STATUS, STATUS_WIDTH)
        self.setColumnWidth(COL_OLD_TEXT, text_width)
        self.setColumnWidth(COL_NEW_TEXT, text_width)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._layout_columns()
        self._schedule_sync()

    def _measure_location_width(self) -> int:
        """Wide enough for the longest location label, within sensible bounds."""
        model = self.model()
        if model is None:
            return LOCATION_WIDTH
        longest = ""
        for row in range(min(model.rowCount(), _LOCATION_SAMPLE_ROWS)):
            for column in (COL_OLD_LOCATION, COL_NEW_LOCATION):
                text = model.index(row, column).data(Qt.ItemDataRole.DisplayRole) or ""
                if len(text) > len(longest):
                    longest = text
        width = QFontMetrics(self._delegate.font).horizontalAdvance(longest) + 18
        return max(LOCATION_WIDTH, min(width, MAX_LOCATION_WIDTH))

    def _on_model_reset(self) -> None:
        self.verticalHeader().setDefaultSectionSize(self._minimum_row_height)
        self._location_width = self._measure_location_width()
        self._layout_columns()
        self._schedule_sync()

    def _schedule_sync(self, *_args) -> None:
        if not self._syncing:
            self._sync_timer.start()

    def _sync_row_heights(self) -> None:
        """Give every on-screen row the height its wrapped text needs."""
        model = self.model()
        if not isinstance(model, DiffTableModel) or self._syncing:
            return
        row_count = model.rowCount()
        if row_count == 0:
            return
        self._syncing = True
        try:
            viewport_height = self.viewport().height()
            old_width = self.columnWidth(COL_OLD_TEXT)
            new_width = self.columnWidth(COL_NEW_TEXT)
            first = max(self.rowAt(0), 0)
            row = max(first - _ROW_BUFFER, 0)
            y = self.rowViewportPosition(row)
            extra = _ROW_BUFFER
            while row < row_count:
                entry = model.entry_at(row)
                if entry is not None:
                    height = max(
                        self._delegate.content_height(entry, COL_OLD_TEXT, old_width),
                        self._delegate.content_height(entry, COL_NEW_TEXT, new_width),
                        self._minimum_row_height,
                    )
                    if self.rowHeight(row) != height:
                        self.setRowHeight(row, height)
                    y += height
                if y > viewport_height:
                    extra -= 1
                    if extra <= 0:
                        break
                row += 1
        finally:
            self._syncing = False

    # -- navigation --------------------------------------------------------- #

    def show_row(self, row: int) -> None:
        model = self.model()
        if model is None or not 0 <= row < model.rowCount():
            return
        index = model.index(row, COL_OLD_TEXT)
        self.selectRow(row)
        self.scrollTo(index, QAbstractItemView.ScrollHint.PositionAtCenter)
        # Heights near the target were estimates until now; settle, then re-centre.
        self._sync_row_heights()
        self.scrollTo(index, QAbstractItemView.ScrollHint.PositionAtCenter)
        self._sync_row_heights()

    def current_row(self) -> int:
        index = self.currentIndex()
        return index.row() if index.isValid() else -1

    # -- clipboard ---------------------------------------------------------- #

    def keyPressEvent(self, event) -> None:
        if event.matches(QKeySequence.StandardKey.Copy):
            self.copy_selection()
            event.accept()
            return
        super().keyPressEvent(event)

    def copy_selection(self) -> int:
        """Copy selected rows as tab-separated text; returns the row count."""
        model = self.model()
        selection = self.selectionModel()
        if model is None or selection is None:
            return 0
        rows = sorted({index.row() for index in selection.selectedRows()})
        lines = []
        for row in rows:
            cells = [
                str(model.index(row, column).data(Qt.ItemDataRole.DisplayRole) or "")
                for column in (COL_STATUS, COL_OLD_TEXT, COL_NEW_TEXT)
            ]
            lines.append("\t".join(cell.replace("\t", " ").replace("\n", " ") for cell in cells))
        if lines:
            QGuiApplication.clipboard().setText("\n".join(lines))
        return len(lines)
