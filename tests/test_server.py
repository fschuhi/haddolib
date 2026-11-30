"""Tests for src/haddolib/server.py, with the invented library from conftest.py.

One test per real trap: the server adds nothing to read_books and loses
nothing on the way to JSON; and it refuses to start without its database.
"""

from contextlib import closing

import pytest
from fastapi.testclient import TestClient

from haddolib.app_books import open_read_only, read_books
from haddolib.server import create_app


def test_api_books_returns_exactly_what_read_books_returns(library_path, synopses_path) -> None:
    client = TestClient(create_app(library_path, synopses_path))

    response = client.get("/api/books")

    assert response.status_code == 200
    with closing(open_read_only(library_path)) as connection:
        assert response.json() == read_books(connection, synopses_path)


def test_create_app_refuses_a_missing_database(tmp_path, synopses_path) -> None:
    with pytest.raises(FileNotFoundError):
        create_app(tmp_path / "missing.db", synopses_path)
