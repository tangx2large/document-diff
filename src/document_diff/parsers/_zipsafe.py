"""Defensive ZIP access for DOCX and HWPX containers.

Nothing is ever extracted to disk. Archives are inspected before any member is
decompressed, and each read is capped, so a zip bomb fails fast with a clear
error instead of filling memory.
"""

from __future__ import annotations

import zipfile
from pathlib import Path

from document_diff.parsers.base import DocumentError, Limits

ZIP_MAGIC = b"PK\x03\x04"
OLE_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"


def read_magic(path: Path, size: int = 8) -> bytes:
    try:
        with path.open("rb") as handle:
            return handle.read(size)
    except OSError as error:
        raise DocumentError("read_error", reason=type(error).__name__) from error


def inspect_zip(archive: zipfile.ZipFile, limits: Limits) -> None:
    """Reject archives whose declared contents exceed ``limits``."""
    infos = archive.infolist()
    if len(infos) > limits.max_zip_entries:
        raise DocumentError("unsafe_archive", reason="too_many_entries", count=len(infos))
    total = 0
    for info in infos:
        if info.flag_bits & 0x1:
            raise DocumentError("encrypted")
        if info.file_size > limits.max_zip_member_bytes:
            raise DocumentError("unsafe_archive", reason="member_too_large")
        if (
            info.file_size > limits.zip_ratio_floor_bytes
            and info.file_size > limits.max_zip_ratio * max(info.compress_size, 1)
        ):
            raise DocumentError("unsafe_archive", reason="compression_ratio")
        total += info.file_size
        if total > limits.max_zip_total_bytes:
            raise DocumentError("unsafe_archive", reason="total_too_large")


def open_zip(path: Path, limits: Limits) -> zipfile.ZipFile:
    """Open and inspect ``path``; the caller closes the returned archive."""
    try:
        archive = zipfile.ZipFile(path, "r")
    except zipfile.BadZipFile as error:
        raise DocumentError("corrupted") from error
    except OSError as error:
        raise DocumentError("read_error", reason=type(error).__name__) from error
    try:
        inspect_zip(archive, limits)
    except BaseException:
        archive.close()
        raise
    return archive


def read_member(archive: zipfile.ZipFile, name: str, limits: Limits) -> bytes:
    """Read one member, refusing to return more than the per-member limit."""
    cap = limits.max_zip_member_bytes
    try:
        with archive.open(name, "r") as handle:
            data = handle.read(cap + 1)
    except KeyError as error:
        raise DocumentError("corrupted", missing=name) from error
    except (zipfile.BadZipFile, EOFError, OSError, RuntimeError, NotImplementedError) as error:
        # zlib.error is an OSError subclass on some builds; RuntimeError covers
        # password-protected members; NotImplementedError unknown compression.
        raise DocumentError("corrupted") from error
    if len(data) > cap:
        raise DocumentError("unsafe_archive", reason="member_too_large")
    return data
