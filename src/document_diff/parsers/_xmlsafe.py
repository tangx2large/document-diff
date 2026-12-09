"""XML parsing that refuses DTDs, and therefore entity attacks.

XXE (external entities) and "billion laughs" (recursive internal entities) both
require a ``<!DOCTYPE ...>`` declaration. Office formats never need one, so the
simplest robust defence is to reject any document that has one.

The check is done by expat itself in a first pass, which sees the document the
same way the real parser will, whatever its encoding. Only then is the tree
built with the fast C parser.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from xml.parsers import expat

from document_diff.parsers.base import DocumentError


class _ForbiddenXml(Exception):
    pass


def _forbid(*_args: object) -> None:
    raise _ForbiddenXml


def check_xml(data: bytes) -> None:
    """Validate ``data`` without building a tree.

    Raises ``DocumentError("unsafe_xml")`` if the document declares a DTD or
    entities, and ``DocumentError("corrupted")`` if it is not well-formed.
    """
    guard = expat.ParserCreate()
    guard.StartDoctypeDeclHandler = _forbid
    guard.EntityDeclHandler = _forbid
    guard.UnparsedEntityDeclHandler = _forbid
    guard.ExternalEntityRefHandler = _forbid
    try:
        guard.Parse(data, True)
    except _ForbiddenXml as error:
        raise DocumentError("unsafe_xml") from error
    except expat.ExpatError as error:
        raise DocumentError("corrupted", reason="xml") from error


def parse_xml(data: bytes) -> ET.Element:
    """Parse ``data`` and return the root element (see :func:`check_xml`)."""
    check_xml(data)
    try:
        return ET.fromstring(data)  # noqa: S314 - DTDs were rejected above
    except ET.ParseError as error:
        raise DocumentError("corrupted", reason="xml") from error


def local_name(tag: object) -> str:
    """``{namespace}name`` -> ``name``. Comments/PIs yield ``""``."""
    if not isinstance(tag, str):
        return ""
    return tag.rsplit("}", 1)[-1]


def namespace_of(tag: object) -> str:
    if isinstance(tag, str) and tag.startswith("{"):
        return tag[1:].split("}", 1)[0]
    return ""
