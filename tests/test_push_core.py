"""
Tests for push_core.py: a pushed database replaces haddolib.db on the NAS only if it
is a haddolib database, and a refused one leaves the old database untouched.

haddolib.db on the NAS is played by a copy of the invented library (`library_path`
in conftest.py); the pushed bytes are another database file read into memory.
"""

import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from haddolib.push_core import replace_database


def _database_bytes(path: Path, sql: str) -> bytes:
    """Create a database at path with sql, and return the file's bytes."""
    with closing(sqlite3.connect(path)) as connection:
        connection.executescript(sql)
        connection.commit()
    return path.read_bytes()


def test_replace_database_puts_the_new_database_in_place(library_path, tmp_path) -> None:
    # A pushed database with one more book than the invented library's three.
    pushed = tmp_path / "pushed.db"
    pushed.write_bytes(library_path.read_bytes())
    with closing(sqlite3.connect(pushed)) as connection:
        connection.execute("INSERT INTO book (book_id, room, created_at) VALUES (4, 'Magazin', '2026-01-01')")
        connection.commit()

    book_count = replace_database(library_path, pushed.read_bytes())

    assert book_count == 4
    assert library_path.read_bytes() == pushed.read_bytes()
    assert not library_path.with_name("library.db.new").exists()


@pytest.mark.parametrize(
    "make_data",
    [
        pytest.param(lambda tmp_path: b"not a database at all", id="not_sqlite"),
        pytest.param(
            lambda tmp_path: _database_bytes(tmp_path / "other.db", "CREATE TABLE other (x);"),
            id="no_book_table",
        ),
        pytest.param(
            lambda tmp_path: b"SQLite format 3\x00" + b"\xff" * 4096,
            id="damaged",
        ),
    ],
)
def test_replace_database_refuses_and_keeps_the_old_database(library_path, tmp_path, make_data) -> None:
    old_bytes = library_path.read_bytes()

    with pytest.raises(ValueError):
        replace_database(library_path, make_data(tmp_path))

    assert library_path.read_bytes() == old_bytes
    assert not library_path.with_name("library.db.new").exists()
