# Contributing

Thank you for helping. Bug reports, format samples you made yourself, tests,
translations and code are all welcome. 한국어로 이슈를 작성하셔도 됩니다.

## Before anything else: no real documents

This program is used on contracts, HR files and other private documents.

* **Never attach a real, confidential or copyrighted document** to an issue or
  pull request, and never paste text from one.
* Describe the problem, or reproduce it with a small file you wrote yourself
  with invented content. `scripts/generate_fixtures.py` shows how the test
  documents are built.
* Do not use real names, phone numbers, ID numbers or addresses in tests.
  Use obviously invented values (`02-555-0100`).

Maintainers will delete attachments that look like real documents.

## Setting up

Windows with Python 3.11 or newer (the only platform tested so far):

```powershell
git clone https://github.com/tangx2large/document-diff.git
cd document-diff
py -m venv .venv
.venv\Scripts\python -m pip install -e ".[dev]"
.venv\Scripts\python -m pytest
```

Keep the clone in a short path such as `C:\src\document-diff`; very long paths
break Windows builds.

## Making a change

1. Open an issue first for anything larger than a small fix, so the approach
   can be agreed before you spend time on it.
2. Write a test that fails without your change. Parser changes need a fixture
   built in `tests/fixtures/builders.py`; comparison changes usually need a
   case with a known correct answer.
3. Make the change. Follow the rules in [CLAUDE.md](CLAUDE.md) — in particular
   the sections "Rules the comparison must keep" and "Security and privacy
   policy". They apply to human contributors exactly as they do to assistants.
4. Run everything:

   ```powershell
   .venv\Scripts\python -m ruff format .
   .venv\Scripts\python -m ruff check .
   .venv\Scripts\python -m pytest
   ```

5. If you changed what a user sees, update `README.md` **and** `README.ko.md`,
   and add a line to `CHANGELOG.md`. New messages go into both
   `src/document_diff/i18n/ko.py` and `en.py`.
6. If the window changed visibly, re-run `scripts/capture_screenshots.py` on a
   real desktop. Screenshots are always captured from the running program,
   never edited by hand.

## What will not be merged

* Anything that sends data off the machine, phones home, or adds telemetry —
  including "anonymous" statistics and update checks.
* Dependencies under licences that would restrict how the program can be
  distributed (for example AGPL), or large dependencies for small gains.
* Features that guess silently. If the program is unsure, it must say so in a
  warning rather than present a guess as fact.
* Claims of support for a platform or format that nobody has actually tested.

## Reporting a wrong comparison

The most useful report contains:

* the two inputs as a **synthetic** minimal example (often two short text
  files are enough),
* the options used,
* what the program showed and what you expected,
* the program version and your Windows version.

For HWPX files saved by Hancom Office, the warnings tab often names the
elements the parser did not understand — please include that list. It
contains element names only, not your text.

## Security problems

Do not open a public issue; see [SECURITY.md](SECURITY.md).

## Licence

By contributing you agree that your contribution is licensed under the MIT
License of this project.
