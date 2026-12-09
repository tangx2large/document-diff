"""Copy the licence files that must travel with a binary build.

Usage::

    python scripts/collect_licenses.py DIST_FOLDER [--require-lgpl]

Copies this project's LICENSE and third-party notices, the LGPL and GPL texts
kept in ``packaging/licenses`` (the PySide6 wheels do not contain them), and
the licence files each bundled Python package ships in its ``*.dist-info``
folder, into ``DIST_FOLDER/licenses``.

The LGPL/GPL copies are checked against the SHA-256 of the texts published at
https://www.gnu.org/licenses/. ``--require-lgpl`` makes the script fail when
they are missing or altered, so a release cannot be made without them.
"""

from __future__ import annotations

import hashlib
import importlib.metadata
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).absolute().parent.parent
PACKAGES = (
    "PySide6_Essentials",
    "shiboken6",
    "pypdf",
    "python-docx",
    "lxml",
    "typing_extensions",
    "pyinstaller",
)
LICENCE_FILE = re.compile(r"(?i)(licen[cs]e|copying|notice)")
GNU_TEXTS = {
    "lgpl-3.0.txt": "e3a994d82e644b03a792a930f574002658412f62407f5fee083f2555c5f23118",
    "gpl-3.0.txt": "3972dc9744f6499f0f9b2dbf76696f2ae7ad8af9b23dde66d6af86c9dfb36986",
}


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main(argv: list[str]) -> int:
    arguments = [argument for argument in argv[1:] if not argument.startswith("--")]
    if len(arguments) != 1:
        print(__doc__)
        return 2
    target = Path(arguments[0]) / "licenses"
    target.mkdir(parents=True, exist_ok=True)

    shutil.copyfile(ROOT / "LICENSE", target / "DocumentDiff-LICENSE.txt")
    shutil.copyfile(ROOT / "docs" / "THIRD_PARTY_NOTICES.md", target / "THIRD_PARTY_NOTICES.md")

    problems = []
    for name, expected in GNU_TEXTS.items():
        source = ROOT / "packaging" / "licenses" / name
        if not source.is_file():
            problems.append(f"{name} is missing from packaging/licenses")
        elif _sha256(source) != expected:
            problems.append(f"{name} in packaging/licenses is not the gnu.org text")
        else:
            shutil.copyfile(source, target / name)

    for name in PACKAGES:
        distribution = importlib.metadata.distribution(name)
        folder = target / f"{name}-{distribution.version}"
        copied = 0
        for entry in distribution.files or []:
            if ".dist-info" in str(entry) and LICENCE_FILE.search(entry.name):
                folder.mkdir(exist_ok=True)
                shutil.copyfile(distribution.locate_file(entry), folder / entry.name)
                copied += 1
        print(f"{name} {distribution.version}: {copied} licence file(s)")

    if problems:
        message = "; ".join(problems)
        if "--require-lgpl" in argv:
            print(f"ERROR: {message}", file=sys.stderr)
            return 1
        print(f"WARNING: {message}. Fine for a local test build; not for distribution.")
    else:
        print("LGPL-3.0 and GPL-3.0 texts included.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
