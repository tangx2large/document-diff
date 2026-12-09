"""Copy the licence files that must travel with a binary build.

Usage::

    python scripts/collect_licenses.py DIST_FOLDER [--require-lgpl]

Copies this project's LICENSE and third-party notices, and the licence files
each bundled Python package ships in its ``*.dist-info`` folder, into
``DIST_FOLDER/licenses``.

The PySide6 wheels do not contain the LGPL/GPL texts themselves. A build that
is going to be given to other people must include them: put ``lgpl-3.0.txt``
and ``gpl-3.0.txt`` into ``DIST_FOLDER/licenses`` (the release workflow
downloads them from gnu.org). ``--require-lgpl`` makes this script fail when
they are missing, so a release cannot be made without them.
"""

from __future__ import annotations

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
REQUIRED_FOR_RELEASE = ("lgpl-3.0.txt", "gpl-3.0.txt")


def main(argv: list[str]) -> int:
    arguments = [argument for argument in argv[1:] if not argument.startswith("--")]
    if len(arguments) != 1:
        print(__doc__)
        return 2
    target = Path(arguments[0]) / "licenses"
    target.mkdir(parents=True, exist_ok=True)

    shutil.copyfile(ROOT / "LICENSE", target / "DocumentDiff-LICENSE.txt")
    shutil.copyfile(ROOT / "docs" / "THIRD_PARTY_NOTICES.md", target / "THIRD_PARTY_NOTICES.md")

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

    missing = [name for name in REQUIRED_FOR_RELEASE if not (target / name).is_file()]
    if missing:
        message = f"missing in {target}: {', '.join(missing)}"
        if "--require-lgpl" in argv:
            print(f"ERROR: {message}", file=sys.stderr)
            return 1
        print(f"WARNING: {message}. Fine for a local test build; not for distribution.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
