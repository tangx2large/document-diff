"""Measure comparison speed on synthetic documents.

Usage::

    python benchmarks/bench_compare.py [--sizes 1000,10000,50000] [--repeat 3]

Prints one line per scenario with the best wall-clock time of ``--repeat``
runs. The numbers describe the machine they were measured on and nothing
else; do not copy them into documentation as general claims. To record a run,
redirect the output into ``benchmarks/results/`` (ignored by git) together
with the machine description the script prints first.

Only the comparison engine is timed (no file parsing, no window).
"""

from __future__ import annotations

import argparse
import platform
import sys
import time
from pathlib import Path

ROOT = Path(__file__).absolute().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from document_diff import __version__  # noqa: E402
from document_diff.core.diff_engine import compare_documents  # noqa: E402
from document_diff.core.models import (  # noqa: E402
    CompareOptions,
    Document,
    DocumentFormat,
    DocumentMetadata,
    Paragraph,
    SourceLocation,
)


def paragraphs(count: int) -> list[str]:
    return [
        f"제{i}조 이 조항은 합성 문서의 {i}번째 문단이며 고유 번호 {i * 7919 % 100003}을 포함한다."
        for i in range(1, count + 1)
    ]


def document(texts: list[str], name: str) -> Document:
    return Document(
        metadata=DocumentMetadata(file_name=name, format=DocumentFormat.TXT),
        blocks=[
            Paragraph(text, SourceLocation(paragraph=i, line=i))
            for i, text in enumerate(texts, start=1)
        ],
    )


def scenarios(count: int):
    base = paragraphs(count)
    yield "identical", base, list(base)

    scattered = list(base)
    for index in range(50, count, 400):
        scattered[index] = scattered[index].replace("합성 문서", "수정된 문서")
    yield "1 in 400 edited", base, scattered

    every = [text.replace("합성 문서", "개정 문서") for text in base]
    yield "every paragraph edited", base, every

    shifted = base[count // 2 :] + base[: count // 2]
    yield "two halves swapped", base, shifted


def best_time(old: Document, new: Document, options: CompareOptions, repeat: int) -> float:
    best = float("inf")
    for _ in range(repeat):
        started = time.perf_counter()
        compare_documents(old, new, options)
        best = min(best, time.perf_counter() - started)
    return best


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--sizes", default="1000,10000,50000")
    parser.add_argument("--repeat", type=int, default=3)
    arguments = parser.parse_args()

    print(
        f"document-diff {__version__} | Python {platform.python_version()} | {platform.platform()}"
    )
    print(f"processor: {platform.processor() or 'unknown'} | best of {arguments.repeat}")
    print(f"{'paragraphs':>10}  {'scenario':<24} {'options':<18} {'seconds':>8}")
    option_sets = (
        ("default", CompareOptions()),
        ("ignore line breaks", CompareOptions(ignore_line_breaks=True)),
    )
    for size in (int(value) for value in arguments.sizes.split(",")):
        for name, old_texts, new_texts in scenarios(size):
            old, new = document(old_texts, "old.txt"), document(new_texts, "new.txt")
            for label, options in option_sets:
                seconds = best_time(old, new, options, arguments.repeat)
                print(f"{size:>10}  {name:<24} {label:<18} {seconds:>8.3f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
