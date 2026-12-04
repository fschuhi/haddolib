"""Tests for src/haddolib/app_books.py and scripts/export_books.py.

The tests use the invented library from conftest.py (library_path,
synopses_path), so no real book data ends up in this public repo. The script
lives outside the package, so it is loaded by path.
"""

import importlib.util
import json
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from haddolib.app_books import (
    cover_file_from_ref,
    open_read_only,
    read_books,
    synopsis_file_for,
)

_SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "export_books.py"
_spec = importlib.util.spec_from_file_location("export_books", _SCRIPT)
_script = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_script)
main = _script.main


@pytest.fixture
def books(library_path, synopses_path):
    with closing(open_read_only(library_path)) as connection:
        return read_books(connection, synopses_path)


def book_with_id(books, book_id):
    return next(book for book in books if book["book_id"] == book_id)


# --- cover_file_from_ref ---------------------------------------------------


def test_cover_file_from_isbndb_url():
    url = "https://images.isbndb.com/covers/24745893483575.jpg"
    assert cover_file_from_ref(url) == "covers/24745893483575.jpg"


def test_cover_file_from_own_photo_keeps_spaces():
    name = "rack_11 2026-03-03 21.18.54.jpg"
    assert cover_file_from_ref(name) == "photos/rack_11 2026-03-03 21.18.54.jpg"


def test_cover_file_without_cover_ref():
    assert cover_file_from_ref(None) is None
    assert cover_file_from_ref("") is None


# --- synopsis_file_for -----------------------------------------------------


def test_synopsis_file_only_for_a_synopsis_with_content(tmp_path):
    (tmp_path / "9780000000002.txt").write_text("Text", encoding="utf-8")
    (tmp_path / "9780000000019.txt").write_text("", encoding="utf-8")

    assert synopsis_file_for("9780000000002", tmp_path) == "synopses/9780000000002.txt"
    assert (
        synopsis_file_for("9780000000019", tmp_path) is None
    )  # empty: ISBNdb had none
    assert synopsis_file_for("9780000000026", tmp_path) is None  # no file
    assert synopsis_file_for(None, tmp_path) is None  # no ISBN


# --- read_books ------------------------------------------------------------


def test_books_come_in_shelf_order(books):
    assert [book["book_id"] for book in books] == [3, 2, 1]


def test_book_with_all_fields(books):
    assert book_with_id(books, 1) == {
        "book_id": 1,
        "isbn13": "9780000000002",
        "title": "Über Bücher",
        "authors": "Erika Mustermann",
        "publisher": "Musterverlag",
        "date_published": "2020-09",
        "pages": 312,
        "binding": "Taschenbuch",
        "language": "deu",
        "room": "Magazin",
        "space_label": "rack 02",
        "bin_label": "box 01",
        "position": 2.0,
        "tags": ["Mathematik", "Physik"],
        "cover_file": "covers/1234567890.jpg",
        "cover_ref": "https://images.isbndb.com/covers/1234567890.jpg",
        "synopsis_file": "synopses/9780000000002.txt",
        "book_note": "annotated",
        "book_status": "ready",
        "revision_source": "isbndb",
        "revision_comment": "bulk import",
        "cover_source": "isbndb",
        "cover_status": "beautiful",
    }


def test_own_photo_book_without_isbn(books):
    book = book_with_id(books, 2)
    assert book["isbn13"] is None
    assert book["cover_file"] == "photos/rack_01 2026-02-16 21.29.43.jpg"
    assert book["cover_ref"] == "rack_01 2026-02-16 21.29.43.jpg"
    assert book["tags"] == []


def test_book_without_revision_or_cover_is_still_exported(books):
    book = book_with_id(books, 3)
    assert book["isbn13"] == "9780000000019"
    assert book["title"] is None
    assert book["authors"] is None
    assert book["cover_file"] is None
    assert book["tags"] == []


# --- open_read_only --------------------------------------------------------


def test_database_cannot_be_changed(library_path):
    with closing(open_read_only(library_path)) as connection:
        with pytest.raises(sqlite3.OperationalError):
            connection.execute("DELETE FROM book")


# --- main ------------------------------------------------------------------


def test_main_writes_readable_json(library_path, synopses_path, books, tmp_path):
    books_path = tmp_path / "public" / "books.json"

    argv = ["export_books.py", str(library_path), str(books_path), str(synopses_path)]
    assert main(argv) == 0

    text = books_path.read_text(encoding="utf-8")
    assert json.loads(text) == books
    assert "Über Bücher" in text  # umlauts stay readable, not Ü...
