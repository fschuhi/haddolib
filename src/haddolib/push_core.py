"""
push_core.py -- The receiving side of a push: a new database replaces the NAS database.

A push sends a copy of the live database (in the VM) to the server on the NAS.
The server hands the bytes to replace_database, which puts them in place of
its own database -- but only if they really are a haddolib database.

Public entry point:

  replace_database(db_path, data) -- check data, put it in place of the file at
      db_path, return the number of books.

Why write to a second file and then rename it:
  The server opens the database anew for every request. If the bytes were
  written straight into db_path, a request arriving in the middle would read
  half a database. Renaming a file is done by the file system in one go, so
  every request sees either the old database or the new one, never a mix.

Why check before renaming:
  A wrong or damaged upload must never replace a working database. Everything
  that can go wrong happens on the second file; the old database is touched
  only by the final rename.
"""

from __future__ import annotations

import os
import sqlite3
from contextlib import closing
from pathlib import Path

from haddolib.app_books import open_read_only

# Every SQLite database file starts with these 16 bytes (the SQLite file format).
SQLITE_HEADER = b"SQLite format 3\x00"


def replace_database(db_path: Path, data: bytes) -> int:
    """Put data in place of the database at db_path; return the number of books.

    The bytes are written to db_path with ".new" added to its name, checked
    there, and only then renamed to db_path. The checks: data starts like a
    SQLite file, SQLite's own quick check finds no damage, and the database
    has a book table.

    Raises ValueError if a check fails. Then the ".new" file is deleted and the
    database at db_path is left as it was.
    """
    new_path = db_path.with_name(db_path.name + ".new")
    try:
        if not data.startswith(SQLITE_HEADER):
            raise ValueError("Not a SQLite database")

        with open(new_path, "wb") as new_file:
            new_file.write(data)
            # Make sure the bytes are on the disk before the rename makes them
            # the database; otherwise a power cut could leave a half-written file.
            new_file.flush()
            os.fsync(new_file.fileno())

        book_count = _check_database(new_path)
    except Exception:
        new_path.unlink(missing_ok=True)
        raise

    os.replace(new_path, db_path)
    return book_count


def _check_database(path: Path) -> int:
    """Check the database at path; return its number of books.

    Raises ValueError if SQLite finds damage or there is no book table.
    """
    # The connection is closed before the caller renames the file.
    with closing(open_read_only(path)) as connection:
        try:
            result = connection.execute("PRAGMA quick_check").fetchone()[0]
            if result != "ok":
                raise ValueError(f"Damaged database: {result}")
            return connection.execute("SELECT COUNT(*) FROM book").fetchone()[0]
        except sqlite3.DatabaseError as error:
            # e.g. "file is not a database", or "no such table: book"
            raise ValueError(f"Not a haddolib database: {error}") from error
