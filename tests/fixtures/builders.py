"""Synthetic document builders for tests, benchmarks and screenshots.

Everything here is generated from code: no real documents, no personal data,
nothing under someone else's copyright. Names, numbers and phone numbers in
fixtures are invented.

The HWPX builder follows the public OWPML package layout. It has not been
validated by opening its output in Hancom Office.
"""

from __future__ import annotations

import io
import zipfile
import zlib
from collections.abc import Iterable, Sequence
from pathlib import Path
from xml.sax.saxutils import escape

# --------------------------------------------------------------------------- #
# TXT / DOCX
# --------------------------------------------------------------------------- #


def write_txt(path: Path, text: str, encoding: str = "utf-8") -> Path:
    path.write_bytes(text.encode(encoding))
    return path


def write_docx(path: Path, items: Iterable[str | Sequence[Sequence[str]]]) -> Path:
    """Strings become paragraphs; a list of rows becomes a table."""
    import docx

    document = docx.Document()
    for item in items:
        if isinstance(item, str):
            document.add_paragraph(item)
        else:
            rows = [list(row) for row in item]
            table = document.add_table(rows=len(rows), cols=max(len(row) for row in rows))
            for r, row in enumerate(rows):
                for c, value in enumerate(row):
                    table.cell(r, c).text = value
    document.save(str(path))
    return path


# --------------------------------------------------------------------------- #
# HWPX
# --------------------------------------------------------------------------- #

HP = "http://www.hancom.co.kr/hwpml/2011/paragraph"
HS = "http://www.hancom.co.kr/hwpml/2011/section"
_HWPX_NAMESPACES = (
    f'xmlns:hs="{HS}" xmlns:hp="{HP}" '
    'xmlns:hc="http://www.hancom.co.kr/hwpml/2011/core" '
    'xmlns:hh="http://www.hancom.co.kr/hwpml/2011/head"'
)


def _hwpx_text(text: str) -> str:
    out = []
    for char in text:
        if char == "\n":
            out.append("<hp:lineBreak/>")
        elif char == "\t":
            out.append("<hp:tab/>")
        else:
            out.append(escape(char))
    return "<hp:t>" + "".join(out) + "</hp:t>"


def _hwpx_paragraph(inner: str) -> str:
    return (
        '<hp:p id="0" paraPrIDRef="0" styleIDRef="0">'
        f'<hp:run charPrIDRef="0">{inner}</hp:run>'
        '<hp:linesegarray><hp:lineseg textpos="0" vertpos="0"/></hp:linesegarray>'
        "</hp:p>"
    )


def hwpx_section_xml(items: Iterable[object]) -> str:
    """Build one section.

    Items: ``str`` paragraph; ``("table", rows)``; ``("equation", script)``;
    ``("raw", run_inner_xml)`` for anything else a test needs.
    """
    body: list[str] = []
    for item in items:
        if isinstance(item, str):
            body.append(_hwpx_paragraph(_hwpx_text(item)))
            continue
        kind, payload = item  # type: ignore[misc]
        if kind == "table":
            rows_xml = []
            for r, row in enumerate(payload):
                cells = []
                for c, value in enumerate(row):
                    cells.append(
                        "<hp:tc><hp:subList>"
                        + _hwpx_paragraph(_hwpx_text(value))
                        + f'</hp:subList><hp:cellAddr colAddr="{c}" rowAddr="{r}"/>'
                        '<hp:cellSpan colSpan="1" rowSpan="1"/></hp:tc>'
                    )
                rows_xml.append("<hp:tr>" + "".join(cells) + "</hp:tr>")
            body.append(
                _hwpx_paragraph(
                    f'<hp:tbl rowCnt="{len(payload)}" colCnt="{len(payload[0])}">'
                    + "".join(rows_xml)
                    + "</hp:tbl>"
                )
            )
        elif kind == "equation":
            body.append(
                _hwpx_paragraph(
                    f"<hp:equation><hp:script>{escape(payload)}</hp:script></hp:equation>"
                )
            )
        elif kind == "raw":
            body.append(_hwpx_paragraph(payload))
        else:
            raise ValueError(kind)
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f"<hs:sec {_HWPX_NAMESPACES}>" + "".join(body) + "</hs:sec>"
    )


def write_hwpx(
    path: Path,
    sections: Sequence[Iterable[object]] | None = None,
    *,
    section_xml: Sequence[str | bytes] | None = None,
    extra_files: dict[str, bytes] | None = None,
    mimetype: str | None = "application/hwp+zip",
) -> Path:
    """Write an HWPX package from item lists or from raw section XML."""
    if section_xml is None:
        section_xml = [hwpx_section_xml(items) for items in (sections or [[]])]
    manifest_items = "".join(
        f'<opf:item id="section{i}" href="Contents/section{i}.xml" media-type="application/xml"/>'
        for i in range(len(section_xml))
    )
    spine = "".join(f'<opf:itemref idref="section{i}"/>' for i in range(len(section_xml)))
    content_hpf = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<opf:package xmlns:opf="http://www.idpf.org/2007/opf/" version="" unique-identifier="">'
        "<opf:metadata><opf:title>합성 테스트 문서</opf:title></opf:metadata>"
        f"<opf:manifest>{manifest_items}</opf:manifest><opf:spine>{spine}</opf:spine>"
        "</opf:package>"
    )
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        if mimetype is not None:
            archive.writestr(zipfile.ZipInfo("mimetype"), mimetype)  # stored, first
        archive.writestr(
            "version.xml",
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<hv:HCFVersion xmlns:hv="http://www.hancom.co.kr/hwpml/2011/version" '
            'tagetApplication="WORDPROCESSOR" major="5" minor="1" micro="0" buildNumber="0"/>',
        )
        archive.writestr("Contents/content.hpf", content_hpf)
        archive.writestr(
            "Contents/header.xml",
            f'<?xml version="1.0" encoding="UTF-8"?><hh:head {_HWPX_NAMESPACES} version="1.4"/>',
        )
        for index, xml in enumerate(section_xml):
            archive.writestr(f"Contents/section{index}.xml", xml)
        for name, data in (extra_files or {}).items():
            archive.writestr(name, data)
    return path


# --------------------------------------------------------------------------- #
# PDF (hand-written, no third-party generator needed)
# --------------------------------------------------------------------------- #


def _pdf_assemble(objects: list[bytes]) -> bytes:
    out = io.BytesIO()
    out.write(b"%PDF-1.7\n%\xe2\xe3\xcf\xd3\n")
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(out.tell())
        out.write(f"{number} 0 obj\n".encode() + body + b"\nendobj\n")
    xref = out.tell()
    out.write(f"xref\n0 {len(objects) + 1}\n".encode())
    out.write(b"0000000000 65535 f \n")
    for offset in offsets:
        out.write(f"{offset:010d} 00000 n \n".encode())
    out.write(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    )
    return out.getvalue()


def _stream(data: bytes, extra: str = "") -> bytes:
    compressed = zlib.compress(data)
    return (
        f"<< /Length {len(compressed)} /Filter /FlateDecode {extra}>>\nstream\n".encode()
        + compressed
        + b"\nendstream"
    )


def build_pdf(pages: Sequence[Sequence[str]], *, line_pitch: int = 16, gap: int = 34) -> bytes:
    """Build a text PDF. Each page is a list of paragraphs; ``\\n`` wraps lines.

    Text uses a Type0 font with a ToUnicode map and no embedded glyphs, so any
    BMP text (including Hangul) is extractable without needing a font file.
    """
    characters = sorted({ch for page in pages for para in page for ch in para if ch != "\n"})
    if any(ord(ch) > 0xFFFF for ch in characters):
        raise ValueError("only BMP characters are supported by this builder")
    cid = {ch: index + 1 for index, ch in enumerate(characters)}

    entries = [f"<{cid[ch]:04X}> <{ord(ch):04X}>" for ch in characters]
    blocks = []
    for start in range(0, len(entries), 100):
        chunk = entries[start : start + 100]
        blocks.append(f"{len(chunk)} beginbfchar\n" + "\n".join(chunk) + "\nendbfchar")
    cmap = (
        "/CIDInit /ProcSet findresource begin\n12 dict begin\nbegincmap\n"
        "/CIDSystemInfo << /Registry (Adobe) /Ordering (UCS) /Supplement 0 >> def\n"
        "/CMapName /Adobe-Identity-UCS def\n/CMapType 2 def\n"
        "1 begincodespacerange\n<0000> <FFFF>\nendcodespacerange\n"
        + "\n".join(blocks)
        + "\nendcmap\nCMapName currentdict /CMap defineresource pop\nend\nend\n"
    )

    page_count = len(pages)
    # Object numbers: 1 catalog, 2 pages, 3 font, 4 cidfont, 5 descriptor, 6 tounicode,
    # then (page, content) pairs.
    objects: list[bytes] = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"",  # filled below
        b"<< /Type /Font /Subtype /Type0 /BaseFont /SyntheticSans /Encoding /Identity-H "
        b"/DescendantFonts [4 0 R] /ToUnicode 6 0 R >>",
        b"<< /Type /Font /Subtype /CIDFontType2 /BaseFont /SyntheticSans "
        b"/CIDSystemInfo << /Registry (Adobe) /Ordering (Identity) /Supplement 0 >> "
        b"/FontDescriptor 5 0 R /DW 600 /CIDToGIDMap /Identity >>",
        b"<< /Type /FontDescriptor /FontName /SyntheticSans /Flags 4 "
        b"/FontBBox [0 -200 1000 900] /ItalicAngle 0 /Ascent 900 /Descent -200 "
        b"/CapHeight 700 /StemV 80 >>",
        _stream(cmap.encode("ascii")),
    ]
    kids = []
    for page in pages:
        y = 780
        commands = ["BT", "/F1 11 Tf"]
        for paragraph in page:
            for line in paragraph.split("\n"):
                encoded = "".join(f"{cid[ch]:04X}" for ch in line)
                commands.append(f"1 0 0 1 72 {y} Tm <{encoded}> Tj")
                y -= line_pitch
            y -= gap - line_pitch
        commands.append("ET")
        page_number = len(objects) + 1
        kids.append(f"{page_number} 0 R")
        objects.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
            f"/Resources << /Font << /F1 3 0 R >> >> /Contents {page_number + 1} 0 R >>".encode()
        )
        objects.append(_stream("\n".join(commands).encode("ascii")))
    objects[1] = f"<< /Type /Pages /Kids [{' '.join(kids)}] /Count {page_count} >>".encode()
    return _pdf_assemble(objects)


def write_pdf(path: Path, pages: Sequence[Sequence[str]], **options: int) -> Path:
    path.write_bytes(build_pdf(pages, **options))
    return path


def build_scanned_pdf(page_count: int = 1) -> bytes:
    """A PDF whose pages contain only a bitmap, like a scan without OCR."""
    image = _stream(
        bytes([200] * 64),
        "/Type /XObject /Subtype /Image /Width 8 /Height 8 "
        "/ColorSpace /DeviceGray /BitsPerComponent 8 ",
    )
    objects: list[bytes] = [b"<< /Type /Catalog /Pages 2 0 R >>", b"", image]
    kids = []
    for _ in range(page_count):
        page_number = len(objects) + 1
        kids.append(f"{page_number} 0 R")
        objects.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
            f"/Resources << /XObject << /Im1 3 0 R >> >> "
            f"/Contents {page_number + 1} 0 R >>".encode()
        )
        objects.append(_stream(b"q 595 0 0 842 0 0 cm /Im1 Do Q"))
    objects[1] = f"<< /Type /Pages /Kids [{' '.join(kids)}] /Count {page_count} >>".encode()
    return _pdf_assemble(objects)


def write_scanned_pdf(path: Path, page_count: int = 1) -> Path:
    path.write_bytes(build_scanned_pdf(page_count))
    return path


def write_encrypted_pdf(path: Path, pages: Sequence[Sequence[str]], password: str) -> Path:
    """Encrypt with RC4 so the test needs no optional crypto dependency."""
    from pypdf import PdfReader, PdfWriter

    writer = PdfWriter()
    for page in PdfReader(io.BytesIO(build_pdf(pages))).pages:
        writer.add_page(page)
    writer.encrypt(user_password=password, algorithm="RC4-128")
    with path.open("wb") as handle:
        writer.write(handle)
    return path


# --------------------------------------------------------------------------- #
# Sample content shared by integration tests and screenshots
# --------------------------------------------------------------------------- #

CONTRACT_OLD = [
    "용역 계약서",
    "제1조 (목적) 본 계약은 갑과 을 사이의 소프트웨어 개발 용역에 관한 사항을 정한다.",
    "제2조 (계약 금액) 계약 금액은 100만 원으로 하며, 부가가치세는 별도로 한다.",
    "제3조 (계약 기간) 계약 기간은 2024년 3월 1일부터 2024년 8월 31일까지로 한다.",
    "제4조 (지체상금) 납품이 지연될 경우 지연 일수 1일당 계약 금액의 0.1%를 지급한다.",
    "제5조 (검수) 을은 납품 후 10일 이내에 검수 결과를 통지한다.",
    "제6조 (비밀 유지) 양 당사자는 계약 이행 중 알게 된 정보를 제3자에게 누설하지 않는다.",
    "제7조 (연락처) 담당자 연락처는 02-555-0100으로 한다.",
]

CONTRACT_NEW = [
    "용역 계약서",
    "제1조 (목적) 본 계약은 갑과 을 사이의 소프트웨어 개발 용역에 관한 사항을 정한다.",
    "제2조 (계약 금액) 계약 금액은 150만 원으로 하며, 부가가치세는 별도로 한다.",
    "제3조 (계약 기간) 계약 기간은 2024년 3월 1일부터 2024년 9월 30일까지로 한다.",
    "제4조 (지체상금) 납품이 지연될 경우 지연 일수 1일당 계약 금액의 0.2%를 지급한다.",
    "제5조 (검수) 을은 납품 후 14일 이내에 검수 결과를 서면으로 통지한다.",
    "제6조 (비밀 유지) 양 당사자는 계약 이행 중 알게 된 정보를 제3자에게 누설하지 않는다.",
    "제7조 (연락처) 담당자 연락처는 02-555-0199로 한다.",
    "제8조 (분쟁 해결) 본 계약과 관련한 분쟁은 서울중앙지방법원을 관할 법원으로 한다.",
]
