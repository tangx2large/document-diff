"""PyInstaller entry point for the console program."""

from document_diff.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
