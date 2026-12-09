"""Document selection area with file dialog and drag-and-drop."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from document_diff.i18n import Translator
from document_diff.parsers import SUPPORTED_EXTENSIONS


def local_files_from_mime(mime_data) -> list[str]:
    """Local file paths carried by a drag, in order."""
    if not mime_data.hasUrls():
        return []
    paths = []
    for url in mime_data.urls():
        if url.isLocalFile():
            path = Path(url.toLocalFile())
            if path.is_file():
                paths.append(str(path))  # native separators
    return paths


def dialog_filter(translator: Translator) -> str:
    patterns = " ".join(f"*{extension}" for extension in SUPPORTED_EXTENSIONS)
    return (
        f"{translator.tr('ui.dialog.filter_supported')} ({patterns});;"
        f"{translator.tr('ui.dialog.filter_all')} (*)"
    )


class FilePicker(QFrame):
    """Shows the chosen file and lets the user pick or drop another one."""

    browse_requested = Signal()
    file_dropped = Signal(str)

    def __init__(self, title_key: str, translator: Translator, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("picker")
        self.setAcceptDrops(True)
        self._title_key = title_key
        self._translator = translator
        self._path = ""

        self._title = QLabel()
        self._title.setObjectName("pickerTitle")
        self._name = QLabel()
        self._name.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self._name.setMinimumWidth(80)
        self._hint = QLabel()
        self._hint.setObjectName("pickerHint")
        self._button = QPushButton()
        self._button.clicked.connect(self.browse_requested)

        text_column = QVBoxLayout()
        text_column.setSpacing(2)
        text_column.addWidget(self._title)
        text_column.addWidget(self._name)
        text_column.addWidget(self._hint)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 8, 12, 8)
        layout.addLayout(text_column, 1)
        layout.addWidget(self._button, 0, Qt.AlignmentFlag.AlignVCenter)
        self.retranslate(translator)

    @property
    def path(self) -> str:
        return self._path

    def set_path(self, path: str) -> None:
        self._path = path
        self._refresh()

    def set_enabled_for_input(self, enabled: bool) -> None:
        self._button.setEnabled(enabled)
        self.setAcceptDrops(enabled)

    def retranslate(self, translator: Translator) -> None:
        self._translator = translator
        self._title.setText(translator.tr(self._title_key))
        self._button.setText(translator.tr("ui.picker.browse"))
        self._button.setAccessibleName(
            f"{translator.tr(self._title_key)}: {translator.tr('ui.picker.browse')}"
        )
        self._refresh()

    def _refresh(self) -> None:
        tr = self._translator.tr
        if self._path:
            path = Path(self._path)
            self._name.setText(path.name)
            self._name.setToolTip(str(path))
            self._hint.setText(str(path.parent))
        else:
            self._name.setText(tr("ui.picker.placeholder"))
            self._name.setToolTip("")
            self._hint.setText(tr("ui.picker.formats"))

    # -- drag and drop ------------------------------------------------------ #

    def _set_drag_active(self, active: bool) -> None:
        self.setProperty("dragActive", "true" if active else "false")
        self.style().unpolish(self)
        self.style().polish(self)

    def dragEnterEvent(self, event) -> None:
        if local_files_from_mime(event.mimeData()):
            event.acceptProposedAction()
            self._set_drag_active(True)
        else:
            event.ignore()

    def dragLeaveEvent(self, event) -> None:
        self._set_drag_active(False)
        super().dragLeaveEvent(event)

    def dropEvent(self, event) -> None:
        self._set_drag_active(False)
        paths = local_files_from_mime(event.mimeData())
        if paths:
            event.acceptProposedAction()
            self.file_dropped.emit(paths[0])
        else:
            event.ignore()
