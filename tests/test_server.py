"""Tests for src/haddolib/server.py, with the invented library from conftest.py.

One test per real trap: the server adds nothing to read_books and loses
nothing on the way to JSON, and says the JSON is UTF-8 (without the charset,
Safari garbles umlauts in the raw view); a pushed database is what the books
are read from next, and something that is not a database is refused; and it
refuses to start without its database.
"""

import sqlite3
from contextlib import closing

import pytest
from fastapi.testclient import TestClient

from haddolib.app_books import open_read_only, read_books
from haddolib.server import create_app


def test_api_books_returns_exactly_what_read_books_returns(library_path, synopses_path) -> None:
    client = TestClient(create_app(library_path, synopses_path))

    response = client.get("/api/books")

    assert response.status_code == 200
    assert response.headers["content-type"] == "application/json; charset=utf-8"
    with closing(open_read_only(library_path)) as connection:
        assert response.json() == read_books(connection, synopses_path)


def test_put_database_replaces_what_api_books_returns(library_path, synopses_path, tmp_path) -> None:
    # A pushed database with one more book than the invented library's three.
    pushed = tmp_path / "pushed.db"
    pushed.write_bytes(library_path.read_bytes())
    with closing(sqlite3.connect(pushed)) as connection:
        connection.execute("INSERT INTO book (book_id, room, created_at) VALUES (4, 'Magazin', '2026-01-01')")
        connection.commit()
    client = TestClient(create_app(library_path, synopses_path))

    response = client.put(
        "/api/database", content=pushed.read_bytes(), headers={"Content-Type": "application/octet-stream"}
    )

    assert response.status_code == 200
    assert response.json() == {"books": 4}
    assert len(client.get("/api/books").json()) == 4


def test_put_database_refuses_what_is_not_a_database(library_path, synopses_path) -> None:
    client = TestClient(create_app(library_path, synopses_path))

    response = client.put(
        "/api/database", content=b"not a database", headers={"Content-Type": "application/octet-stream"}
    )

    assert response.status_code == 400
    assert len(client.get("/api/books").json()) == 3


def test_create_app_refuses_a_missing_database(tmp_path, synopses_path) -> None:
    with pytest.raises(FileNotFoundError):
        create_app(tmp_path / "missing.db", synopses_path)
