"""Light and dark themes: one colour table drives the palette, QSS and diff colours."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QPointF, Qt, QTemporaryDir
from PySide6.QtGui import QColor, QPainter, QPalette, QPen, QPixmap
from PySide6.QtWidgets import QApplication


@dataclass(frozen=True, slots=True)
class Theme:
    name: str
    window: str
    base: str
    panel: str
    text: str
    muted: str
    border: str
    hover: str
    accent: str
    accent_text: str
    added_bg: str
    added_strong: str
    deleted_bg: str
    deleted_strong: str
    modified_bg: str
    moved_bg: str
    missing_bg: str
    search_bg: str
    added_fg: str
    deleted_fg: str
    modified_fg: str
    moved_fg: str

    def kind_background(self, kind: str) -> str:
        return {
            "added": self.added_bg,
            "deleted": self.deleted_bg,
            "modified": self.modified_bg,
            "moved": self.moved_bg,
        }.get(kind, self.base)

    def kind_foreground(self, kind: str) -> str:
        return {
            "added": self.added_fg,
            "deleted": self.deleted_fg,
            "modified": self.modified_fg,
            "moved": self.moved_fg,
        }.get(kind, self.muted)


LIGHT = Theme(
    name="light",
    window="#f3f5f7",
    base="#ffffff",
    panel="#eaedf0",
    text="#1c2024",
    muted="#66727d",
    border="#cfd6dc",
    hover="#e1e6ea",
    accent="#2456c8",
    accent_text="#ffffff",
    added_bg="#e3f5e8",
    added_strong="#a3dfb2",
    deleted_bg="#fde7e5",
    deleted_strong="#f4b0aa",
    modified_bg="#fff4d6",
    moved_bg="#e6eafc",
    missing_bg="#f0f2f4",
    search_bg="#ffd84a",
    added_fg="#17703a",
    deleted_fg="#b3261e",
    modified_fg="#8a5a00",
    moved_fg="#3848a8",
)

DARK = Theme(
    name="dark",
    window="#1b1e22",
    base="#15171a",
    panel="#23272c",
    text="#e3e6e9",
    muted="#98a3ad",
    border="#383f47",
    hover="#2c3238",
    accent="#7da2ff",
    accent_text="#0d1524",
    added_bg="#143320",
    added_strong="#1f6a3a",
    deleted_bg="#3d1a18",
    deleted_strong="#8a302a",
    modified_bg="#3c300f",
    moved_bg="#20284d",
    missing_bg="#1e2125",
    search_bg="#8a6d00",
    added_fg="#7ad799",
    deleted_fg="#ff9d94",
    modified_fg="#f0c35a",
    moved_fg="#a9b8ff",
)

THEMES = {"light": LIGHT, "dark": DARK}


def _stylesheet(t: Theme, check: str) -> str:
    return f"""
QCheckBox {{ spacing: 6px; }}
QCheckBox::indicator {{ width: 14px; height: 14px; border: 1px solid {t.muted};
    border-radius: 3px; background: {t.base}; }}
QCheckBox::indicator:hover {{ border-color: {t.accent}; }}
QCheckBox::indicator:checked {{ background: {t.accent}; border-color: {t.accent};
    image: url("{check}"); }}
QCheckBox::indicator:disabled {{ border-color: {t.border}; }}
QToolBar {{ border: none; border-bottom: 1px solid {t.border}; spacing: 2px; padding: 4px 6px; }}
QToolBar QToolButton {{ padding: 5px 10px; border: 1px solid transparent; border-radius: 4px; }}
QToolBar QToolButton:hover {{ background: {t.hover}; }}
QToolBar QToolButton:disabled {{ color: {t.muted}; }}
QPushButton {{ padding: 6px 14px; border: 1px solid {t.border}; border-radius: 4px;
    background: {t.base}; }}
QPushButton:hover {{ background: {t.hover}; }}
QPushButton:disabled {{ color: {t.muted}; }}
QPushButton#primary {{ background: {t.accent}; color: {t.accent_text};
    border-color: {t.accent}; font-weight: 600; padding: 6px 22px; }}
QPushButton#primary:disabled {{ background: {t.panel}; color: {t.muted};
    border-color: {t.border}; }}
QLineEdit, QComboBox {{ padding: 5px 8px; border: 1px solid {t.border}; border-radius: 4px;
    background: {t.base}; }}
QLineEdit:focus, QComboBox:focus {{ border-color: {t.accent}; }}
QTableView {{ background: {t.base}; border: 1px solid {t.border}; }}
QHeaderView::section {{ background: {t.panel}; padding: 5px 8px; border: none;
    border-bottom: 1px solid {t.border}; border-right: 1px solid {t.border}; font-weight: 600; }}
QListView {{ background: {t.base}; border: none; outline: none; }}
QListView::item {{ padding: 5px 6px; border-bottom: 1px solid {t.panel}; }}
QListView::item:selected {{ background: {t.accent}; color: {t.accent_text}; }}
QTabWidget::pane {{ border: 1px solid {t.border}; top: -1px; }}
QTabBar::tab {{ padding: 6px 12px; border: 1px solid transparent; }}
QTabBar::tab:selected {{ background: {t.base}; border-color: {t.border};
    border-bottom-color: {t.base}; font-weight: 600; }}
QFrame#picker {{ border: 1px dashed {t.border}; border-radius: 6px; background: {t.base}; }}
QFrame#picker[dragActive="true"] {{ border: 2px solid {t.accent}; }}
QLabel#pickerTitle {{ font-weight: 600; }}
QLabel#muted, QLabel#pickerHint {{ color: {t.muted}; }}
QLabel#emptyTitle {{ font-size: 16px; font-weight: 600; }}
QToolButton#chip {{ padding: 4px 9px; border: 1px solid {t.border}; border-radius: 11px;
    background: {t.base}; }}
QToolButton#chip:checked {{ background: {t.panel}; border-color: {t.accent}; }}
QToolButton#chip:!checked {{ color: {t.muted}; }}
QStatusBar {{ border-top: 1px solid {t.border}; }}
QStatusBar::item {{ border: none; }}
QProgressBar {{ border: 1px solid {t.border}; border-radius: 4px; background: {t.base};
    text-align: center; max-height: 14px; }}
QProgressBar::chunk {{ background: {t.accent}; border-radius: 3px; }}
QSplitter::handle {{ background: {t.border}; }}
"""


def apply_theme(app: QApplication, theme: Theme) -> None:
    """Apply ``theme`` to the whole application."""
    app.setStyle("Fusion")
    palette = QPalette()
    roles = {
        QPalette.ColorRole.Window: theme.window,
        QPalette.ColorRole.WindowText: theme.text,
        QPalette.ColorRole.Base: theme.base,
        QPalette.ColorRole.AlternateBase: theme.panel,
        QPalette.ColorRole.Text: theme.text,
        QPalette.ColorRole.Button: theme.panel,
        QPalette.ColorRole.ButtonText: theme.text,
        QPalette.ColorRole.ToolTipBase: theme.panel,
        QPalette.ColorRole.ToolTipText: theme.text,
        QPalette.ColorRole.Highlight: theme.accent,
        QPalette.ColorRole.HighlightedText: theme.accent_text,
        QPalette.ColorRole.PlaceholderText: theme.muted,
        QPalette.ColorRole.Link: theme.accent,
        QPalette.ColorRole.Mid: theme.border,
        QPalette.ColorRole.Dark: theme.border,
        QPalette.ColorRole.Light: theme.hover,
    }
    for role, colour in roles.items():
        palette.setColor(role, QColor(colour))
    for role in (
        QPalette.ColorRole.WindowText,
        QPalette.ColorRole.Text,
        QPalette.ColorRole.ButtonText,
    ):
        palette.setColor(QPalette.ColorGroup.Disabled, role, QColor(theme.muted))
    app.setPalette(palette)
    app.setStyleSheet(_stylesheet(theme, _check_mark(theme.accent_text)))


_icon_dir: QTemporaryDir | None = None


def _check_mark(colour: str) -> str:
    """Path of a tick image in ``colour``, drawn on first use.

    Style sheets can only take images from files. The image lives in a private
    temporary folder that Qt removes when the application exits.
    """
    global _icon_dir
    if _icon_dir is None:
        _icon_dir = QTemporaryDir()
    path = Path(_icon_dir.path()) / f"check-{colour.lstrip('#')}.png"
    if not path.exists():
        pixmap = QPixmap(32, 32)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        pen = QPen(QColor(colour), 4.5)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        painter.drawPolyline([QPointF(7, 17), QPointF(13, 23), QPointF(25, 9)])
        painter.end()
        pixmap.save(str(path), "PNG")
    return path.as_posix()
