# PyInstaller build description. Run through scripts/build_windows.ps1.
#
# One folder ("onedir") holding two programs that share their libraries:
#   DocumentDiff.exe        the window (no console)
#   document-diff-cli.exe   the command-line tool
#
# onedir, not onefile, on purpose: the Qt libraries stay ordinary replaceable
# DLL files, which is what the LGPL asks for (docs/THIRD_PARTY_NOTICES.md).

from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules

root = Path(SPECPATH).parent
source = str(root / "src")

# Parsers are imported by name at run time, so list every module explicitly.
hidden = collect_submodules("document_diff")

# Not used by the program. The program never talks to a network, so the
# networking parts of Python and Qt are left out of the build altogether
# (see also NETWORK_FILES below).
excludes = [
    "tkinter",
    "unittest",
    "pydoc",
    "ssl",
    "PySide6.QtNetwork",
    "PySide6.QtQml",
    "PySide6.QtQuick",
    "PySide6.QtSql",
    "PySide6.QtTest",
    "PySide6.QtOpenGL",
    "PySide6.QtOpenGLWidgets",
    "PySide6.QtPrintSupport",
    "PySide6.QtConcurrent",
    "PySide6.QtDBus",
    "PySide6.QtXml",
    "PySide6.QtHelp",
    "PySide6.QtDesigner",
    "PySide6.QtUiTools",
]


# Libraries that other bundled files drag in but that only serve networking.
# scripts/build_windows.ps1 starts both programs afterwards, so a build that
# turned out to need one of these would fail there, not on a user's machine.
NETWORK_FILES = ("qt6network", "libssl", "_ssl.", "/tls/", "/networkinformation/")


def without_network(entries):
    def is_network(name: str) -> bool:
        name = "/" + name.lower().replace("\\", "/")
        return any(marker in name for marker in NETWORK_FILES)

    return [entry for entry in entries if not is_network(entry[0])]


def analyse(script: str) -> Analysis:
    analysis = Analysis(
        [str(root / "packaging" / script)],
        pathex=[source],
        hiddenimports=hidden,
        excludes=excludes,
        noarchive=False,
    )
    analysis.binaries = without_network(analysis.binaries)
    analysis.datas = without_network(analysis.datas)
    return analysis


gui = analyse("run_gui.py")
cli = analyse("run_cli.py")

gui_exe = EXE(
    PYZ(gui.pure),
    gui.scripts,
    [],
    exclude_binaries=True,
    name="DocumentDiff",
    console=False,
    upx=False,
)
cli_exe = EXE(
    PYZ(cli.pure),
    cli.scripts,
    [],
    exclude_binaries=True,
    name="document-diff-cli",
    console=True,
    upx=False,
)

COLLECT(
    gui_exe,
    gui.binaries,
    gui.datas,
    cli_exe,
    cli.binaries,
    cli.datas,
    upx=False,
    name="DocumentDiff",
)
