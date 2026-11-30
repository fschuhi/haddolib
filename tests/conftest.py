"""
conftest.py -- Shared pytest fixtures for the haddolib test suite.

pytest auto-discovers this file: any fixture defined here is available to every
test module by name, with no import. (Background, if useful: "pytest fixtures",
"pytest conftest.py".)

`empty_db` yields a fresh `:memory:` connection with the schema loaded
(`DEFAULT_SCHEMA` in database.py): book / book_revision / cover / tag /
book_tag + the book_current view. The connection comes from `connect()`, so
the full connection contract applies -- foreign keys ON, row_factory, DELETE
journal. An in-memory database exists only while its connection is open, so
closing it after the test makes it evaporate -- teardown is free, and no test
can contaminate another.

`library_path` and `synopses_path` are an invented library of three books in a
temporary database FILE, and a synopses folder for it. The tests of
app_books.py and of the server use them; no real book data ends up in this
public repo.
"""

import sqlite3
from contextlib import closing

import pytest

from haddolib.database import DEFAULT_SCHEMA, apply_schema, connect


@pytest.fixture
def empty_db():
    """Yield a fresh in-memory connection with the schema loaded.

    Usage in a test:

        def test_something(empty_db):
            empty_db.execute("INSERT INTO book ...")
    """
    conn = connect(":memory:")
    apply_schema(conn)            # defaults to DEFAULT_SCHEMA
    yield conn
    conn.close()


# Three invented books, inserted in book_id order but shelved differently:
#   book 1: every field filled, ISBNdb cover, two tags, rack 02 / box 01 / position 2
#   book 2: own photo as cover, no ISBN, no tags, rack 01 / box 02 / position 1
#   book 3: freshly scanned: no revision, no cover, rack 01 / box 01 / position 1
INVENTED_BOOKS_SQL = """
INSERT INTO book (book_id, isbn13, room, space_label, bin_label, position, created_at) VALUES
    (1, '9780000000002', 'Magazin', 'rack 02', 'box 01', 2.0, '2026-01-01'),
    (2, NULL,            'Magazin', 'rack 01', 'box 02', 1.0, '2026-01-01'),
    (3, '9780000000019', 'Magazin', 'rack 01', 'box 01', 1.0, '2026-01-01');

UPDATE book SET book_note = 'annotated', book_status = 'ready' WHERE book_id = 1;

INSERT INTO book_revision (book_id, source, created_at, title, authors) VALUES
    (1, 'isbndb', '2026-01-02', 'Über Bücher', 'Erika Mustermann'),
    (2, 'manual', '2026-01-02', 'Ein Buch ohne ISBN', 'Max Mustermann');

UPDATE book_revision
SET publisher = 'Musterverlag', date_published = '2020-09', pages = 312,
    binding = 'Taschenbuch', language = 'deu', revision_comment = 'bulk import'
WHERE book_id = 1;

INSERT INTO cover (cover_id, book_id, cover_ref, cover_source, cover_status, created_at) VALUES
    (10, 1, 'https://images.isbndb.com/covers/1234567890.jpg', 'isbndb', 'beautiful', '2026-01-02'),
    (20, 2, 'rack_01 2026-02-16 21.29.43.jpg', 'own_photo', 'beautiful', '2026-01-02');

UPDATE book SET preferred_cover_id = 10 WHERE book_id = 1;
UPDATE book SET preferred_cover_id = 20 WHERE book_id = 2;

INSERT INTO tag (tag_id, name) VALUES (1, 'Physik'), (2, 'Mathematik');
INSERT INTO book_tag (book_id, tag_id) VALUES (1, 1), (1, 2);
"""


@pytest.fixture
def library_path(tmp_path):
    """Path to a temporary database holding the invented library."""
    path = tmp_path / "library.db"
    with closing(sqlite3.connect(path)) as connection:
        connection.executescript(DEFAULT_SCHEMA.read_text(encoding="utf-8"))
        connection.executescript(INVENTED_BOOKS_SQL)
        connection.commit()
    return path


@pytest.fixture
def synopses_path(tmp_path):
    """A synopses folder with a synopsis for book 1 only."""
    path = tmp_path / "synopses"
    path.mkdir()
    (path / "9780000000002.txt").write_text(
        "<p>Ein Buch über Bücher.</p>", encoding="utf-8"
    )
    return path
