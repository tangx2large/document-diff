"""Reports: required content, HTML injection safety, safe writing."""

import json
import re
from html.parser import HTMLParser

import pytest

from document_diff.core.diff_engine import compare_documents
from document_diff.core.models import CompareOptions, Notice, Severity
from document_diff.exporters import export_html, export_json, render_html, result_to_dict
from document_diff.i18n import LANGUAGES, Translator
from document_diff.i18n.en import MESSAGES as EN
from document_diff.i18n.ko import MESSAGES as KO
from document_diff.parsers.base import DocumentError

from conftest import diff, make_document

PAYLOADS = [
    "<script>alert('xss')</script>",
    "<img src=x onerror=alert(1)>",
    '"><svg/onload=alert(2)>',
    "</style><script>alert(3)</script>",
    "javascript:alert(4) & <b>bold</b>",
]


class _Audit(HTMLParser):
    """Collects every tag and attribute that ends up in the rendered page."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.tags: set[str] = set()
        self.attributes: set[str] = set()
        self.text: list[str] = []
        self.hrefs: list[str] = []

    def handle_starttag(self, tag, attrs):
        self.tags.add(tag)
        for name, value in attrs:
            self.attributes.add(name)
            if name == "href":
                self.hrefs.append(value or "")

    def handle_data(self, data):
        self.text.append(data)


def _hostile_result():
    old = make_document([f"원본 {p} 100만 원" for p in PAYLOADS], PAYLOADS[0] + ".txt")
    new = make_document([f"수정 {p} 150만 원" for p in PAYLOADS], '"><img src=x>.txt')
    new.notices.append(Notice("encoding_guessed", Severity.INFO, {"encoding": PAYLOADS[1]}))
    return compare_documents(old, new)


@pytest.mark.parametrize("language", sorted(LANGUAGES))
def test_html_report_escapes_everything_from_documents(language):
    page = render_html(_hostile_result(), language=language)
    audit = _Audit()
    audit.feed(page)
    # Only the tags the template itself uses may appear.
    assert audit.tags <= {
        "html",
        "head",
        "meta",
        "title",
        "style",
        "body",
        "main",
        "h1",
        "h2",
        "h3",
        "p",
        "ul",
        "li",
        "b",
        "table",
        "thead",
        "tbody",
        "tr",
        "th",
        "td",
        "ins",
        "del",
        "a",
        "footer",
    }
    assert not {name for name in audit.attributes if name.startswith("on")}
    assert "src" not in audit.attributes
    assert all(href.startswith("#c") for href in audit.hrefs)
    # The payloads survive as visible text, not as markup.
    visible = "".join(audit.text)
    for payload in PAYLOADS:
        assert payload in visible
    assert "<script" not in page.lower()


def test_html_report_is_self_contained():
    page = render_html(_hostile_result())
    assert "Content-Security-Policy" in page and "default-src 'none'" in page
    assert not re.search(r"""(?:src|href)\s*=\s*["']?(?:https?:)?//""", page, re.IGNORECASE)
    assert "<script" not in page.lower()
    assert "@import" not in page and "url(" not in page


def test_html_report_contains_required_sections():
    result = diff(
        ["제1조 금액은 100만 원", "제2조 그대로"],
        ["제1조 금액은 150만 원", "제2조 그대로", "제3조 추가"],
        ignore_whitespace=True,
    )
    page = render_html(result, language="ko")
    for expected in (
        "old.txt",
        "new.txt",  # document names
        "공백 차이 무시",  # options
        "비교 시각",
        str(result.created_at.year),
        "변경 요약",
        "상세 변경 목록",
        "중요 변경사항",
        "경고 및 분석 제한 사항",
        "100만 원",
        "150만 원",
        "+ 추가",
        "~ 수정",  # symbol + word, not colour alone
        "<del>100</del>",
        "<ins>150</ins>",
    ):
        assert expected in page, expected


def test_html_report_for_identical_documents():
    page = render_html(diff(["같은 내용"], ["같은 내용"]), language="en")
    assert "same content" in page


def test_json_report_structure():
    result = diff(
        ["제1조 금액은 100만 원", "제2조 그대로"],
        ["제1조 금액은 150만 원", "제2조 그대로", "제3조 기간은 30일"],
    )
    data = json.loads(json.dumps(result_to_dict(result, language="en")))
    assert data["schema_version"] == 1
    assert data["documents"]["old"]["file_name"] == "old.txt"
    assert data["options"] == {
        "ignore_whitespace": False,
        "ignore_line_breaks": False,
        "ignore_case": False,
        "unicode_nfc": True,
        "granularity": "word",
        "detect_moves": True,
    }
    assert data["summary"] == {
        "added": 1,
        "deleted": 0,
        "modified": 1,
        "unchanged": 1,
        "moved": 0,
        "significant": 2,
        "identical": False,
    }
    assert [change["type"] for change in data["changes"]] == ["modified", "added"]
    modified = data["changes"][0]
    assert modified["old"]["segments"] == [
        {"text": "제1조 금액은 ", "changed": False},
        {"text": "100", "changed": True},
        {"text": "만 원", "changed": False},
    ]
    assert data["significant_changes"][0] == {
        "entry_index": 0,
        "category": "money",
        "type": "modified",
        "old_value": "100만 원",
        "new_value": "150만 원",
    }
    # The added clause contributes its value (30일) but not its own label (제3조).
    assert data["significant_changes"][1] == {
        "entry_index": 2,
        "category": "quantity",
        "type": "added",
        "old_value": None,
        "new_value": "30일",
    }
    assert set(data["notices"]) == {"old", "new", "comparison"}
    assert "T" in data["created_at"]


def test_json_report_keeps_hostile_text_as_data():
    data = result_to_dict(_hostile_result())
    assert data["documents"]["new"]["file_name"] == '"><img src=x>.txt'
    assert PAYLOADS[0] in data["changes"][0]["old"]["text"]
    assert data["notices"]["new"][0]["message"]


def test_reports_are_written_atomically_and_never_over_a_source(tmp_path):
    source = tmp_path / "source.txt"
    source.write_text("원본", encoding="utf-8")
    result = diff(["계약 금액은 100만 원이다."], ["계약 금액은 150만 원이다."])
    html_path = export_html(result, tmp_path / "out" / "report.html", protected=[source])
    json_path = export_json(result, tmp_path / "out" / "report.json", protected=[source])
    assert html_path.read_text(encoding="utf-8").startswith("<!DOCTYPE html>")
    assert json.loads(json_path.read_text(encoding="utf-8"))["summary"]["modified"] == 1
    assert sorted(p.name for p in (tmp_path / "out").iterdir()) == ["report.html", "report.json"]
    with pytest.raises(DocumentError) as error:
        export_html(result, source, protected=[source])
    assert error.value.code == "output_is_input"
    assert source.read_text(encoding="utf-8") == "원본"


def test_message_catalogues_have_the_same_keys_and_placeholders():
    assert set(KO) == set(EN)
    placeholder = re.compile(r"\{(\w+)\}")
    for key in KO:
        assert set(placeholder.findall(KO[key])) == set(placeholder.findall(EN[key])), key


def test_every_code_the_engine_can_emit_has_a_message():
    import pathlib

    import document_diff

    source = "\n".join(
        path.read_text(encoding="utf-8")
        for path in pathlib.Path(document_diff.__file__).parent.rglob("*.py")
        if "i18n" not in path.parts
    )
    for code in set(re.findall(r'DocumentError\(\s*"(\w+)"', source)):
        assert f"error.{code}" in KO, code
    for code in set(re.findall(r'Notice\(\s*"(\w+)"', source)):
        assert f"notice.{code}" in KO, code
    # Only complete literal keys: tr("a.b") or tr("a.b", ...), not tr("a." + x).
    for key in set(re.findall(r'tr\(\s*"([\w.]+)"\s*[,)]', source)):
        assert key in KO, key


def test_translator_formats_locations_errors_and_notices():
    result = diff(["가"], ["나"], granularity="word")
    assert result  # options accept plain strings for StrEnum fields
    ko, en = Translator("ko"), Translator("en")
    assert ko.error("file_too_large", {"size": 3 * 1024 * 1024, "limit": 1024 * 1024}) == (
        "파일이 너무 큽니다(3 MB). 최대 1 MB까지 열 수 있습니다."
    )
    assert "scanned" in en.error("scanned_pdf", {"pages": 2})
    assert "nonexistent_code" in en.error("nonexistent_code")
    notice = Notice("object_not_compared", Severity.WARNING, {"kind": "picture", "count": 2})
    assert ko.notice(notice) == "그림 2개는 비교하지 않습니다."
    assert Translator("xx").language == "ko"
    assert CompareOptions().unicode_nfc is True
