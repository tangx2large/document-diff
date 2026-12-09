"""File-to-result tests across formats, the CLI, and larger documents."""

import json
import time

import pytest

from document_diff.cli import main as cli_main
from document_diff.core.cancellation import CancelToken, OperationCancelled
from document_diff.core.models import ChangeType, CompareOptions
from document_diff.core.models import SignificanceCategory as C
from document_diff.parsers.base import DocumentError
from document_diff.services import compare_files

from fixtures import builders

OLD, NEW = builders.CONTRACT_OLD, builders.CONTRACT_NEW

#: What changed between CONTRACT_OLD and CONTRACT_NEW, by construction.
EXPECTED_SIGNIFICANT = [
    (C.MONEY, "100만 원", "150만 원"),
    (C.DATE, "2024년 8월 31일", "2024년 9월 30일"),
    (C.PERCENT, "0.1%", "0.2%"),
    (C.QUANTITY, "10일", "14일"),
    (C.PHONE, "02-555-0100", "02-555-0199"),
]


def _wrap(paragraph: str, width: int = 34) -> str:
    """Hard-wrap at word boundaries, giving the ragged lines a real page has."""
    lines, current = [], ""
    for word in paragraph.split(" "):
        candidate = f"{current} {word}".strip()
        if len(candidate) > width and current:
            lines.append(current)
            current = word
        else:
            current = candidate
    lines.append(current)
    return "\n".join(lines)


def _write(tmp_path, name: str, paragraphs: list[str]):
    path = tmp_path / name
    if name.endswith(".txt"):
        return builders.write_txt(path, "\n".join(paragraphs))
    if name.endswith(".docx"):
        return builders.write_docx(path, paragraphs)
    if name.endswith(".hwpx"):
        return builders.write_hwpx(path, [paragraphs])
    return builders.write_pdf(path, [[_wrap(p) for p in paragraphs]])


def _modified_significant(result):
    return [
        (c.category, c.old_value, c.new_value)
        for c in result.significant_changes
        if c.type is ChangeType.MODIFIED
    ]


@pytest.mark.parametrize("extension", ["txt", "docx", "hwpx", "pdf"])
def test_same_format_contract_revision(tmp_path, extension):
    old = _write(tmp_path, f"old.{extension}", OLD)
    new = _write(tmp_path, f"new.{extension}", NEW)
    result = compare_files(old, new, CompareOptions(ignore_line_breaks=extension == "pdf"))
    assert result.summary.modified == 5
    assert result.summary.added == 1
    assert result.summary.deleted == 0
    # Title, 제1조 and 제6조 are untouched. Between two PDFs the title has no
    # full stop and no reliable paragraph boundary, so it stays on 제1조's row.
    assert result.summary.unchanged == (2 if extension == "pdf" else 3)
    assert _modified_significant(result) == EXPECTED_SIGNIFICANT


@pytest.mark.parametrize(
    "left, right",
    [("txt", "docx"), ("docx", "hwpx"), ("hwpx", "txt"), ("pdf", "docx"), ("hwpx", "pdf")],
)
def test_same_content_in_different_formats_is_identical(tmp_path, left, right):
    a = _write(tmp_path, f"a.{left}", OLD)
    b = _write(tmp_path, f"b.{right}", OLD)
    options = CompareOptions(ignore_line_breaks=True)
    result = compare_files(a, b, options)
    assert not result.summary.has_changes, [e.display_kind for e in result.entries]
    assert result.summary.unchanged == len(OLD)


@pytest.mark.parametrize("left, right", [("docx", "hwpx"), ("pdf", "txt"), ("txt", "hwpx")])
def test_revision_across_formats(tmp_path, left, right):
    old = _write(tmp_path, f"old.{left}", OLD)
    new = _write(tmp_path, f"new.{right}", NEW)
    result = compare_files(old, new, CompareOptions(ignore_line_breaks=True))
    assert (result.summary.modified, result.summary.added, result.summary.deleted) == (5, 1, 0)
    assert _modified_significant(result) == EXPECTED_SIGNIFICANT


def test_tables_are_compared_row_by_row_across_formats(tmp_path):
    old = builders.write_docx(
        tmp_path / "old.docx", ["견적", [["항목", "금액"], ["개발", "1,000,000원"]]]
    )
    new = builders.write_hwpx(
        tmp_path / "new.hwpx", [["견적", ("table", [["항목", "금액"], ["개발", "1,500,000원"]])]]
    )
    result = compare_files(old, new)
    assert [e.display_kind for e in result.entries] == ["unchanged", "unchanged", "modified"]
    assert _modified_significant(result) == [(C.MONEY, "1,000,000원", "1,500,000원")]
    assert "tables_compared_as_rows" in {n.code for n in result.engine_notices}


def test_a_table_matches_the_same_rows_as_plain_text(tmp_path):
    rows = [["구분", "산출물", "금액"], ["1단계", "설계서", "300,000원"]]
    text = ["산출물 목록은 다음과 같다.", *("\t".join(row) for row in rows), "이상과 같이 정한다."]
    structured = ["산출물 목록은 다음과 같다.", rows, "이상과 같이 정한다."]
    docx = builders.write_docx(tmp_path / "t.docx", structured)
    txt = builders.write_txt(tmp_path / "t.txt", "\n".join(text))
    pdf = builders.write_pdf(tmp_path / "t.pdf", [[line.replace("\t", "  ") for line in text]])
    assert not compare_files(docx, txt).summary.has_changes
    # A PDF has no table, only lines with gaps; that needs both options.
    assert compare_files(docx, pdf).summary.has_changes
    options = CompareOptions(ignore_line_breaks=True, ignore_whitespace=True)
    result = compare_files(docx, pdf, options)
    assert not result.summary.has_changes, [e.display_kind for e in result.entries]
    assert "tables_compared_as_rows" in {n.code for n in result.engine_notices}


def test_error_says_which_side_failed(tmp_path):
    good = _write(tmp_path, "good.txt", OLD)
    bad = tmp_path / "bad.pdf"
    bad.write_bytes(b"not a pdf")
    with pytest.raises(DocumentError) as error:
        compare_files(good, bad)
    assert (error.value.code, error.value.side) == ("corrupted", "new")
    with pytest.raises(DocumentError) as error:
        compare_files(bad, good)
    assert error.value.side == "old"


def test_progress_is_monotonic_and_ends_at_one(tmp_path):
    old = _write(tmp_path, "old.docx", OLD)
    new = _write(tmp_path, "new.hwpx", NEW)
    seen: list[float] = []
    compare_files(old, new, progress=lambda _stage, fraction: seen.append(fraction))
    assert seen == sorted(seen)
    assert seen[0] == 0.0 and seen[-1] == 1.0


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #


def test_cli_exit_codes_and_reports(tmp_path, capsys):
    old = _write(tmp_path, "old.txt", OLD)
    new = _write(tmp_path, "new.docx", NEW)
    html, report = tmp_path / "r.html", tmp_path / "r.json"
    status = cli_main(
        [str(old), str(new), "--html", str(html), "--json", str(report), "--lang", "en"]
    )
    output = capsys.readouterr().out
    assert status == 1
    assert "~ Modified: 5" in output and "+ Added: 1" in output
    assert "100만 원 → 150만 원" in output
    assert json.loads(report.read_text(encoding="utf-8"))["summary"]["modified"] == 5
    assert "150" in html.read_text(encoding="utf-8")

    assert cli_main([str(old), str(old), "--quiet"]) == 0
    assert capsys.readouterr().out == ""


def test_cli_reports_errors_without_a_traceback(tmp_path, capsys):
    old = _write(tmp_path, "old.txt", OLD)
    status = cli_main([str(old), str(tmp_path / "missing.hwp"), "--lang", "ko"])
    captured = capsys.readouterr()
    assert status == 2
    assert "오류" in captured.err and "Traceback" not in captured.err


def test_cli_refuses_to_overwrite_an_input(tmp_path, capsys):
    old = _write(tmp_path, "old.txt", OLD)
    new = _write(tmp_path, "new.txt", NEW)
    before = new.read_bytes()
    assert cli_main([str(old), str(new), "--html", str(new)]) == 2
    assert new.read_bytes() == before
    capsys.readouterr()


# --------------------------------------------------------------------------- #
# Larger documents
# --------------------------------------------------------------------------- #


def _large_document(count: int) -> list[str]:
    return [
        f"제{i}조 이 조항은 합성 문서의 {i}번째 문단이며 고유 번호 {i * 7919 % 100003}을 포함한다."
        for i in range(1, count + 1)
    ]


@pytest.mark.slow
def test_large_document_with_scattered_edits(tmp_path):
    count = 20_000
    old = _large_document(count)
    new = list(old)
    edited = list(range(50, count, 400))
    for index in edited:
        new[index] = new[index].replace("합성 문서", "수정된 문서")
    del new[10_000]
    new.insert(5_000, "새로 삽입된 문단으로 다른 어떤 문단과도 닮지 않았다.")

    old_path = builders.write_txt(tmp_path / "old.txt", "\n".join(old))
    new_path = builders.write_txt(tmp_path / "new.txt", "\n".join(new))
    started = time.perf_counter()
    result = compare_files(old_path, new_path)
    elapsed = time.perf_counter() - started

    assert result.summary.modified == len(edited)
    assert result.summary.added == 1
    assert result.summary.deleted == 1
    assert result.summary.unchanged == count - len(edited) - 1
    # Generous bound: a regression to quadratic behaviour takes minutes, not seconds.
    assert elapsed < 60, f"took {elapsed:.1f}s"


@pytest.mark.slow
def test_large_document_where_every_paragraph_changed(tmp_path):
    old = _large_document(3_000)
    new = [text.replace("합성 문서", "개정 문서") for text in old]
    result = compare_files(
        builders.write_txt(tmp_path / "old.txt", "\n".join(old)),
        builders.write_txt(tmp_path / "new.txt", "\n".join(new)),
    )
    assert result.summary.modified == 3_000
    assert result.summary.added == result.summary.deleted == 0


def test_cancelling_a_large_comparison(tmp_path):
    old = builders.write_txt(tmp_path / "old.txt", "\n".join(_large_document(5_000)))
    new = builders.write_txt(tmp_path / "new.txt", "\n".join(reversed(_large_document(5_000))))
    token = CancelToken()

    def cancel_during_alignment(stage: str, _fraction: float) -> None:
        if stage == "align":
            token.cancel()

    with pytest.raises(OperationCancelled):
        compare_files(old, new, cancel=token, progress=cancel_during_alignment)
