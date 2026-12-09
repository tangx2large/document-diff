"""Hostile input: zip bombs, XML entity attacks, oversized files, path safety."""

import logging
import zipfile

import pytest

from document_diff.parsers._xmlsafe import parse_xml
from document_diff.parsers.base import MIB, DocumentError, Limits
from document_diff.services.loader import load_document

from fixtures import builders

XXE = (
    '<?xml version="1.0"?>'
    '<!DOCTYPE hs:sec [<!ENTITY xxe SYSTEM "file:///c:/windows/win.ini">]>'
    '<hs:sec xmlns:hs="http://www.hancom.co.kr/hwpml/2011/section" '
    'xmlns:hp="http://www.hancom.co.kr/hwpml/2011/paragraph">'
    "<hp:p><hp:run><hp:t>&xxe;</hp:t></hp:run></hp:p></hs:sec>"
)
BILLION_LAUGHS = (
    '<?xml version="1.0"?><!DOCTYPE lolz ['
    '<!ENTITY lol "lol">'
    '<!ENTITY lol2 "&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;">'
    '<!ENTITY lol3 "&lol2;&lol2;&lol2;&lol2;&lol2;&lol2;&lol2;&lol2;&lol2;&lol2;">'
    '<!ENTITY lol4 "&lol3;&lol3;&lol3;&lol3;&lol3;&lol3;&lol3;&lol3;&lol3;&lol3;">'
    "]><lolz>&lol4;</lolz>"
)


@pytest.mark.parametrize("payload", [XXE, BILLION_LAUGHS])
def test_xml_with_a_dtd_is_refused(payload):
    with pytest.raises(DocumentError) as error:
        parse_xml(payload.encode("utf-8"))
    assert error.value.code == "unsafe_xml"


def test_dtd_check_is_not_fooled_by_encoding():
    with pytest.raises(DocumentError) as error:
        parse_xml(XXE.replace('<?xml version="1.0"?>', "").encode("utf-16"))
    assert error.value.code == "unsafe_xml"


def test_malformed_xml_is_corrupted_not_a_crash():
    with pytest.raises(DocumentError) as error:
        parse_xml(b"<a><b></a>")
    assert error.value.code == "corrupted"


@pytest.mark.parametrize("payload", [XXE, BILLION_LAUGHS])
def test_hwpx_entity_attacks_are_refused(tmp_path, payload):
    path = builders.write_hwpx(tmp_path / "evil.hwpx", section_xml=[payload])
    with pytest.raises(DocumentError) as error:
        load_document(path)
    assert error.value.code == "unsafe_xml"


def test_docx_entity_attack_is_refused(tmp_path):
    source = builders.write_docx(tmp_path / "base.docx", ["본문"])
    target = tmp_path / "evil.docx"
    evil = (
        '<?xml version="1.0"?><!DOCTYPE d [<!ENTITY x SYSTEM "file:///c:/windows/win.ini">]>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        "<w:body><w:p><w:r><w:t>&x;</w:t></w:r></w:p></w:body></w:document>"
    )
    with zipfile.ZipFile(source) as original, zipfile.ZipFile(target, "w") as rewritten:
        for info in original.infolist():
            data = original.read(info.filename)
            rewritten.writestr(info, evil if info.filename == "word/document.xml" else data)
    with pytest.raises(DocumentError) as error:
        load_document(target)
    assert error.value.code == "unsafe_xml"


def _zip_bomb(path, member: str, size: int, base=None):
    """An archive whose ``member`` expands to ``size`` bytes of zeros."""
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        if base is not None:
            with zipfile.ZipFile(base) as original:
                for info in original.infolist():
                    if info.filename != member:
                        archive.writestr(info, original.read(info.filename))
        archive.writestr(member, b"\x00" * size)
    return path


def test_hwpx_zip_bomb_is_caught_by_compression_ratio(tmp_path):
    base = builders.write_hwpx(tmp_path / "base.hwpx", [["본문"]])
    bomb = _zip_bomb(tmp_path / "bomb.hwpx", "Contents/section0.xml", 16 * MIB, base)
    assert bomb.stat().st_size < 200_000  # tiny on disk, huge when expanded
    with pytest.raises(DocumentError) as error:
        load_document(bomb)
    assert error.value.code == "unsafe_archive"
    assert error.value.params["reason"] == "compression_ratio"


def test_docx_zip_bomb_is_caught_before_python_docx_runs(tmp_path):
    base = builders.write_docx(tmp_path / "base.docx", ["본문"])
    bomb = _zip_bomb(tmp_path / "bomb.docx", "word/media/image1.bin", 16 * MIB, base)
    with pytest.raises(DocumentError) as error:
        load_document(bomb)
    assert error.value.code == "unsafe_archive"


@pytest.mark.parametrize(
    "limits, reason",
    [
        (Limits(max_zip_entries=3), "too_many_entries"),
        (Limits(max_zip_total_bytes=64), "total_too_large"),
        (Limits(max_zip_member_bytes=32), "member_too_large"),
    ],
)
def test_archive_limits(tmp_path, limits, reason):
    path = builders.write_hwpx(tmp_path / "a.hwpx", [["문단 " * 50]])
    with pytest.raises(DocumentError) as error:
        load_document(path, limits)
    assert error.value.code == "unsafe_archive"
    assert error.value.params["reason"] == reason


def test_zip_entries_with_traversal_names_are_never_written_to_disk(tmp_path):
    marker = tmp_path / "escaped.txt"
    path = builders.write_hwpx(
        tmp_path / "a.hwpx", [["본문"]], extra_files={"../escaped.txt": b"x", "/abs.txt": b"x"}
    )
    load_document(path)
    assert not marker.exists()
    assert sorted(p.name for p in tmp_path.iterdir()) == ["a.hwpx"]


def test_file_size_limits(tmp_path):
    path = builders.write_txt(tmp_path / "big.txt", "가" * 4096)
    with pytest.raises(DocumentError) as error:
        load_document(path, Limits(max_file_bytes=1024))
    assert error.value.code == "file_too_large"
    with pytest.raises(DocumentError) as error:
        load_document(path, Limits(max_text_file_bytes=1024))
    assert error.value.code == "file_too_large"


def test_pdf_page_limit(tmp_path):
    path = builders.write_pdf(tmp_path / "pages.pdf", [["쪽"]] * 5)
    with pytest.raises(DocumentError) as error:
        load_document(path, Limits(max_pdf_pages=3))
    assert error.value.code == "too_many_pages"


def test_errors_and_logs_never_contain_document_text(tmp_path, caplog):
    secret = "극비-문서-본문-7f3a"
    path = builders.write_hwpx(tmp_path / "secret-name.hwpx", section_xml=[f"<a>{secret}<b></a>"])
    with caplog.at_level(logging.DEBUG), pytest.raises(DocumentError) as error:
        load_document(path)
    assert secret not in str(error.value)
    assert secret not in caplog.text
    assert "secret-name" not in caplog.text


# --------------------------------------------------------------------------- #
# Local-only processing
# --------------------------------------------------------------------------- #


def test_the_package_contains_no_networking_or_process_spawning_code():
    """Everything stays on this computer: nothing in the package can send it away."""
    import ast
    import pathlib

    import document_diff

    forbidden = {
        "socket", "ssl", "http", "urllib", "ftplib", "smtplib", "telnetlib", "xmlrpc",
        "requests", "httpx", "aiohttp", "websockets", "subprocess", "multiprocessing",
        "webbrowser", "ctypes",
    }  # fmt: skip
    package = pathlib.Path(document_diff.__file__).parent
    offenders = []
    for path in package.rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            names = []
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module:
                names = [node.module] + [f"{node.module}.{alias.name}" for alias in node.names]
            for name in names:
                parts = name.split(".")
                if parts[0] in forbidden or "QtNetwork" in parts or "QtWebEngine" in name:
                    offenders.append(f"{path.name}: {name}")
    assert offenders == []


def test_a_source_document_is_left_untouched_by_a_comparison(tmp_path):
    old = builders.write_docx(tmp_path / "old.docx", builders.CONTRACT_OLD)
    new = builders.write_hwpx(tmp_path / "new.hwpx", [builders.CONTRACT_NEW])
    before = {path: (path.read_bytes(), path.stat().st_mtime_ns) for path in (old, new)}
    from document_diff.services import compare_files

    compare_files(old, new)
    assert {path: (path.read_bytes(), path.stat().st_mtime_ns) for path in (old, new)} == before
    assert sorted(item.name for item in tmp_path.iterdir()) == ["new.hwpx", "old.docx"]
