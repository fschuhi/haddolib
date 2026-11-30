"""Export books.json for haddoapp from a copy of the haddolib database.

Usage: export_books.py DB BOOKS SYNOPSES

The thin command-line shell around haddolib.app_books: reads all books from
the database DB (opened read-only, so this script cannot change the copy) and
writes them to BOOKS as one JSON list, in shelf order. SYNOPSES is the
synopses folder; it is only looked at, to know which books have a synopsis.
`make export-books` calls it with haddoapp's paths.
"""

from __future__ import annotations

import json
import sys
from contextlib import closing
from pathlib import Path

from haddolib.app_books import open_read_only, read_books


def main(argv: list[str]) -> int:
    if len(argv) != 4:
        print("Usage: export_books.py DB BOOKS SYNOPSES", file=sys.stderr)
        return 2
    db_path, books_path, synopses_path = Path(argv[1]), Path(argv[2]), Path(argv[3])

    # closing(): "with connection" alone would not close it, only end a transaction.
    with closing(open_read_only(db_path)) as connection:
        books = read_books(connection, synopses_path)

    books_path.parent.mkdir(parents=True, exist_ok=True)
    # ensure_ascii=False keeps umlauts readable; indent makes the file easy to inspect.
    text = json.dumps(books, ensure_ascii=False, indent=2)
    books_path.write_text(text + "\n", encoding="utf-8")
    print(f"Exported {len(books)} books to {books_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
