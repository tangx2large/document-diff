# CLAUDE.md

Guidance for AI assistants (and new contributors) working in this repository.

Document Diff is a local desktop program that compares two documents (PDF,
DOCX, HWPX, TXT) and reports what changed. Accuracy and privacy come before
features. Read `PLAN.md` for the reasoning behind the design.

## Layout

```
src/document_diff/
  core/         models.py, normalizer.py, aligner.py, diff_engine.py,
                change_detector.py, cancellation.py
  parsers/      base.py (Limits, DocumentError), txt.py, docx.py, hwpx.py, pdf.py,
                _zipsafe.py, _xmlsafe.py
  services/     loader.py (path -> Document), comparison.py (two paths -> result)
  exporters/    html_report.py, json_report.py, _common.py (atomic writes)
  i18n/         ko.py, en.py (message catalogues), __init__.py (Translator)
  ui/           main_window.py, diff_view.py, diff_model.py, sidebar.py,
                file_picker.py, worker.py, theme.py, settings.py
  cli.py        command-line entry point
  main.py       window entry point
tests/unit, tests/integration, tests/fixtures/builders.py
scripts/        generate_fixtures.py, capture_screenshots.py, build_windows.ps1,
                collect_licenses.py
packaging/      PyInstaller spec and entry scripts
benchmarks/     bench_compare.py
```

Dependency direction: `ui -> services -> parsers -> core`, and `exporters -> core`.
`core` never imports Qt, never touches the file system and never formats
user-facing text. Keep it that way: the engine must stay usable without a GUI.

## Commands

Windows, from the project folder, with a virtual environment in `.venv`:

```powershell
.venv\Scripts\python -m pip install -e ".[dev,build]"   # set up
.venv\Scripts\python -m pytest                          # all tests
.venv\Scripts\python -m pytest tests/unit -q            # fast subset
.venv\Scripts\python -m pytest -m "not gui and not slow"
.venv\Scripts\python -m ruff check .                    # lint
.venv\Scripts\python -m ruff format .                   # format
.venv\Scripts\python -m document_diff.main              # run the window
.venv\Scripts\python -m document_diff.cli OLD NEW       # run the CLI
.venv\Scripts\python scripts\generate_fixtures.py samples
.venv\Scripts\python scripts\capture_screenshots.py     # needs a real desktop
powershell -ExecutionPolicy Bypass -File scripts\build_windows.ps1 -Python .venv\Scripts\python.exe
```

GUI tests run without a display (`QT_QPA_PLATFORM=offscreen`, set in
`tests/conftest.py`). Before saying a change is done: run `pytest` and
`ruff check .`, and report the real numbers. Never report a test as passing
that was not run, and never invent benchmark figures.

## Coding rules

* Python 3.11 is the minimum: no 3.12-only syntax (`type` statements, PEP 695
  generics, nested same-quote f-strings).
* Ruff decides style (`pyproject.toml`); line length 100.
* No new dependency without checking its licence and maintenance first, and
  recording the decision in `PLAN.md` and `docs/THIRD_PARTY_NOTICES.md`.
  PyMuPDF is ruled out (AGPL). Only `PySide6-Essentials`, not full `PySide6`.
* User-facing text never lives in `core`, `parsers` or `services`. They raise
  `DocumentError(code, **params)` and emit `Notice(code, severity, params)`;
  `i18n` turns codes into Korean and English. Every new code needs an entry in
  **both** `i18n/ko.py` and `i18n/en.py` — a test checks this.
* Invisible characters (U+2028, U+200B, U+00A0 ...) are written as escapes
  (`" "`), never pasted literally into source.
* Comments explain why, not what. No commented-out code.

## Rules the comparison must keep

* Only NFC normalisation. NFKC would erase real differences (`x²` vs `x2`,
  full-width digits).
* Digits, signs and symbols are never dropped or rewritten by normalisation.
* Ignoring whitespace never joins two ASCII letters/digits: `3 4` != `34`.
* Text shown to the user is always the original text; normalised text is only
  a comparison key, and every key character maps back to an original span.
* A unit whose key differs must never be displayed as unchanged.
* Anything a parser cannot represent is reported as a `Notice`, never dropped
  silently.
* If the meaning of a number or symbol is uncertain, leave it as an ordinary
  text change rather than a "significant change".

## Security and privacy policy

These are requirements, not preferences. A change that breaks one is wrong
even if every test passes.

* All processing is local. No network code, no telemetry, no update check.
  `tests/unit/test_security.py` fails if a networking or process-spawning
  module is imported anywhere in the package.
* Source documents are opened read-only and never modified or deleted.
  Reports are written atomically and can never overwrite an input file.
* Archives (DOCX, HWPX) are inspected before use: entry count, total size,
  per-entry size, compression ratio, encryption. Nothing is ever extracted to
  disk. Limits live in `parsers/base.py:Limits`.
* XML is checked with `parsers/_xmlsafe.py` before any parser sees it: any
  DOCTYPE or entity declaration is refused. Do not parse document XML any
  other way.
* Error messages, logs and crash reports carry codes and type names only —
  never document text, and never an exception message that might quote it.
* No real personal data and no copyrighted documents in tests, fixtures,
  samples, screenshots or issues. Fixtures are generated by code.
* Preferences store interface settings only; no file names, no recent files.

## Things that are easy to get wrong here

* `ignore_line_breaks` means "compare as running text, sentence by sentence"
  (paragraphs and table rows are joined, then split on punctuation). It is
  what makes PDF comparable with the other formats. Do not narrow it back to
  "line breaks inside a paragraph".
* HWPX support is verified only against files built by `tests/fixtures/builders.py`.
  Do not describe it as verified against Hancom Office output until it is.
* Only Windows has been tested. Do not add "supports macOS/Linux" anywhere
  until someone has actually run it there.
* Windows paths over about 260 characters break imports and PyInstaller;
  build from a short path.
* Qt returns enum item data as plain strings; convert explicitly (see
  `MainWindow._selected_granularity`).

## Git

Small, meaningful commits. Do not push to a remote, create a release or
publish anything without the maintainer's explicit approval.
