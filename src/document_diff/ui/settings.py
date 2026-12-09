"""User preferences, stored in an INI file under the user's profile.

Only interface preferences are stored: language, theme, comparison options,
window geometry and the last folder used in a file dialog. No document names,
no document content, and no list of recent files.
"""

from __future__ import annotations

from PySide6.QtCore import QByteArray, QSettings

from document_diff.core.models import CompareOptions, Granularity
from document_diff.i18n import DEFAULT_LANGUAGE, LANGUAGES
from document_diff.ui.theme import THEMES

ORGANIZATION = "DocumentDiff"
APPLICATION = "DocumentDiff"


def _as_bool(value: object, default: bool) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() in ("1", "true", "yes", "on")
    return default


class AppSettings:
    def __init__(self, store: QSettings | None = None) -> None:
        self._store = store or QSettings(
            QSettings.Format.IniFormat, QSettings.Scope.UserScope, ORGANIZATION, APPLICATION
        )

    @property
    def language(self) -> str:
        value = str(self._store.value("ui/language", DEFAULT_LANGUAGE))
        return value if value in LANGUAGES else DEFAULT_LANGUAGE

    @language.setter
    def language(self, value: str) -> None:
        self._store.setValue("ui/language", value)

    @property
    def theme(self) -> str:
        value = str(self._store.value("ui/theme", "light"))
        return value if value in THEMES else "light"

    @theme.setter
    def theme(self, value: str) -> None:
        self._store.setValue("ui/theme", value)

    @property
    def last_directory(self) -> str:
        return str(self._store.value("ui/last_directory", ""))

    @last_directory.setter
    def last_directory(self, value: str) -> None:
        self._store.setValue("ui/last_directory", value)

    @property
    def geometry(self) -> QByteArray | None:
        value = self._store.value("ui/geometry")
        return value if isinstance(value, QByteArray) else None

    @geometry.setter
    def geometry(self, value: QByteArray) -> None:
        self._store.setValue("ui/geometry", value)

    @property
    def options(self) -> CompareOptions:
        store = self._store
        try:
            granularity = Granularity(str(store.value("compare/granularity", "word")))
        except ValueError:
            granularity = Granularity.WORD
        return CompareOptions(
            ignore_whitespace=_as_bool(store.value("compare/ignore_whitespace"), False),
            ignore_line_breaks=_as_bool(store.value("compare/ignore_line_breaks"), False),
            ignore_case=_as_bool(store.value("compare/ignore_case"), False),
            unicode_nfc=_as_bool(store.value("compare/unicode_nfc"), True),
            granularity=granularity,
        )

    @options.setter
    def options(self, value: CompareOptions) -> None:
        store = self._store
        store.setValue("compare/ignore_whitespace", value.ignore_whitespace)
        store.setValue("compare/ignore_line_breaks", value.ignore_line_breaks)
        store.setValue("compare/ignore_case", value.ignore_case)
        store.setValue("compare/unicode_nfc", value.unicode_nfc)
        store.setValue("compare/granularity", value.granularity.value)

    def sync(self) -> None:
        self._store.sync()
