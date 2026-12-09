"""Generate synthetic sample documents for trying the program out.

Usage::

    python scripts/generate_fixtures.py [OUTPUT_DIR]     # default: ./samples

Writes the same invented contract, in an original and a revised version, as
TXT, DOCX, HWPX and PDF. Everything is made up for this purpose: there is no
real person, company, phone number or copyrighted text in it. The files are
built by the same helpers the test-suite uses (tests/fixtures/builders.py).

Note on HWPX and PDF: these are minimal files written by hand from the format
specifications, not saved by Hancom Office or a PDF printer. They are good for
testing the parsers, but opening them in other programs is not guaranteed.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).absolute().parent.parent
sys.path.insert(0, str(ROOT / "tests"))

from fixtures import builders  # noqa: E402

ORIGINAL: list[str | list[list[str]]] = [
    "소프트웨어 개발 용역 계약서",
    "제1조 (목적) 본 계약은 갑과 을 사이의 소프트웨어 개발 용역에 관한 사항을 정한다.",
    "제2조 (계약 금액) 계약 금액은 100만 원으로 하며, 부가가치세는 별도로 한다.",
    "제3조 (계약 기간) 계약 기간은 2024년 3월 1일부터 2024년 8월 31일까지로 한다.",
    "제4조 (지체상금) 납품이 지연될 경우 지연 일수 1일당 계약 금액의 0.1%를 지급한다.",
    "제5조 (검수) 을은 납품 후 10일 이내에 검수 결과를 통지한다.",
    "제6조 (성능 기준) 응답 시간 t는 t ≤ 3초를 만족하여야 하며, 가용률은 99.5% 이상으로 한다.",
    "제7조 (비밀 유지) 양 당사자는 계약 이행 중 알게 된 정보를 제3자에게 누설하지 않는다.",
    "제8조 (하자 보수) 을은 검수 완료일부터 12개월 동안 무상으로 하자를 보수한다.",
    "제9조 (연락처) 담당자 연락처는 02-555-0100으로 한다.",
    "제10조 (계약의 해지) 일방이 계약을 위반한 경우 상대방은 서면으로 해지를 통보할 수 있다.",
    [
        ["구분", "산출물", "금액"],
        ["1단계", "설계서", "300,000원"],
        ["2단계", "프로그램", "700,000원"],
    ],
]

REVISED: list[str | list[list[str]]] = [
    "소프트웨어 개발 용역 계약서",
    "제1조 (목적) 본 계약은 갑과 을 사이의 소프트웨어 개발 용역에 관한 사항을 정한다.",
    "제2조 (계약 금액) 계약 금액은 150만 원으로 하며, 부가가치세는 별도로 한다.",
    "제3조 (계약 기간) 계약 기간은 2024년 3월 1일부터 2024년 9월 30일까지로 한다.",
    "제4조 (지체상금) 납품이 지연될 경우 지연 일수 1일당 계약 금액의 0.2%를 지급한다.",
    "제5조 (검수) 을은 납품 후 14일 이내에 검수 결과를 서면으로 통지한다.",
    "제6조 (성능 기준) 응답 시간 t는 t < 2초를 만족하여야 하며, 가용률은 99.9% 이상으로 한다.",
    "제10조 (계약의 해지) 일방이 계약을 위반한 경우 상대방은 서면으로 해지를 통보할 수 있다.",
    "제7조 (비밀 유지) 양 당사자는 계약 이행 중 알게 된 정보를 제3자에게 누설하지 않는다.",
    "제9조 (연락처) 담당자 연락처는 02-555-0199로 한다.",
    "제11조 (분쟁 해결) 본 계약과 관련한 분쟁은 서울중앙지방법원을 관할 법원으로 한다.",
    [
        ["구분", "산출물", "금액"],
        ["1단계", "설계서", "300,000원"],
        ["2단계", "프로그램", "1,200,000원"],
    ],
]


def _wrap(paragraph: str, width: int = 36) -> str:
    """Hard-wrap at word boundaries, the way a PDF page breaks its lines."""
    lines: list[str] = []
    current = ""
    for word in paragraph.split(" "):
        candidate = f"{current} {word}".strip()
        if len(candidate) > width and current:
            lines.append(current)
            current = word
        else:
            current = candidate
    lines.append(current)
    return "\n".join(lines)


def _plain(items: list[str | list[list[str]]]) -> list[str]:
    """Tables as tab-separated lines, for the formats written as plain text."""
    lines: list[str] = []
    for item in items:
        if isinstance(item, str):
            lines.append(item)
        else:
            lines.extend("\t".join(row) for row in item)
    return lines


def write_set(directory: Path, stem: str, items: list[str | list[list[str]]]) -> list[Path]:
    hwpx_items = [item if isinstance(item, str) else ("table", item) for item in items]
    return [
        builders.write_txt(directory / f"{stem}.txt", "\n".join(_plain(items))),
        builders.write_docx(directory / f"{stem}.docx", items),
        builders.write_hwpx(directory / f"{stem}.hwpx", [hwpx_items]),
        builders.write_pdf(directory / f"{stem}.pdf", [[_wrap(line) for line in _plain(items)]]),
    ]


def main(argv: list[str]) -> int:
    directory = Path(argv[1]) if len(argv) > 1 else Path.cwd() / "samples"
    directory.mkdir(parents=True, exist_ok=True)
    written = write_set(directory, "contract_v1", ORIGINAL) + write_set(
        directory, "contract_v2", REVISED
    )
    for path in written:
        print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
