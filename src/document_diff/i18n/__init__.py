"""Message catalogues (Korean and English) and the translator.

The core never produces user-facing sentences; it emits codes. This module is
the one place where codes become text, for the GUI, the CLI and reports alike.
"""

from __future__ import annotations

from collections.abc import Mapping

from document_diff.core.models import Notice, SourceLocation
from document_diff.i18n.en import MESSAGES as _EN
from document_diff.i18n.ko import MESSAGES as _KO

LANGUAGES: dict[str, str] = {"ko": "한국어", "en": "English"}
DEFAULT_LANGUAGE = "ko"
_CATALOGUES: dict[str, Mapping[str, str]] = {"ko": _KO, "en": _EN}


class _SafeDict(dict):
    """Leaves unknown placeholders visible instead of raising."""

    def __missing__(self, key: str) -> str:
        return "{" + key + "}"


class Translator:
    def __init__(self, language: str = DEFAULT_LANGUAGE) -> None:
        self.language = language if language in _CATALOGUES else DEFAULT_LANGUAGE

    def has(self, key: str) -> bool:
        return key in _CATALOGUES[self.language] or key in _EN

    def tr(self, key: str, **params: object) -> str:
        """Translate ``key``; falls back to English, then to the key itself."""
        template = _CATALOGUES[self.language].get(key)
        if template is None:
            template = _EN.get(key, key)
        if not params:
            return template
        try:
            return template.format_map(_SafeDict(params))
        except (ValueError, IndexError):
            return template

    def notice(self, notice: Notice) -> str:
        params = dict(notice.params)
        kind = params.get("kind")
        if isinstance(kind, str):
            params["kind"] = self.tr(f"object.{kind}")
        key = f"notice.{notice.code}"
        return self.tr(key, **params) if self.has(key) else notice.code

    def error(self, code: str, params: Mapping[str, object] | None = None) -> str:
        key = f"error.{code}"
        values = dict(params or {})
        for name in ("size", "limit"):
            value = values.get(name)
            if isinstance(value, int):
                values[f"{name}_mb"] = f"{value / (1024 * 1024):.0f}"
        if not self.has(key):
            return self.tr("error.unknown", code=code)
        return self.tr(key, **values)

    def location(self, location: SourceLocation | None) -> str:
        """Compact position label such as ``3쪽 ¶12`` or ``L42``."""
        if location is None:
            return ""
        parts: list[str] = []
        if location.page is not None:
            parts.append(self.tr("loc.page", n=location.page))
        elif location.section is not None:
            parts.append(self.tr("loc.section", n=location.section))
        if location.table is not None:
            parts.append(self.tr("loc.table", n=location.table))
            if location.row is not None:
                parts.append(self.tr("loc.row", n=location.row))
        elif location.line is not None:
            parts.append(self.tr("loc.line", n=location.line))
        elif location.paragraph is not None:
            parts.append(self.tr("loc.paragraph", n=location.paragraph))
        return " ".join(parts)


__all__ = ["DEFAULT_LANGUAGE", "LANGUAGES", "Translator"]
