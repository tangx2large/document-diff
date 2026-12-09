"""Parsers: content extraction, notices and error reporting per format."""

import io
import zipfile

import pytest

from document_diff.core.models import (
    DocumentFormat,
    Equation,
    ExtractionConfidence,
    Paragraph,
    Role,
    Table,
)
from document_diff.parsers.base import DocumentError
from document_diff.services.loader import load_document

from fixtures import builders


def codes(document) -> set[str]:
    return {notice.code for notice in document.notices}


def texts(document) -> list[str]:
    return [block.text for block in document.blocks if isinstance(block, Paragraph)]


# --------------------------------------------------------------------------- #
# Loader
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize(
    "name, code",
    [
        ("missing.txt", "file_not_found"),
        ("old.hwp", "legacy_hwp"),
        ("old.doc", "legacy_doc"),
        ("sheet.xlsx", "unsupported_format"),
        ("noextension", "unsupported_format"),
    ],
)
def test_loader_rejects_unsupported_input(tmp_path, name, code):
    path = tmp_path / name
    if code != "file_not_found":
        path.write_bytes(b"data")
    with pytest.raises(DocumentError) as error:
        load_document(path)
    assert error.value.code == code


def test_loader_rejects_directories(tmp_path):
    folder = tmp_path / "folder.txt"
    folder.mkdir()
    with pytest.raises(DocumentError) as error:
        load_document(folder)
    assert error.value.code == "not_a_file"


def test_loader_never_modifies_the_source(tmp_path):
    path = builders.write_docx(tmp_path / "a.docx", ["본문"])
    before = (path.read_bytes(), path.stat().st_mtime_ns)
    load_document(path)
    assert (path.read_bytes(), path.stat().st_mtime_ns) == before


# --------------------------------------------------------------------------- #
# TXT
# --------------------------------------------------------------------------- #


def test_txt_groups_lines_and_keeps_blank_lines(tmp_path):
    path = builders.write_txt(tmp_path / "a.txt", "첫 줄\n둘째 줄\n\n셋째 문단\r\n")
    document = load_document(path)
    assert document.metadata.format is DocumentFormat.TXT
    assert document.confidence is ExtractionConfidence.EXACT
    assert texts(document) == ["첫 줄\n둘째 줄", "", "셋째 문단"]
    assert [block.location.line for block in document.blocks] == [1, 3, 4]


@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig", "utf-16", "cp949"])
def test_txt_decodes_korean_encodings(tmp_path, encoding):
    path = builders.write_txt(tmp_path / "a.txt", "한글 문서\n둘째 줄", encoding)
    document = load_document(path)
    assert texts(document) == ["한글 문서\n둘째 줄"]
    if encoding == "cp949":
        assert "encoding_guessed" in codes(document)
    else:
        assert "encoding_guessed" not in codes(document)


def test_txt_empty_file_is_a_valid_empty_document(tmp_path):
    path = tmp_path / "empty.txt"
    path.write_bytes(b"")
    document = load_document(path)
    assert document.blocks == []
    assert "empty_document" in codes(document)


def test_txt_rejects_binary_data(tmp_path):
    path = tmp_path / "binary.txt"
    path.write_bytes(b"\x00\x01\x02PK\x00\x00data")
    with pytest.raises(DocumentError) as error:
        load_document(path)
    assert error.value.code == "binary_file"


# --------------------------------------------------------------------------- #
# DOCX
# --------------------------------------------------------------------------- #


def test_docx_paragraphs_and_tables(tmp_path):
    path = builders.write_docx(
        tmp_path / "a.docx", ["제목", "본문 문단입니다.", [["항목", "금액"], ["개발", "100만 원"]]]
    )
    document = load_document(path)
    assert document.confidence is ExtractionConfidence.STRUCTURED
    assert texts(document) == ["제목", "본문 문단입니다."]
    table = document.blocks[-1]
    assert isinstance(table, Table)
    assert [[cell.text for cell in row] for row in table.rows] == [
        ["항목", "금액"],
        ["개발", "100만 원"],
    ]


def _docx_with_body(tmp_path, body_xml: str, extra: dict[str, str] | None = None):
    """Rewrite document.xml of a generated DOCX with hand-written body XML."""
    source = builders.write_docx(tmp_path / "base.docx", ["placeholder"])
    target = tmp_path / "custom.docx"
    namespaces = (
        'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
        'xmlns:m="http://schemas.openxmlformats.org/officeDocument/2006/math" '
        'xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006" '
        'xmlns:wps="http://schemas.microsoft.com/office/word/2010/wordprocessingShape" '
        'xmlns:v="urn:schemas-microsoft-com:vml"'
    )
    document_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f"<w:document {namespaces}><w:body>{body_xml}</w:body></w:document>"
    )
    with zipfile.ZipFile(source) as original, zipfile.ZipFile(target, "w") as rewritten:
        for info in original.infolist():
            data = original.read(info.filename)
            if info.filename == "word/document.xml":
                data = document_xml.encode("utf-8")
            rewritten.writestr(info, data)
        for name, content in (extra or {}).items():
            rewritten.writestr(name, content)
    return target


def test_docx_tracked_changes_are_read_as_accepted(tmp_path):
    body = (
        '<w:p><w:r><w:t xml:space="preserve">대금은 </w:t></w:r>'
        "<w:del><w:r><w:delText>100</w:delText></w:r></w:del>"
        "<w:ins><w:r><w:t>150</w:t></w:r></w:ins>"
        "<w:r><w:t>만 원이다.</w:t></w:r></w:p>"
    )
    document = load_document(_docx_with_body(tmp_path, body))
    assert texts(document) == ["대금은 150만 원이다."]
    assert "tracked_changes_accepted" in codes(document)


def test_docx_breaks_tabs_hyperlinks_and_content_controls(tmp_path):
    body = (
        "<w:p><w:r><w:t>첫 줄</w:t><w:br/><w:t>둘째 줄</w:t><w:tab/><w:t>탭 뒤</w:t></w:r>"
        "<w:hyperlink><w:r><w:t> 링크</w:t></w:r></w:hyperlink></w:p>"
        "<w:sdt><w:sdtContent><w:p><w:r><w:t>콘텐츠 컨트롤</w:t></w:r></w:p></w:sdtContent></w:sdt>"
    )
    document = load_document(_docx_with_body(tmp_path, body))
    assert texts(document) == ["첫 줄\n둘째 줄\t탭 뒤 링크", "콘텐츠 컨트롤"]


def test_docx_text_box_is_extracted_once(tmp_path):
    textbox = "<w:txbxContent><w:p><w:r><w:t>글상자 안의 글</w:t></w:r></w:p></w:txbxContent>"
    body = (
        "<w:p><w:r><w:t>본문</w:t></w:r><w:r><mc:AlternateContent>"
        '<mc:Choice Requires="wps"><w:drawing>'
        f"<wps:txbx>{textbox}</wps:txbx></w:drawing></mc:Choice>"
        f"<mc:Fallback><w:pict><v:textbox>{textbox}</v:textbox></w:pict></mc:Fallback>"
        "</mc:AlternateContent></w:r></w:p>"
    )
    document = load_document(_docx_with_body(tmp_path, body))
    assert texts(document) == ["본문", "글상자 안의 글"]
    assert document.blocks[1].role is Role.TEXTBOX
    assert "textboxes_out_of_flow" in codes(document)


def test_docx_equations_keep_their_structure(tmp_path):
    body = (
        "<w:p><m:oMathPara><m:oMath><m:f><m:num><m:r><m:t>a+b</m:t></m:r></m:num>"
        "<m:den><m:r><m:t>2</m:t></m:r></m:den></m:f></m:oMath></m:oMathPara></w:p>"
        '<w:p><w:r><w:t xml:space="preserve">넓이는 </w:t></w:r><m:oMath><m:sSup>'
        "<m:e><m:r><m:t>r</m:t></m:r></m:e><m:sup><m:r><m:t>2</m:t></m:r></m:sup>"
        "</m:sSup></m:oMath></w:p>"
    )
    document = load_document(_docx_with_body(tmp_path, body))
    equation = document.blocks[0]
    assert isinstance(equation, Equation)
    assert equation.text == "(a+b)/(2)"
    assert texts(document) == ["넓이는 r^(2)"]


def test_docx_pictures_and_numbering_are_reported(tmp_path):
    body = (
        '<w:p><w:pPr><w:numPr><w:numId w:val="1"/></w:numPr></w:pPr>'
        "<w:r><w:t>목록 항목</w:t></w:r><w:r><w:drawing/></w:r></w:p>"
    )
    document = load_document(_docx_with_body(tmp_path, body))
    assert {"graphics_not_compared", "auto_numbering_not_included"} <= codes(document)


def test_docx_footnotes_are_included(tmp_path):
    footnotes = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:footnotes xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        '<w:footnote w:type="separator" w:id="-1">'
        "<w:p><w:r><w:t>구분선</w:t></w:r></w:p></w:footnote>"
        '<w:footnote w:id="1"><w:p><w:r><w:t>각주 내용</w:t></w:r></w:p></w:footnote>'
        "</w:footnotes>"
    )
    source = builders.write_docx(tmp_path / "base.docx", ["본문"])
    target = tmp_path / "notes.docx"
    with zipfile.ZipFile(source) as original, zipfile.ZipFile(target, "w") as rewritten:
        for info in original.infolist():
            data = original.read(info.filename)
            if info.filename == "[Content_Types].xml":
                data = data.replace(
                    b"</Types>",
                    b'<Override PartName="/word/footnotes.xml" ContentType="application/vnd.'
                    b'openxmlformats-officedocument.wordprocessingml.footnotes+xml"/></Types>',
                )
            elif info.filename == "word/_rels/document.xml.rels":
                data = data.replace(
                    b"</Relationships>",
                    b'<Relationship Id="rIdNotes" Type="http://schemas.openxmlformats.org/'
                    b'officeDocument/2006/relationships/footnotes" Target="footnotes.xml"/>'
                    b"</Relationships>",
                )
            rewritten.writestr(info, data)
        rewritten.writestr("word/footnotes.xml", footnotes)
    document = load_document(target)
    notes = [block for block in document.blocks if block.role is Role.FOOTNOTE]
    assert [block.text for block in notes] == ["각주 내용"]


def test_docx_truncated_file_is_reported_as_corrupted(tmp_path):
    good = builders.write_docx(tmp_path / "good.docx", ["본문"] * 50)
    broken = tmp_path / "broken.docx"
    broken.write_bytes(good.read_bytes()[:600])
    with pytest.raises(DocumentError) as error:
        load_document(broken)
    assert error.value.code == "corrupted"


def test_docx_that_is_not_a_zip(tmp_path):
    path = tmp_path / "fake.docx"
    path.write_bytes(b"this is not a word document")
    with pytest.raises(DocumentError) as error:
        load_document(path)
    assert error.value.code == "corrupted"


def test_docx_ole_container_means_encrypted_or_legacy(tmp_path):
    path = tmp_path / "protected.docx"
    path.write_bytes(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 512)
    with pytest.raises(DocumentError) as error:
        load_document(path)
    assert error.value.code == "encrypted_or_legacy_office"


# --------------------------------------------------------------------------- #
# HWPX
# --------------------------------------------------------------------------- #


def test_hwpx_paragraphs_tables_and_equations(tmp_path):
    path = builders.write_hwpx(
        tmp_path / "a.hwpx",
        [
            [
                "제목",
                "첫 줄\n둘째 줄\t탭",
                ("table", [["항목", "금액"], ["개발", "100만 원"]]),
                ("equation", "x^2 + y^2 = z^2"),
            ],
            ["둘째 구역의 문단"],
        ],
    )
    document = load_document(path)
    assert document.metadata.format is DocumentFormat.HWPX
    assert document.metadata.section_count == 2
    assert document.metadata.title == "합성 테스트 문서"
    assert texts(document) == ["제목", "첫 줄\n둘째 줄\t탭", "둘째 구역의 문단"]
    table = next(block for block in document.blocks if isinstance(block, Table))
    assert [[cell.text for cell in row] for row in table.rows] == [
        ["항목", "금액"],
        ["개발", "100만 원"],
    ]
    equation = next(block for block in document.blocks if isinstance(block, Equation))
    assert equation.text == "x^2 + y^2 = z^2"
    assert document.blocks[-1].location.section == 2
    assert codes(document) == set()


def test_hwpx_notes_headers_and_text_boxes(tmp_path):
    def sub(text):
        return "<hp:subList><hp:p><hp:run><hp:t>" + text + "</hp:t></hp:run></hp:p></hp:subList>"

    raw = (
        "<hp:t>본문</hp:t>"
        f"<hp:ctrl><hp:footNote>{sub('각주 내용')}</hp:footNote></hp:ctrl>"
        f"<hp:ctrl><hp:header>{sub('머리말 내용')}</hp:header></hp:ctrl>"
        f"<hp:rect><hp:drawText>{sub('글상자 내용')}</hp:drawText></hp:rect>"
    )
    document = load_document(builders.write_hwpx(tmp_path / "a.hwpx", [[("raw", raw)]]))
    by_role = {block.role: block.text for block in document.blocks}
    assert by_role == {
        Role.BODY: "본문",
        Role.FOOTNOTE: "각주 내용",
        Role.HEADER: "머리말 내용",
        Role.TEXTBOX: "글상자 내용",
    }
    assert "textboxes_out_of_flow" in codes(document)


def test_hwpx_unsupported_content_is_reported_not_dropped_silently(tmp_path):
    raw = (
        '<hp:t>본문<hp:insertBegin Id="1"/>삽입<hp:insertEnd Id="1"/></hp:t>'
        '<hp:pic><hp:img binaryItemIDRef="image1"/></hp:pic>'
        "<hp:futureThing><hp:p><hp:run><hp:t>알 수 없는 요소의 글</hp:t></hp:run></hp:p>"
        "</hp:futureThing>"
    )
    document = load_document(builders.write_hwpx(tmp_path / "a.hwpx", [[("raw", raw)]]))
    assert texts(document) == ["본문삽입"]
    found = {notice.code: notice for notice in document.notices}
    assert found["object_not_compared"].params == {"kind": "picture", "count": 1}
    assert "hwpx_tracked_changes_included" in found
    assert found["unknown_elements"].params["names"] == "futureThing"
    assert found["unknown_elements"].params["with_text"] == 1


def test_hwpx_newer_namespace_still_parses_with_a_warning(tmp_path):
    xml = builders.hwpx_section_xml(["새 버전 문단"]).replace(
        "http://www.hancom.co.kr/hwpml/2011/paragraph",
        "http://example.invalid/hwpml/2099/paragraph",
    )
    document = load_document(builders.write_hwpx(tmp_path / "a.hwpx", section_xml=[xml]))
    assert texts(document) == ["새 버전 문단"]
    assert "hwpx_unknown_namespace" in codes(document)


def test_hwpx_sections_missing_from_the_spine_are_still_read(tmp_path):
    extra = builders.hwpx_section_xml(["스파인에 없는 구역"]).encode("utf-8")
    path = builders.write_hwpx(
        tmp_path / "a.hwpx", [["첫 구역"]], extra_files={"Contents/section7.xml": extra}
    )
    assert texts(load_document(path)) == ["첫 구역", "스파인에 없는 구역"]


def test_hwpx_encrypted_package(tmp_path):
    manifest = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<odf:manifest xmlns:odf="urn:oasis:names:tc:opendocument:xmlns:manifest:1.0">'
        '<odf:file-entry odf:full-path="Contents/section0.xml"><odf:encryption-data/>'
        "</odf:file-entry></odf:manifest>"
    )
    path = builders.write_hwpx(
        tmp_path / "a.hwpx", [["비밀"]], extra_files={"META-INF/manifest.xml": manifest.encode()}
    )
    with pytest.raises(DocumentError) as error:
        load_document(path)
    assert error.value.code == "encrypted"


@pytest.mark.parametrize(
    "factory, code",
    [
        (lambda p: p.write_bytes(b"not a zip at all"), "corrupted"),
        (lambda p: p.write_bytes(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 64), "legacy_hwp"),
        (lambda p: builders.write_hwpx(p, [["x"]], mimetype="application/epub+zip"), "not_hwpx"),
        (lambda p: builders.write_hwpx(p, section_xml=["<hs:sec><broken"]), "corrupted"),
    ],
)
def test_hwpx_broken_input(tmp_path, factory, code):
    path = tmp_path / "bad.hwpx"
    factory(path)
    with pytest.raises(DocumentError) as error:
        load_document(path)
    assert error.value.code == code


def test_hwpx_zip_without_sections_is_not_hwpx(tmp_path):
    path = tmp_path / "other.hwpx"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("readme.txt", "hello")
    with pytest.raises(DocumentError) as error:
        load_document(path)
    assert error.value.code == "not_hwpx"


# --------------------------------------------------------------------------- #
# PDF
# --------------------------------------------------------------------------- #

WRAPPED = [
    "용역 계약서",
    "제1조 본 계약은 갑과 을 사이의 소프트웨어 개발 용역에 관하여 필요한 사항을\n"
    "정하는 것을 목적으로 하며 양 당사자는 신의에 따라 성실히 이행하여야 한다는\n"
    "점에 합의한다.",
    "제2조 계약 금액은 100만 원으로 한다.",
]


@pytest.mark.parametrize("gap", [34, 16])
def test_pdf_korean_text_and_paragraph_grouping(tmp_path, gap):
    # gap=16 means no extra space between paragraphs: only line width tells.
    path = builders.write_pdf(tmp_path / "a.pdf", [WRAPPED, ["둘째 쪽의 문단"]], gap=gap)
    document = load_document(path)
    assert document.metadata.format is DocumentFormat.PDF
    assert document.metadata.page_count == 2
    assert document.confidence is ExtractionConfidence.HEURISTIC
    assert texts(document) == [*WRAPPED, "둘째 쪽의 문단"]
    assert [block.location.page for block in document.blocks] == [1, 1, 1, 2]
    assert "pdf_heuristic_extraction" in codes(document)


def test_pdf_short_lines_stay_separate(tmp_path):
    lines = ["가. 첫째 항목", "나. 둘째 항목", "다. 셋째 항목"]
    path = builders.write_pdf(tmp_path / "list.pdf", [lines], gap=16)
    assert texts(load_document(path)) == lines


def test_pdf_scanned_document_is_rejected_with_a_clear_code(tmp_path):
    path = builders.write_scanned_pdf(tmp_path / "scan.pdf", page_count=3)
    with pytest.raises(DocumentError) as error:
        load_document(path)
    assert error.value.code == "scanned_pdf"
    assert error.value.params == {"pages": 3}


def test_pdf_partly_scanned_document_warns_about_the_pages(tmp_path):
    from pypdf import PdfReader, PdfWriter

    writer = PdfWriter()
    writer.add_page(PdfReader(io.BytesIO(builders.build_pdf([["글자가 있는 쪽"]]))).pages[0])
    writer.add_page(PdfReader(io.BytesIO(builders.build_scanned_pdf())).pages[0])
    path = tmp_path / "mixed.pdf"
    with path.open("wb") as handle:
        writer.write(handle)
    document = load_document(path)
    assert texts(document) == ["글자가 있는 쪽"]
    notice = next(n for n in document.notices if n.code == "pdf_pages_without_text")
    assert notice.params == {"pages": "2", "count": 1}


def test_pdf_encrypted_document(tmp_path):
    path = builders.write_encrypted_pdf(tmp_path / "enc.pdf", [["비밀 문서"]], "s3cret")
    with pytest.raises(DocumentError) as error:
        load_document(path)
    assert error.value.code == "encrypted"


@pytest.mark.parametrize(
    "data",
    [
        b"not a pdf",
        b"%PDF-1.7\n1 0 obj\n<< /Type /Catalog >>\nendobj\ntrailer\n<< /Root 1 0 R >>\n%%EOF",
        b"%PDF-1.4\n" + b"\x00\xff" * 200,
    ],
)
def test_pdf_damaged_files(tmp_path, data):
    path = tmp_path / "bad.pdf"
    path.write_bytes(data)
    with pytest.raises(DocumentError) as error:
        load_document(path)
    assert error.value.code == "corrupted"


def test_pdf_truncated_file(tmp_path):
    data = builders.build_pdf([["잘린 문서의 본문"] * 5])
    path = tmp_path / "cut.pdf"
    path.write_bytes(data[: len(data) // 3])
    with pytest.raises(DocumentError) as error:
        load_document(path)
    assert error.value.code in {"corrupted", "scanned_pdf"}
